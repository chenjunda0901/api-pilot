# API Pilot

接口自动化测试平台：从接口管理、用例编写、场景编排，到批量执行与测试报告。后端 FastAPI + SQLAlchemy(async)，前端 Vue 3 + TypeScript，内置一套电商演示数据，克隆下来三分钟能跑通。

[![Backend CI](https://github.com/chenjunda0901/api-pilot/actions/workflows/backend-ci.yml/badge.svg?branch=main)](https://github.com/chenjunda0901/api-pilot/actions/workflows/backend-ci.yml)
[![Frontend CI](https://github.com/chenjunda0901/api-pilot/actions/workflows/frontend-ci.yml/badge.svg?branch=main)](https://github.com/chenjunda0901/api-pilot/actions/workflows/frontend-ci.yml)
[![Docker Build](https://github.com/chenjunda0901/api-pilot/actions/workflows/docker-build.yml/badge.svg?branch=main)](https://github.com/chenjunda0901/api-pilot/actions/workflows/docker-build.yml)
[![Local CI](https://img.shields.io/badge/local%20CI-bash%20scripts%2Fci--local.sh-informational)](scripts/ci-local.sh)
![Python](https://img.shields.io/badge/Python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green)
![Vue](https://img.shields.io/badge/Vue-3.5-brightgreen)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-blue)
![License](https://img.shields.io/badge/License-MIT-yellow)

![工作台](docs/screenshots/01-dashboard.png)

## 这是什么

一个完整的接口测试工作台，而不是接口调试器的壳子：

- **接口层**：分类树管理接口，支持 Apifox / OpenAPI 导入，环境变量做多环境切换
- **执行层**：单接口调试、参数化用例、线性场景（步骤间变量传递、断言、条件、数据驱动）
- **质量层**：Mock 规则、Cron 定时执行、执行报告、报告分享与对比
- **平台层**：JWT 双 Token、项目成员权限、审计日志、回收站、Prometheus 指标

规模（`git ls-files` 实测）：

| 维度 | 数量 |
|---|---:|
| 后端代码（`backend/app`） | 37,772 行 Python |
| 后端测试 | 1,093 行 / 112 个用例 |
| 前端代码 | 52,948 行 Vue + 17,761 行 TS + 22,681 行 CSS |
| 前端测试 | 73 个用例（工具层行覆盖 88%） |
| 对外 API | 176 条路径 / 239 个操作（OpenAPI 实测） |
| 页面组件 | 42 个组件 / 22 条路由 |

## 功能截图

| 接口调试 | 场景编排 |
|---|---|
| ![接口调试](docs/screenshots/02-api-editor.png) | ![场景编排](docs/screenshots/03-scenes.png) |

| 测试报告 | 移动端 |
|---|---|
| ![测试报告](docs/screenshots/04-reports.png) | ![移动端报告](docs/screenshots/05-mobile.png) |

## 技术亮点

挑几个能在面试里展开讲的。

**1. 执行引擎按职责拆开，每个部件都能单测**

一次执行涉及变量渲染、请求构建、断言求值、脚本沙箱、报告落库五件事。这些没有堆在一个 1600 行的大类里，而是拆成独立模块（`services/executor/`）：`variable_renderer`、`request_builder`、`assertion_engine`、`script_executor`、`condition_eval`、`report_builder`、`variable_context`。执行器只保留编排，其余部分可以脱离数据库单独测试——断言引擎、请求构建器、变量解析都有对应单测。

**2. 五层变量作用域 + 加密存储**

变量按 `runtime > case > env > project > global` 覆盖，支持 `{{var}}` 递归渲染与循环引用检测。标记为 secret 的变量用 Fernet 加密落库，密钥由 `SECRET_KEY` 派生，读取时在日志和响应里一律脱敏为 `<secret>`。

**3. SSRF 防护做成白名单，不是黑名单**

请求目标先过 `validate_request_url`：只允许 http/https，解析 DNS 后拒绝私网、回环、链路本地、CGNAT、云元数据地址（`169.254.169.254`）和 IPv6 映射地址；开发环境可通过配置放行 localhost，生产环境额外走 `ALLOWED_API_HOSTS` 白名单。这部分有 13 个单测覆盖各种地址段。

**4. 幂等与限流的存储后端可切换**

写操作走 `IdempotencyMiddleware`：LRU + TTL + 请求指纹，同一个 `Idempotency-Key` 重复提交返回首次结果。存储抽象成接口，配了 `REDIS_URL` 自动切 Redis（多 worker / 多副本下内存实现会失效），没配则回落进程内。限流器同理。

**5. 可观测性是可抓取的，不是日志里翻**

`/metrics` 输出 Prometheus 格式：QPS、状态码分布、延迟直方图（11 个桶）、慢请求计数、路由 Top50、并发水位、场景执行次数与失败数。健康检查分 `/health/live` 和 `/health/ready`，后者真实探 DB 与调度器，DB 不可用时返回 503 让编排器摘流量，调度器挂了只降级不摘流量。

**6. 前端有一套自己的设计系统**

1077 行 design token（色阶、四层阴影、8 级圆角、缓动曲线），全站单一图标库（lucide），HTTP 方法与状态徽章收敛成共用组件，业务 CSS 里不出现裸色值。375px 宽度下侧栏变抽屉、请求行分三行、报告卡纵向堆叠——不是"能点"而是能读。

## 架构

```
┌──────────────┐   /api/*   ┌──────────────────────────────────┐
│  Vue 3 SPA   │ ─────────▶ │  FastAPI                         │
│  Pinia/Vite  │            │  ├─ 中间件：Trace / Timeout      │
└──────────────┘            │  │          幂等 / 指标 / 日志   │
                            │  ├─ 路由层 24 个模块              │
                            │  ├─ 服务层 ── executor（执行引擎）│
                            │  │        ── mock_engine          │
                            │  │        ── report/import/export │
                            │  └─ 数据层 SQLAlchemy async       │
                            └──────────┬───────────────────────┘
                                       │
                          SQLite（单机）/ PostgreSQL（多 worker）
                          Redis（可选：幂等 + 限流）
```

细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)：请求生命周期、执行引擎时序、数据模型、中间件顺序。

## 快速开始

前置：Python 3.12、Node 22、pnpm 11.8。

```bash
git clone https://gitee.com/Lucifer701/api-pilot.git
cd api-pilot

# 终端 1：后端（首次启动自动建表 + 写入演示数据）
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 5000

# 终端 2：前端
cd frontend
pnpm install
pnpm run dev
```

打开 http://localhost:8080 ，演示账号 `admin` / `admin123`。接口文档在 http://localhost:5000/docs 。

首次启动会自动创建 6 个分类、16 个接口、22 个用例、4 个场景、6 份历史报告，登录后直接能点。

> **关于建表与迁移**：建表权威是 SQLAlchemy `Base.metadata.create_all`（应用启动执行），全新环境不需要跑迁移。`backend/alembic/` 保留历史增量迁移，但与 models 尚未完全对齐，**不建议对已有库执行 `alembic upgrade head`**；迁移链重建已列入待办。改结构时先改 `app/models/`，应用启动即同步。

Docker（可选）：

```bash
docker compose up -d                    # 单机：SQLite
docker compose -f docker-compose.prod.yml up -d   # 生产：PG + Redis + 4 worker
```

## 测试与质量

| 层 | 规模 | 命令 | 门禁 |
|---|---|---|---|
| 后端单元测试 | 112 用例 | `cd backend && pytest` | 覆盖率 ≥ 28%（当前 30.1%） |
| 前端单元测试 | 73 用例 | `cd frontend && pnpm exec vitest run --coverage` | 工具层 lines 65% / branches 55%（当前 88%） |
| 端到端 | 10 个 spec | `cd frontend && pnpm exec playwright test` | 夜间回归 |

后端用例覆盖执行引擎（断言/变量渲染/脚本沙箱）、Mock 场景匹配、SSRF 地址校验、导入器解析、指标聚合、健康探针、数据库方言适配。

一条命令复现全部 CI：

```bash
bash scripts/ci-local.sh      # 或 make ci
```

CI 定义在 `.github/workflows/`，四个 workflow（后端 / 前端 / 镜像 / 夜间 E2E），触发条件、门禁与本地命令一一对应；不需要等流水线，`scripts/ci-local.sh` 就能在本地跑同一套检查。细节见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#ci)。

## 目录结构

```
api-pilot/
├── backend/
│   ├── app/
│   │   ├── middleware/     # trace、超时、幂等、指标、结构化日志
│   │   ├── routers/        # 24 个路由模块
│   │   ├── services/       # 业务逻辑
│   │   │   └── executor/   # 执行引擎（7 个可单测模块）
│   │   ├── models/         # SQLAlchemy 模型
│   │   └── utils/          # SSRF 校验、密码、加密、调度
│   └── tests/              # 112 个用例
├── frontend/
│   ├── src/
│   │   ├── components/     # 42 个组件
│   │   ├── composables/    # 组合式函数
│   │   ├── stores/         # Pinia
│   │   ├── styles/         # design token + 响应式
│   │   └── views/          # 页面
│   └── e2e/                # Playwright
├── docs/                   # 架构、决策、开发、功能文档
├── scripts/ci-local.sh     # 本地复现 CI
├── Makefile
└── .github/workflows/      # 4 个 workflow
```

## 文档

| 文档 | 内容 |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 分层、请求链路、执行引擎、数据模型、中间件 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 关键技术选型的取舍记录（ADR） |
| [docs/FEATURES.md](docs/FEATURES.md) | 功能清单、API 概览、Mock 规则、E2E 用例表 |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | 开发环境、命令、代码约定、CI 对应关系 |
| [CHANGELOG.md](CHANGELOG.md) | 版本迭代记录 |

## 关于作者

陈俊达，12 年软件测试经验，其中 7 年测试团队管理（5 人团队，负责电商交易平台的质量体系）。本项目由个人发起并主导，负责需求分析、架构决策与模块设计；以 AI 编码工具辅助实现，本人负责代码审查、测试设计与验收，交付质量由本人负责。项目用来验证"测试平台该怎么做"的想法，也是工程能力的展示样本。

方向：测试开发 / 质量工程 / 测试团队管理。邮箱：13715316503@163.com

## License

MIT
