# 架构说明

这份文档描述 API Pilot 的分层、请求链路、执行引擎与数据模型。只写代码里实际存在的设计，不含规划。

## 1. 整体分层

```
┌────────────────────────────────────────────────────────────┐
│ 前端 SPA（Vue 3 + TS + Pinia）                              │
│  views → components → composables → stores/api             │
└───────────────────────────┬────────────────────────────────┘
                            │ HTTP /api/*
┌───────────────────────────▼────────────────────────────────┐
│ FastAPI 应用                                                │
│                                                            │
│  中间件链（由外到内）                                        │
│   Metrics → Timeout → Idempotency → StructuredLog → Trace  │
│                                                            │
│  routers/     24 个业务模块，只做参数校验与编排              │
│  services/    业务逻辑（executor / mock / report / import）  │
│  models/      SQLAlchemy 2.0 ORM（44 张表）                  │
│  schemas/     Pydantic v2 请求/响应模型                      │
│  core/        异常与错误码                                   │
│  utils/       SSRF 校验、密码、Fernet、调度、响应包装         │
└───────────────────────────┬────────────────────────────────┘
                            │
        SQLite（单机，WAL + NullPool）
        PostgreSQL（生产，asyncpg + statement_timeout）
        Redis（可选：幂等键、限流计数）
```

设计约束：

- 路由层不写事务控制（`db.begin()` 只出现在服务层的必要位置），请求级事务由 `get_db()` 统一提交/回滚。
- 路由层不直接拼 SQL，复杂查询放服务层。
- 跨模块复用走服务层，不通过路由互相调用。

## 2. 请求生命周期

以 `POST /api/v1/scenes/{id}/execute` 为例：

1. `MetricsMiddleware` 记开始时间、并发水位
2. `RequestTimeoutMiddleware` 套 30s 超时（`X-Request-Timeout` 可覆盖）
3. `IdempotencyMiddleware` 对写方法计算指纹，命中缓存直接返回首次结果
4. `StructuredRequestLoggingMiddleware` 生成 `trace_id`，注入日志上下文
5. `RequestTrackingMiddleware` 记录耗时，超过阈值打慢请求日志
6. 路由依赖：`get_db()`（会话）→ `get_current_user()`（JWT）→ 权限校验
7. 服务层执行，写 `report` / `report_step`
8. 响应包装：`success(data)` 统一 `{code, message, data}`
9. 中间件链回程：指标累加、日志收尾

异常统一由 `core/exceptions.py` 的 `BizError` + 全局处理器转换，生产环境不返回堆栈。

## 3. 执行引擎

### 3.1 模块划分

| 模块 | 职责 | 可单测 |
|---|---|---|
| `linear_executor` | 场景编排：加载、条件、循环、数据驱动、总超时 | 依赖 DB，编排为主 |
| `request_builder` | 方法/URL/Header/Body 组装，路径参数替换 | 是 |
| `variable_renderer` | `{{var}}` 递归渲染、循环引用检测 | 是 |
| `assertion_engine` | 状态码 / JSONPath / 正则 / 响应头 / 响应时间 / 包含 | 是 |
| `script_executor` | 前置/后置脚本沙箱（受限全局、超时） | 是 |
| `condition_eval` | 步骤条件求值（禁函数调用与类型访问） | 是 |
| `report_builder` | 结果字典 → ReportStep 字段映射、变量合并 | 是 |
| `variable_context` | 项目全局变量 + 环境变量合并 | 是 |

执行器不包含业务规则细节，只按顺序推进并把上下文传给上述模块。

### 3.2 单次执行的时序

```
execute(scene_id)
 ├─ 加载场景、步骤、环境、项目
 ├─ 构建变量上下文（global < project < env）
 ├─ 初始化运行时变量表（runtime）
 ├─ for step in steps:
 │    ├─ 条件判断（condition_eval）；不满足则跳过
 │    ├─ 循环展开（loop 配置，隔离快照）
 │    ├─ 渲染请求（variable_renderer → request_builder）
 │    ├─ 执行前置脚本（script_executor）
 │    ├─ 发送 HTTP（httpx，连接复用 + 超时）
 │    ├─ 执行断言（assertion_engine）
 │    ├─ 提取变量（JSONPath / Header / Cookie → runtime）
 │    ├─ 执行后置脚本
 │    └─ 落库 report_step（report_builder）
 ├─ 汇总通过率、耗时
 └─ 返回 report_id
```

