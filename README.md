# API Pilot

> 企业级接口自动化测试平台 — 支持 API 管理、测试用例编写、场景编排、定时调度和测试报告分析

[![CI](https://img.shields.io/badge/CI-GitHub_Actions_4_workflows-blue)](https://github.com/chenjunda0901/api-pilot/actions) [![Local CI](https://img.shields.io/badge/local%20CI-bash%20scripts%2Fci--local.sh-informational)](scripts/ci-local.sh)

[Python](https://img.shields.io/badge/Python-3.12-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-0.115-green) ![Vue](https://img.shields.io/badge/Vue-3.5-brightgreen) ![TypeScript](https://img.shields.io/badge/TypeScript-5.7-blue) ![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 目录

- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [快速开始](#快速开始)
  - [本地开发启动](#本地开发启动)
- [目录结构](#目录结构)
- [API 概览](#api-概览)
- [执行引擎](#执行引擎)
- [测试](#测试)
  - [后端测试](#后端测试)
  - [前端 E2E 测试](#前端-e2e-测试)
  - [CI/CD](#cicd)
- [贡献指南](#贡献指南)
- [设计文档](#设计文档)
- [License](#license)

---

## 功能特性

- **项目管理** — 多项目支持，成员权限管理
- **接口管理** — 分类树结构，支持 Apifox / OpenAPI 导入
- **环境管理** — 多环境配置，变量替换
- **测试用例** — 参数化用例，自动断言
- **场景编排** — 线性 / 图结构场景，支持步骤依赖
- **执行引擎** — 支持单步 / 场景 / 全量执行，带变量提取和渲染
- **Mock 服务** — 灵活的 Mock 规则配置，支持延迟模拟和自定义响应头
- **定时调度** — Cron 表达式定时执行
- **报告系统** — 详细执行报告，支持分享

## 技术栈

### 后端

| 组件 | 技术选型 |
|------|---------|
| 框架 | FastAPI 0.115 |
| 数据库 | SQLite + SQLAlchemy (async, aiosqlite) |
| 迁移工具 | Alembic |
| 认证 | JWT |
| 任务调度 | APScheduler |
| 测试 | pytest + pytest-asyncio (asyncio_mode=auto) |
| 代码质量 | Ruff (lint + format) |

### 前端

| 组件 | 技术选型 |
|------|---------|
| 框架 | Vue 3.5 + TypeScript 5.7 |
| 构建工具 | Vite 6 |
| UI 组件 | Element Plus 2.9 |
| 状态管理 | Pinia |
| 路由 | Vue Router (Hash 模式) |
| 编辑器 | Monaco Editor |
| 测试 | Playwright 1.50 (chromium) |

### DevOps

| 组件 | 技术选型 |
|------|---------|
| 容器化 | Docker (多阶段构建) |
| 编排 | Docker Compose |
| CI | GitHub Actions (4 workflows) |
| 代码规范 | TypeScript Strict Mode + vue-tsc |

## 快速开始

### 前置依赖

| 工具 | 版本要求 |
|------|---------|
| Python | >= 3.12 |
| Node.js | >= 20 |
| pnpm | 11.8（由 `packageManager` 锁定） |

### 1. 克隆项目

```bash
git clone https://gitee.com/Lucifer701/api-pilot.git
cd api-pilot
```

### 2. 启动后端

```bash
cd backend

# 安装依赖
pip install -r requirements.txt

# 启动开发服务器（首次启动自动建表并写入演示数据）
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 5000
```

后端默认运行在 **`http://localhost:5000`**，API 文档地址 **`http://localhost:5000/docs`**。

> **关于建表与迁移**：本项目以 SQLAlchemy `Base.metadata.create_all` 作为建表权威——应用启动时自动建全量表并写入演示数据，**无需先执行任何迁移命令**。
>
> `backend/alembic/` 保留了历史增量迁移（2026-05 之后的结构变更记录）。需要注意的是：迁移基线只覆盖部分表，其余表由 `create_all` 创建，两者尚未完全对齐，因此**不建议对已有库直接执行 `alembic upgrade head`**（会因表已存在而中断）。迁移链重建（以 `create_all` 结果生成基线 + `alembic stamp head` 对齐存量库）已列入待办。
>
> 改表结构的正确姿势：先在 `app/models/` 修改模型，应用启动自动同步；对外发版时再补一条 Alembic 迁移，并在 CI 中校验。

### 3. 启动前端

另开一个终端窗口：

```bash
cd frontend

# 安装依赖
pnpm install

# 启动开发服务器
pnpm run dev
```

前端默认运行在 **`http://localhost:8080`**，开发模式下 `/api` 请求自动代理到后端 5000 端口。

### 4. 访问系统

打开浏览器访问 **`http://localhost:8080`**。

系统首次启动时自动建表，并创建演示项目与接口数据。演示账号：`admin` / `admin123`（首次登录后请修改密码）。

### (可选) Docker 部署

项目也支持 Docker 一键部署（详见 Dockerfile），但非必需：

```bash
docker compose up -d
```

## 目录结构

```
api-pilot/
├── backend/
│   ├── app/
│   │   ├── config.py       # 应用配置（端口/数据库/密钥）
│   │   ├── main.py         # 应用入口
│   │   ├── core/           # 核心异常
│   │   ├── middleware/     # 中间件（认证）
│   │   ├── models/         # 数据模型（16 个）
│   │   ├── routers/        # API 路由（24 个模块，240+ 端点）
│   │   ├── schemas/        # Pydantic 模型
│   │   ├── services/       # 业务逻辑
│   │   │   └── executor/   # 执行引擎（线性/图/断言/变量渲染）
│   │   └── utils/          # 工具函数
│   ├── alembic/            # 数据库迁移
│   ├── data/               # SQLite 数据文件（首次启动自动创建）
│   └── tests/              # 后端测试（冒烟：可运行性基线）
├── frontend/
│   ├── src/
│   │   ├── api/            # API 请求封装
│   │   ├── components/     # Vue 组件
│   │   ├── composables/    # 组合式 API
│   │   ├── constants/      # 常量定义
│   │   ├── layouts/        # 布局组件
│   │   ├── router/         # 路由配置
│   │   ├── stores/         # Pinia Store
│   │   ├── styles/         # 全局样式
│   │   ├── types/          # TypeScript 类型定义
│   │   ├── utils/          # 工具函数
│   │   └── views/          # 页面视图
│   └── e2e/                # E2E 测试（10 个 spec，14+ 测试用例）
├── .github/workflows/
│   ├── backend-ci.yml      # 后端 CI：ruff → pytest+覆盖率 → 启动冒烟
│   ├── frontend-ci.yml     # 前端 CI：typecheck → eslint → vitest → build
│   ├── frontend-e2e-nightly.yml  # E2E 夜间回归（Playwright）
│   └── docker-build.yml    # 镜像构建（可选推送）
├── scripts/ci-local.sh     # 本地一键复现 CI（与 workflow 步骤等价）
├── Makefile                # make ci / dev / test / lint 入口
├── Dockerfile.backend      # 后端 Docker 多阶段构建（可选）
├── Dockerfile.frontend     # 前端 Docker 多阶段构建（可选）
├── docker-compose.yml      # 单机编排（SQLite，可选）
├── docker-compose.prod.yml # 生产编排（PostgreSQL + Redis + 4 worker）
├── .dockerignore           # Docker 构建忽略规则
```

## API 概览

所有 API 端点前缀为 `/api`，认证接口除外。认证方式为 JWT Bearer Token。

### 认证模块

| 端点 | 方法 | 功能 | 认证 |
|------|------|------|------|
| `/api/auth/register` | POST | 用户注册 | 否 |
| `/api/auth/login` | POST | 用户登录，返回 JWT Token | 否 |
| `/api/auth/refresh` | POST | 刷新 Token | 是 |
| `/api/auth/me` | GET | 获取当前用户信息 | 是 |

### 核心业务模块

| 路由前缀 | 功能 | 主要端点 |
|---------|------|---------|
| `/api/projects` | 项目管理 | CRUD + 成员管理 |
| `/api/categories` | 接口分类 | 分类树 CRUD |
| `/api/apis` | 接口定义 | CRUD + 导入（Apifox/OpenAPI） |
| `/api/environments` | 环境管理 | CRUD，多 Base URL 配置 |
| `/api/cases` | 测试用例 | CRUD，参数化配置 |
| `/api/scenes` | 场景管理 | CRUD，步骤编排 |
| `/api/scene-categories` | 场景分类 | 分类树 CRUD |
| `/api/run` | 测试执行 | 单步 / 场景 / 全量执行 |
| `/api/reports` | 测试报告 | 查询 / 详情 / 分享 |
| `/api/mock` | Mock 规则 | CRUD，启用/禁用切换 |
| `/api/import-export` | 导入导出 | 项目级导入导出 |
| `/api/search` | 全局搜索 | 跨模块全文搜索 |
| `/api/system` | 系统管理 | 健康检查 / 配置信息 |

### Mock 服务详情

Mock 服务支持灵活的规则配置，适用于前后端分离开发中的接口模拟：

- **匹配条件** — 按请求方法（GET/POST/PUT/DELETE）和路径匹配
- **响应配置** — 自定义状态码、响应头、响应体
- **延迟模拟** — 可配置响应延迟（毫秒），模拟真实网络环境
- **启用控制** — 每条规则可独立启用/禁用

## 执行引擎

| 组件 | 说明 |
|------|------|
| **LinearExecutor** | 线性执行器，按顺序执行步骤，支持变量提取和断言 |
| **ExecutionEngine** | 图执行器，支持步骤依赖和拓扑排序 |
| **AssertionEngine** | 断言引擎，支持 JSONPath 提取和多种比较操作 |
| **VariableRenderer** | 变量渲染器，支持 `{{variable}}` 模板语法 |

## 测试

### 后端测试

当前 112 个用例，覆盖执行引擎（断言/变量渲染/脚本沙箱）、Mock 场景匹配、SSRF 防护、导入器、指标聚合与健康探针。

```bash
cd backend

# 运行全部测试
pytest

# 运行单个文件
pytest tests/test_mock_engine.py

# 带覆盖率报告（CI 门禁 28%，当前基线 30%）
pytest --cov=app --cov-report=term-missing --cov-fail-under=28
```

### 前端单元测试

当前 73 个用例，覆盖工具层（safeAccess/deepEqual/json/retry/validation）、tabsStore、useSWR 与 useSubmitLock；覆盖率门禁 lines 65 / branches 55。

```bash
cd frontend
pnpm exec vitest run --coverage
```

### 前端 E2E 测试

```bash
cd frontend

# 安装 Playwright 浏览器（首次）
pnpm exec playwright install chromium

# 启动后端（终端 1）
cd backend && python -m uvicorn app.main:app --host 0.0.0.0 --port 5000

# 启动前端（终端 2）
cd frontend && pnpm run dev

# 运行 E2E 测试（终端 3）
pnpm exec playwright test

# 运行单个测试文件
pnpm exec playwright test e2e/user-08-power-user.spec.ts

# 查看 HTML 报告
pnpm exec playwright show-report
```

E2E 测试覆盖范围：

| 测试文件 | 覆盖场景 |
|---------|---------|
| `user-01-new-user.spec.ts` | 新用户注册与首次上手流程 |
| `user-02-developer.spec.ts` | 开发者角色：接口定义与调试 |
| `user-03-tester.spec.ts` | 测试角色：用例编写与执行 |
| `user-04-qa-manager.spec.ts` | QA 经理角色：报告与质量看板 |
| `user-05-project-admin.spec.ts` | 项目管理员：成员与权限管理 |
| `user-06-doc-maintainer.spec.ts` | 文档维护角色 |
| `user-07-mock-user.spec.ts` | Mock 规则配置与启用切换 |
| `user-08-power-user.spec.ts` | 高频用户全功能操作 |
| `user-09-readonly-guest.spec.ts` | 只访客权限边界（404 / 无权限） |
| `user-10-concurrent.spec.ts` | 并发操作场景 |
| `full-feature-test.spec.ts` | 全功能端到端回归 |

### CI/CD

持续集成定义在 `.github/workflows/`（Gitee 为主仓，GitHub 为镜像并承载 Actions）。四个 workflow：

| Workflow | 触发 | 内容 | 门禁 |
|---|---|---|---|
| `backend-ci.yml` | push/PR（`backend/**`） | ruff → pip-audit → pytest+覆盖率 → uvicorn 启动冒烟（`/api/health`） | 覆盖率 ≥ 28% |
| `frontend-ci.yml` | push/PR（`frontend/**`） | vue-tsc → eslint → vitest+覆盖率 → vite build | 工具层 lines ≥ 65% / branches ≥ 55% |
| `docker-build.yml` | push `main` / `v*` tag | buildx 构建前后端镜像；配置 `DOCKER_USERNAME`+`DOCKER_PASSWORD` 时推送，否则仅构建验证 | 构建成功 |
| `frontend-e2e-nightly.yml` | 每日 04:30 / 手动 | 拉起后端+前端，Playwright 全量 E2E，失败上传 report/trace | E2E 全通过 |

工程约束：所有 workflow 都有 `permissions: contents: read`、`concurrency` 取消同分支重复运行、`timeout-minutes` 上限；pnpm 版本与 `package.json` 的 `packageManager`（11.8.0）对齐，避免 lockfile 漂移；后端 CI 额外验证"全新环境能起来"，不只跑单测。

#### 本地一键复现

CI 步骤都可在本地等价执行，不需要等 Actions：

```bash
bash scripts/ci-local.sh          # 后端 + 前端全量
bash scripts/ci-local.sh backend  # 仅后端（ruff + pytest + 启动冒烟）
bash scripts/ci-local.sh frontend # 仅前端（typecheck + lint + vitest + build）

# 或
make ci
```

## 贡献指南

欢迎贡献代码！请遵循以下流程：

1. **Fork 项目** 并创建你的特性分支
2. **遵循代码规范**：
   - 后端：Ruff 规范（`ruff check backend/`）
   - 前端：TypeScript Strict Mode（`vue-tsc --noEmit`）
3. **编写测试** — 新功能需包含对应的后端测试或前端 E2E 测试
4. **提交前检查**：
   ```bash
   bash scripts/ci-local.sh   # 等价于 CI 全流程
   # 或分端执行
   make ci-backend && make ci-frontend
   ```
5. **提交 PR** 到 `main` 分支，CI 自动运行

### 开发环境要求

| 工具 | 版本要求 |
|------|---------|
| Python | >= 3.12 |
| Node.js | >= 20 |
| pnpm | 11.8（由 `packageManager` 锁定） |
| Docker (可选) | >= 24.0 |

## 设计文档

项目设计文档和实现计划在项目演进过程中持续迭代。相关设计细节可参考 Git 历史记录或项目 Issues。

## License

MIT
