# 开发指南

## 环境要求

| 工具 | 版本 | 说明 |
|---|---|---|
| Python | 3.12 | 后端与测试 |
| Node.js | 22+ | 前端构建（pnpm 11 需要 Node 22） |
| pnpm | 11.8 | 由 `package.json` 的 `packageManager` 锁定 |
| Docker | 24+（可选） | 容器化部署 |

## 安装与启动

```bash
# 后端
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 5000

# 前端
cd frontend
pnpm install
pnpm run dev
```

前端 8080，`/api` 由 Vite 代理到 5000；后端接口文档 `/docs`。

## 常用命令

```bash
# 后端
ruff check app tests            # 静态检查
pytest -q                       # 全部测试
pytest --cov=app --cov-fail-under=28   # 覆盖率门禁

# 前端
pnpm run typecheck              # vue-tsc
pnpm run lint                   # eslint
pnpm exec vitest run --coverage # 单元测试 + 覆盖率门禁
pnpm run build                  # 生产构建
pnpm exec playwright test       # E2E（需先起前后端）

# 一键复现 CI
bash scripts/ci-local.sh
make ci
```

## CI 对照

| Workflow | 本地等价命令 | 门禁 |
|---|---|---|
| `backend-ci.yml` | `bash scripts/ci-local.sh backend` | 覆盖率 ≥ 28% |
| `frontend-ci.yml` | `bash scripts/ci-local.sh frontend` | 工具层 lines 65% / branches 55% |
| `docker-build.yml` | `docker build -f Dockerfile.backend .` | 构建成功 |
| `frontend-e2e-nightly.yml` | `pnpm exec playwright test` | E2E 全通过 |

CI 里多一步"启动冒烟"：起 uvicorn、轮询 `/api/health`、拉 `/metrics`，验证全新环境能跑起来，不只是单测通过。

## 代码约定

### 后端

- **分层**：router 只做参数校验与编排；业务逻辑放 `services/`；SQL 不写在 router。
- **事务**：请求级事务由 `get_db()` 管理，router 不出现 `db.begin()`/`db.commit()`；服务层需要自增 ID 时用 `flush()`。
- **异常**：业务错误用 `raise_biz(ErrorCodes.XXX)`，不要 `raise HTTPException` 散落各处。
- **日志**：用结构化 logger，带 `trace_id`；禁止打印密钥、Token、完整请求体。
- **测试**：新增纯逻辑模块必须配套单测；涉及地址、加密、解析的边界要有反例。

### 前端

- **组件**：页面级组件放 `views/`，可复用放 `components/`；超过 300 行的逻辑抽 composable。
- **状态**：跨页面状态进 Pinia，页面内状态用 `ref`/`reactive`，不滥用全局 store。
- **样式**：只用 `styles/tokens.css` 的变量，不写裸色值；图标统一 `lucide-vue-next`。
- **请求**：统一走 `api/request.ts`，不直接用 axios/fetch；错误提示用 `showFriendlyError`。
- **可访问性**：交互元素要有 `aria-label`，危险操作要二次确认并写明影响范围。

### 提交

- 提交信息写"做了什么 + 为什么"，不写"update"。
- 改 CI、依赖、构建配置时，同步更新 `scripts/ci-local.sh` 与本文档。

## 数据库

- 建表权威：`Base.metadata.create_all`（应用启动执行）。
- `alembic/` 是历史增量迁移，与 models 尚未完全对齐，**不要对已有库执行 `alembic upgrade head`**。
- 改表结构：先改 `app/models/`，启动即生效；需要对外发版时再补迁移。
- 备份：`backend/data/api_pilot.db` 直接复制即可（SQLite 单文件）。

## 常见问题

**pnpm 版本不匹配**
```bash
corepack enable && corepack prepare pnpm@11.8.0 --activate
```

**端口被占用**
```bash
lsof -i :5000    # macOS/Linux
netstat -ano | findstr :5000   # Windows
```

**SQLite 报 database is locked**
确认只有一个后端进程在写；SQLite 用 WAL + NullPool，多进程并发写会锁表，生产请切 PostgreSQL。

**测试数据残留**
删除 `backend/data/api_pilot.db` 重启即可重新播种（演示数据由启动逻辑生成）。

**前端依赖装不上**
删除 `node_modules` 与 `pnpm-lock.yaml` 之外的缓存：`pnpm store prune`，然后 `pnpm install --frozen-lockfile`。
