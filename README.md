# Unbound · 研时（Yanshi）

当前开工与恢复遵守[单执行者研发入口](AGENTS.md)，以唯一写权和最新交接为准。[四人分工](docs/specification-baseline/management/FOUR-CODEX.md)只保留历史追踪，不授并行写权。

面向备考者的学习工作台。任务、专注记录和错题先保存在浏览器中，再通过同步队列与服务端交换数据。用户端与运营后台共用一套 Vue 3 前端和 FastAPI 服务。

**[本地启动](docs/development/local.md) · [开发导航](docs/development/README.md) · [模块地图](docs/development/modules.md) · [运营手册](docs/operations/README.md) · [全部文档](docs/README.md)**

## 从哪里开始

| 目标 | 入口 |
| --- | --- |
| 跑起前后端 | [环境、初始化和启动](docs/development/local.md)，前端 `27341`，后端 `8000` |
| 接手一个改动 | [贡献指南](CONTRIBUTING.md) · [当前任务与交接](AGENTS.md) · [开发顺序](docs/development/next.md) |
| 找分支和旧成果 | [分支与 PR 盘点](docs/development/inventory-2026-12-12.md) · [累计修复与合并风险](docs/development/recovery-2026-12-12.md) · [Unbound 设计与验收](docs/history/unbound.md) |
| 查需求与验证 | [产品规则](docs/product/README.md) · [正式决策](docs/specification-baseline/spec/16-decision-log.md) · [验收清单](docs/acceptance-checklist.md) |
| 核对版本和发布 | [主线 CI](https://github.com/2667598938/yanshi/actions/workflows/ci.yml) · [阿里云 ECS 手册](deploy/aliyun/README.md) · [更新记录](CHANGELOG.md) |

## 仓库布局

| 位置 | 用途 |
| --- | --- |
| [web/](web/) | 用户端和后台页面、路由、本地数据库、同步与前端测试 |
| [server/](server/) | API、权限、业务服务、数据库迁移和后端测试 |
| [deploy/](deploy/) | ECS 运维与容器构建。`deploy/azure/` 仍含共用的 Dockerfile 和测试脚本 |
| [tools/](tools/) | 核对文档、分支变更、任务队列和 PR 状态 |
| [docs/](docs/README.md) | 开发指南、运营、产品、历史资料和工程规范 |
| [rebuild/r1-01a/](rebuild/r1-01a/) | 隔离的身份工程与验收。日常 Web 开发从 `web/`、`server/` 进入 |
| [.github/workflows/](.github/workflows/) | 测试、构建、迁移与发布流程 |

## 开发与验证

从最新 `main` 建独立分支，PR 目标为 `main`。按[提交约定](CONTRIBUTING.md)区分候选自测、独立审查和正式上线。配置好[本机环境](docs/development/local.md)后，在仓库根目录分别运行后端和前端检查。

```bash
(cd server && python -m pytest -q)
cd web
npm test
npm run build
```

- 常规后端回归使用合成资料；部分集成测试会使用本机 TCP、临时数据库或另配的本机 NewAPI。只跑下面的离线小集，不需要真实邮箱、API 密钥、生产配置或启动服务。
- **离线复核**（全新本地检出，从仓库根目录开始）：先记录 `git rev-parse HEAD`，再执行：
  ```sh
  cd web
  npm ci --offline --ignore-scripts --no-audit --no-fund
  node scripts/build-neural-demo.mjs
  git diff --exit-code -- public/previews/ai-neural.html
  npm exec --offline -- vitest run tests/ai-demo.test.js
  ```
  需要当前平台与锁文件匹配的 npm 缓存；缓存不完整应报告未验证，不自动联网重装。请勿在正在维护的依赖目录运行 `npm ci`。这只验证单文件演示及其确定性生成，不代替全量构建、真实模型调用、QQ 邮件送达或部署签收。
- 前端回归测试使用 Vitest + fake-indexeddb，覆盖实际 Dexie 库、Pinia store、账号切换、图片补传与备份序列化。

平台 AI 由管理端维护服务商、模型与额度。默认人工交易，真实支付、邮件送达、外部模型、音视频和正式部署需分别核对运行环境与验收证据。

## 许可

本仓库为专有代码，保留所有权利。许可限制见 [LICENSE](LICENSE)，安全问题见 [SECURITY.md](SECURITY.md)。第三方依赖清单见 [Python 锁文件](server/requirements.lock)与 [npm 锁文件](web/package-lock.json)。
