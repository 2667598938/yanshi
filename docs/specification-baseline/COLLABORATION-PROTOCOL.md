# 研时协作协议

## 当前协作模式

Owner 启用四通道并行，取代串行派工和交接锁。各通道可同时读、写、测试、推送自己的任务分支，无须等待其他通道空闲。旧卡与交接记录仅作证据。授权见 [AUTH-OWNER-PARALLEL](management/AUTHORIZATION-LEDGER.json)。

| 通道与分支前缀 | 独占写入范围 |
| --- | --- |
| `platform/` | 根目录 `AGENTS.md`、`README.md`、`CONTRIBUTING.md`、`CHANGELOG.md`、`SECURITY.md`、`CODEOWNERS`，以及 `.github/`、`deploy/`、`tools/` 和下列规范管理路径 |
| `backend/` | `server/` |
| `web/` | `web/` |
| `docs/` | `docs/` 中扣除规范管理路径后的部分 |

规范管理路径指 `docs/specification-baseline/` 下的 `management/`、`COLLABORATION-PROTOCOL.md`、`ENGINEERING-INDEX.md`、`DOUBAO-START-HERE.md`。未列路径只读。禁止用重命名、符号链接或生成物跨界。跨界需求按通道拆 PR 并互链，先落实共享合同，只有直接依赖方等待。遇到他人未提交修改时保留现场，另开工作树。

## 交付与验证

1. 按[任务流程](management/NEXT-TASK.md)刷新远端和分支，分别固定规范、代码父提交。各通道独立建分支和工作树，以 PR 记录进度。平台维护[静态队列](management/FOUR-CODEX-QUEUE.json)，登记与否不影响其他通道开工。
2. 一任务一 PR，目标 `main`。提交后回读候选 SHA、改动路径、命令、环境、退出码、证据和未运行项。硬依赖按合同与验收结果判断。历史 HIST、V-A、#426 和 #431 等阻断继续生效。禁止把缺失合同、候选规范或静态验证当作已通过的运行验收。
3. 自测、独立审计、合并和发布分别记录。独审由未参与编写者执行，绑定准确的候选 SHA，改动后重新审查。CI 全绿、核对当前基线、所需评审和合并规则后，在授权内用 merge commit。检查缺失或冲突时保留 PR 并写明原因。禁止强推、绕过保护或代签。
4. 仅使用隔离环境与合成数据。禁止公开密钥、数据库及未经审查的历史包，禁止触碰生产或真实服务。合并不授予发布权限。无生产授权时合并标题须含 `[images only]`，避免 Azure 晋级与部署。
