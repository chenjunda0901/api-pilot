# 功能清单

## 模块

| 模块 | 能力 |
|---|---|
| 接口管理 | 分类树、接口 CRUD、Apifox / OpenAPI 导入、标签、快照与回滚、回收站 |
| 环境管理 | 多环境、多 Base URL、环境变量、快速切换 |
| 测试用例 | 参数化用例、断言配置、前置/后置脚本、用例复制 |
| 场景编排 | 步骤编排、条件、循环、变量传递、数据驱动、失败策略、Cookie 共享 |
| 执行引擎 | 单接口 / 用例 / 场景 / 项目全量执行，变量提取与渲染 |
| Mock 服务 | 规则匹配（方法/路径/头/体）、延迟模拟、动态响应、命中日志 |
| 定时调度 | Cron 表达式、启用/禁用、执行历史 |
| 测试报告 | 执行详情、步骤快照、断言明细、通过率、报告分享与对比 |
| 平台能力 | 项目成员与权限、审计日志、全局搜索、命令面板（Ctrl+K） |

## API 概览

统一前缀 `/api/v1`，除登录/注册外均需 JWT。

| 前缀 | 功能 |
|---|---|
| `/api/v1/auth` | 注册、登录、刷新、登出、改密、找回密码 |
| `/api/v1/projects` | 项目 CRUD、成员、权限 |
| `/api/v1/categories` | 接口分类树 |
| `/api/v1/apis` | 接口定义、调试、历史、快照 |
| `/api/v1/environments` | 环境与服务地址 |
| `/api/v1/variables` | 变量（含加密 secret） |
| `/api/v1/cases` | 测试用例与断言 |
| `/api/v1/scenes` | 场景与步骤 |
| `/api/v1/run` | 单步/场景/全量执行 |
| `/api/v1/reports` | 报告查询、详情、分享、对比 |
| `/api/v1/mock` | Mock 规则与命中日志 |
| `/api/v1/import-export` | 项目导入导出 |
| `/api/v1/search` | 全局搜索 |
| `/api/v1/system` | 健康、指标、配置 |

完整契约见运行中的 `/docs`（OpenAPI），共 176 条路径 / 239 个操作。

## Mock 规则

- 匹配：方法、路径、Header、Query、Body（支持嵌套字段与数组取值）
- 响应：状态码、响应头、响应体（静态 JSON 或按 Schema 生成）
- 动态：随机值、时间戳、延迟模拟
- 多条规则按优先级匹配，可单条启停，命中记录可在页面查看

## E2E 用例

| 文件 | 覆盖 |
|---|---|
| `user-01-new-user.spec.ts` | 注册与首次上手 |
| `user-02-developer.spec.ts` | 接口定义与调试 |
| `user-03-tester.spec.ts` | 用例编写与执行 |
| `user-04-qa-manager.spec.ts` | 报告与质量看板 |
| `user-05-project-admin.spec.ts` | 成员与权限 |
| `user-06-doc-maintainer.spec.ts` | 文档维护 |
| `user-07-mock-user.spec.ts` | Mock 规则配置 |
| `user-08-power-user.spec.ts` | 高频全功能路径 |
| `user-09-readonly-guest.spec.ts` | 只读权限边界 |
| `user-10-concurrent.spec.ts` | 并发操作 |
| `full-feature-test.spec.ts` | 全功能回归 |

## 内置演示数据

启动时自动生成（`admin` 账号专属副本）：

- 6 个接口分类、16 个接口、22 个用例
- 4 个场景（下单全流程、批量巡检、异常链路、看板验证）
- 3 个环境、10 个变量
- 6 份历史报告（含一份 60% 通过率的失败样本，用于演示诊断）
