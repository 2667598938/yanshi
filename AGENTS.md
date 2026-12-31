# 研时仓库开发入口

先读[四通道协议](docs/specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式)和[任务流程](docs/specification-baseline/management/NEXT-TASK.md)。从最新 `origin/main` 开独立工作树和 `<通道>/<任务>` 分支，一任务一 PR，目标 `main`。开工和恢复先核对授权、依赖、已有修改、远端候选与检查。各通道并行开工，无全局领取、交接锁或其他通道前置确认。

- platform 独占根目录 AGENTS、README、CONTRIBUTING、CHANGELOG、SECURITY、CODEOWNERS，以及 `.github/`、`deploy/`、`tools/`、规范目录的 `management/` 和协议列出的三个入口。
- backend 独占 `server/`，web 独占 `web/`，docs 独占扣除上述平台路径的 `docs/`。其余路径未分配。跨界改动拆 PR，由对应通道负责。

在各自 PR 记录任务、规范和代码父 SHA、验证与下一步。旧卡只供追溯。运行 `python3 tools/codex_queue.py` 和 `python3 -m unittest discover -s tools -p 'test_codex_*.py'`。独立审计绑定准确候选，CI 全绿后按合并门禁交付。仅合成数据，禁止碰生产、真实密钥和用户数据。
