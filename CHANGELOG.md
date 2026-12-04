# 更新记录

按时间倒序。只记录有实际改动的版本。

## v1.2.1 — 2026-12

**测试补强与缺陷修复**

- 后端测试 112 → 284 个用例，总覆盖率 30% → 50%（新增执行引擎、连接管理、导入导出、场景与深度集成测试）
- 修复登录态接口必 500：auth / scenes 共 9 处事务开启与鉴权先行查询冲突，统一改 SAVEPOINT 嵌套事务
- 修复导入预览端点缺路由装饰器恒 404、datasets 路由未注册导致前端 dataset API 恒 404
- 修复 curl 解析分隔符双重转义误切 URL（/login 被切为 /logi）、导出非 ASCII 文件名触发 500，改 RFC 5987 编码
- 删除从未被引用的 validators 死代码（模块与同名包共 335 行）
- README 关于作者按归属口径改写

## v1.2 — 2026-11

**作品化与体验收口**

- 补齐 README 的截图、规模数据与架构说明，新增 `docs/` 四份文档
- 移动端修复：报告卡片纵向堆叠、筛选控件全宽、侧栏抽屉化、请求行分行
- 方法/状态徽章统一为共用组件，图标收敛为 lucide 单一来源
- 业务 CSS 去除裸色值，统一引用 design token
- CI 修复：pytest-timeout 缺失、覆盖率门禁余量、pnpm 版本锁定、Docker 登录条件、E2E 工作目录
- 新增 `scripts/ci-local.sh` 与 `Makefile`，本地可等价复现 CI 全流程
- 修复 3 个 Alembic 迁移向原生 sqlite3 连接传 `TextClause` 的类型错误

## v1.1 — 2026-11

**工程加固**

- 新增 Prometheus `/metrics`：QPS、状态码分布、延迟直方图、慢请求、路由 Top50、场景执行指标
- 健康探针语义修正：DB 真实探活、调度器状态读取 `running`、DB 异常返回 503、调度器异常降级
- 幂等存储与限流支持 Redis 后端（未配置时回落内存）
- 批量场景执行支持并发度配置，每场景独立 DB 会话
- 数据库 `connect_args` 按方言区分（asyncpg `server_settings` / psycopg2 `options`）
- 执行引擎拆出 `report_builder`、`condition_eval`、`variable_context` 三个可测模块
- 前端测试从 22 增至 73，核心工具层行覆盖 88%；后端测试 103 → 112
- 生产编排补齐 PostgreSQL + Redis + 4 worker

## v1.0 — 2026-10

**核心功能成型**

- 接口管理、环境变量、测试用例、场景编排、Mock、定时任务、报告全链路打通
- JWT 双 Token、项目成员权限、审计日志、回收站
- 前端设计系统（tokens）、Tab 工作区、命令面板
- Docker 多阶段构建与 Compose 编排

## v0.1 — 2026-06

初始骨架：FastAPI + Vue 3，接口 CRUD 与单次执行。
