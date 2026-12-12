# Unbound · Yanshi

面向备考者的学习工作台。前端用 Vue 3 和 IndexedDB 保存任务、专注记录和错题，再通过同步队列与 FastAPI 服务交换数据。用户端与运营后台共用同一套 Web 工程。

**[本地启动](docs/development/local.md) · [开发导航](docs/development/README.md) · [模块地图](docs/development/modules.md) · [运营手册](docs/operations/README.md) · [全部文档](docs/README.md)**

## 从哪里开始

| 目标 | 入口 |
| --- | --- |
| 跑起前后端 | [环境、初始化和启动](docs/development/local.md)，前端 `27341`，后端 `8000` |
| 接手一个改动 | [贡献指南](CONTRIBUTING.md) · [当前任务与交接](AGENTS.md) · [开发顺序](docs/development/next.md) |
| 找分支和旧成果 | [分支与 PR 盘点](docs/development/inventory-2026-12-12.md) · [改版和 AI 集成](docs/development/integration-2026-12-12.md) · [Unbound 设计与验收](docs/history/unbound.md) |
| 查需求与验证 | [产品规则](docs/product/README.md) · [正式决策](docs/specification-baseline/spec/16-decision-log.md) · [验收清单](docs/acceptance-checklist.md) |
| 核对版本和发布 | [主线 CI](https://github.com/2667598938/yanshi/actions/workflows/ci.yml) · [阿里云 ECS 手册](deploy/aliyun/README.md) · [更新记录](CHANGELOG.md) |

## 仓库布局

| 位置 | 用途 |
| --- | --- |
| [web/](web/) | 用户端和后台页面、路由、本地数据库、同步与前端测试 |
| [server/](server/) | API、权限、业务服务、数据库迁移和后端测试 |
| [deploy/](deploy/) | ECS 运维与容器构建。`deploy/azure/` 仍含共用的 Dockerfile 和测试脚本 |
| [tools/](tools/) | 检查文档、任务队列和 PR 状态 |
| [docs/](docs/README.md) | 开发指南、运营、产品、历史资料和工程规范 |
| [rebuild/r1-01a/](rebuild/r1-01a/) | 隔离的身份工程与验收。日常 Web 开发从 `web/`、`server/` 进入 |
| [.github/workflows/](.github/workflows/) | 测试、构建、迁移与发布流程 |

## 当前协作方式

基于最新 `main` 切独立分支，按[单执行者协议](docs/specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式)串行交接，PR 目标为 `main`。历史多人派工和旧版重建资料保留在[历史索引](docs/history/README.md)。合并、独立验收和上线分别留证。

平台 AI 由管理端维护服务商、模型与额度。默认人工交易，真实支付、邮件送达、外部模型、音视频和正式部署需分别核对运行环境与验收证据。

## 许可

本仓库为专有代码，保留所有权利。许可限制见 [LICENSE](LICENSE)，安全问题见 [SECURITY.md](SECURITY.md)。第三方依赖清单见 [Python 锁文件](server/requirements.lock)与 [npm 锁文件](web/package-lock.json)。
