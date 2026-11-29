# 技术决策记录（ADR）

记录"为什么这么做"以及代价。每条包含背景、决策、代价、现状。

## ADR-01 后端选 FastAPI + async SQLAlchemy

**背景**：执行引擎会并发发 HTTP、批量跑场景，同步框架下容易把线程池打满。

**决策**：FastAPI + 全异步链路（httpx、aiosqlite/asyncpg、SQLAlchemy 2.0 async）。

**代价**：异步上下文里任何同步阻塞（文件 IO、CPU 重活）都会拖慢事件循环，必须显式用 `run_in_executor` 或拆进程；调试栈比同步深。

**现状**：执行、Mock、报告导出都在异步链路内；脚本沙箱用独立线程 + 超时隔离。

## ADR-02 SQLite 起步，PostgreSQL 作为生产形态

**背景**：个人项目要"克隆即可跑"，不能强制装数据库；但 SQLite 单写者模型撑不住多 worker。

**决策**：默认 SQLite（WAL + NullPool），提供 `docker-compose.prod.yml` 切 PostgreSQL 16 + PgBouncer 形态，`--workers 4`。

**代价**：两套方言要分别验证；SQLite 上能跑的 SQL 到 PG 不一定等价（JSON 函数、时间类型）。

**现状**：`database.py` 按方言生成 `connect_args`（asyncpg 用 `server_settings.statement_timeout`，psycopg2 用 `options`），有单测覆盖；PG 形态未在本机实跑（无 Docker 环境）。

## ADR-03 自研执行引擎，不接 pytest/JMeter

**背景**：现成工具能力强，但场景编排、变量作用域、报告结构都要跟平台数据模型绑定。

**决策**：自研轻量执行器，把 HTTP 执行、断言、变量渲染、脚本拆成独立模块，复用标准断言语义（JSONPath 等）。

**代价**：协议支持面窄（只有 HTTP），压测能力没有，复杂流程控制要自己实现。

**现状**：覆盖 HTTP + 断言 + 变量 + 条件 + 循环 + 数据驱动，够平台自身场景使用。

## ADR-04 建表用 create_all，Alembic 只记增量

**背景**：早期迭代快，表结构频繁变化，写迁移跟不上；先保证能跑。

**决策**：应用启动 `Base.metadata.create_all` 建表，Alembic 记录部分增量变更。

**代价**：迁移链与 models 脱节，全新库跑 `alembic upgrade head` 会在 `ALTER TABLE project_members` 处中断；存量库 `alembic_version` 为空。

**现状**：README 与本文档明确"建表以 create_all 为准，不要对已有库跑 upgrade"。**重建基线（用 create_all 结果生成初始迁移 + stamp 存量库）是待办**，不是已完成项。

## ADR-05 变量加密用 Fernet，不引入 KMS

**背景**：环境变量里有密码、Token，不能明文落库；个人项目没有 KMS。

**决策**：`cryptography.Fernet`，密钥由 `SECRET_KEY` 派生（支持独立配置），secret 变量加密存储，读取时按需解密、输出脱敏。

**代价**：密钥轮换要全量重加密；`SECRET_KEY` 泄露等于全部 secret 泄露。

**现状**：加密/解密/脱敏有单测；生产启动强制校验 `SECRET_KEY` 长度与 CORS 配置。

## ADR-06 前端自建设计系统，不做 Element Plus 主题包

**背景**：组件库默认样式与目标视觉差距大，用主题变量改不动布局级差异。

**决策**：维护 `tokens.css`（色阶、阴影、圆角、动效、毛玻璃），业务样式全部引用变量；组件库只做交互与可访问性底座。

**代价**：样式维护成本在自己身上；`:deep()` 覆盖组件库内部类名会随版本升级失效。

**现状**：业务 CSS 已无裸色值（图表主题除外）；图标收敛为 lucide 一套；方法/状态徽章共用组件。

## ADR-07 页面用 Tab 工作区 + KeepAlive

**背景**：测试人员会在多个接口/场景之间来回切，每次重新加载会丢编辑状态。

**决策**：`tabsStore` 管理打开页签，`KeepAlive` 缓存（上限 5），dirty 状态阻止误关闭。

**代价**：内存占用上升；缓存页面的数据新鲜度要自己处理（手动刷新/失效策略）。

**现状**：页签持久化到 localStorage，刷新后恢复；未保存改动离开时弹确认。

## ADR-08 幂等做成中间件，而不是每个接口自己写

**背景**：网络重试、双击提交会造成重复创建。

**决策**：`IdempotencyMiddleware` 统一拦截写方法，按 `Idempotency-Key` + 请求指纹缓存首次响应。

**代价**：缓存需要存储后端（内存或 Redis）；指纹计算有开销；流式响应不能缓存。

**现状**：内存 LRU + TTL 默认，配 `REDIS_URL` 自动切 Redis；接口只需带 header，无需改业务代码。

## ADR-09 SSRF 用白名单 + 环境开关

**背景**：平台让用户填任意 URL，等于把服务器当代理，能访问内网和云元数据。

**决策**：DNS 解析后校验 IP 段，拒绝私网/回环/链路本地/CGNAT/元数据地址/IPv6 映射；开发环境放行 localhost；生产额外走 `ALLOWED_API_HOSTS`。

**代价**：合法内网测试场景要显式加白名单；DNS 重绑定需要二次校验（当前在连接前校验一次）。

**现状**：13 个单测覆盖地址段；生产配置启动期校验。

## ADR-10 CI 双轨：GitHub Actions + 本地脚本

**背景**：代码主仓在 Gitee，Gitee 不执行 GitHub Actions；只写 workflow 会变成"看不见结果的红叉"。

**决策**：workflow 保持标准 GitHub Actions 写法；同时提供 `scripts/ci-local.sh` 与 `make ci`，与 workflow 步骤一一对应，任何人 clone 后可在本地验证。

**代价**：两处步骤要同步维护，改 CI 得同时改脚本。

**现状**：本地脚本覆盖后端 lint/test/启动冒烟与前端 typecheck/lint/test/build；README 与 DEVELOPMENT 都指向它。