超时与失败策略：单步异常不中断场景（记 error 继续），总执行受 `_EXECUTE_ALL_TIMEOUT_SECONDS` 约束；场景级失败策略可配"立即停止"。批量执行支持 `SCENE_MAX_CONCURRENCY`，>1 时每个场景用独立 DB 会话并发跑（同一个 AsyncSession 不能并发）。

### 3.3 变量作用域

优先级从高到低：`runtime`（提取/脚本写入）→ `case` → `env` → `project` → `global`。

- secret 变量用 Fernet 加密存库，密钥从 `SECRET_KEY` 派生
- 渲染到日志/响应时脱敏为 `<secret>`
- 循环引用直接报错，不做静默截断

### 3.4 断言与脚本边界

断言表达式只允许明确列出的比较器，不执行任意 Python。脚本沙箱限制可用内置函数、禁 import、限制执行时长，避免场景脚本变成任意代码执行入口。

## 4. 数据模型（核心表）

```
users ──< project_members >── projects
projects ──< api_categories ──< api_definitions
projects ──< environments
projects ──< test_scenes ──< scene_steps
api_definitions ──< test_cases ──< api_assertions
test_scenes ──< test_reports ──< report_steps
projects ──< mock_rules
projects ──< variables（含 secret 加密值）
users ──< refresh_tokens / revoked_tokens
projects ──< audit_logs / schedules / test_datasets
```

约定：

- 所有业务表带 `project_id`，多项目隔离在查询层强制带上
- 软删除 + 回收站（`deleted_at`），定期清理任务保留 30 天
- 报告与步骤分表，步骤表存请求/响应快照，便于回放与对比

## 5. 前端架构

```
views（22 条路由）
 ├─ PageLayout（统一页头/筛选/内容骨架）
 ├─ 业务组件（42 个）
 ├─ composables（useSWR、useSubmitLock、useSceneExecution 等）
 ├─ stores（Pinia：user / project / env / tabs / api）
 ├─ api/（axios 实例、拦截器、refresh 单飞锁）
 └─ styles/（tokens.css + 全局 + 响应式 + 暗色）
```

关键点：

- **Tab 化工作区**：多接口同时打开，`tabsStore` 管理 key、dirty 状态、KeepAlive 缓存（上限 5）
- **请求层**：access token 只存内存，refresh 走 httpOnly cookie；401 时单飞刷新并重放，失败才登出
- **设计系统**：tokens.css 定义色阶/阴影/圆角/动效，组件只用变量；图标统一 lucide；方法/状态徽章共用组件
- **响应式**：767px 以下侧栏改抽屉、请求行分三行、报告卡纵向堆叠；表单控件全宽
- **性能**：Monaco/ECharts/VueFlow 按需动态导入，路由级代码分割

## 6. 可观测性

| 能力 | 实现 |
|---|---|
| 指标 | `/metrics`：QPS、状态码分布、延迟直方图、慢请求、路由 Top50、场景执行次数 |
| 健康 | `/health/live`（存活）、`/health/ready`（DB + 调度器，依赖异常返回 503） |
| 日志 | 结构化 JSON，含 `trace_id`、`user_id`、`duration_ms` |
| 追踪 | 每个请求生成 trace_id，响应头回传，日志与错误上下文可关联 |

指标由进程内聚合器收集（零外部依赖），多 worker 部署时 Prometheus 按 instance 分别抓取后聚合。

## 7. 已知边界

- 迁移链与 models 未完全对齐，建表以 `create_all` 为准（见 DECISIONS #4）
- 批量执行仍是同步请求，未接任务队列；长任务依赖超时兜底
- 后端覆盖率 30%，集中在纯逻辑模块；路由级集成测试尚未补齐
- `linear_executor` 约 1500 行，编排逻辑集中，后续按场景生命周期继续拆
