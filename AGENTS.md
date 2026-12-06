# 研时仓库开发入口

Codex 1、2、3 负责持续交付，Codex 4、5 按可用时间支援。开工和恢复时先读[当前分工与开工指令](docs/specification-baseline/management/FOUR-CODEX.md)，从[总控分配的任务队列](docs/specification-baseline/management/FOUR-CODEX-QUEUE.json)找到自己的任务 ID、工作分支和可写路径。Codex 1、2、3 用 `python3 tools/codex_queue.py --owner codex-2` 查看个人任务，将编号换成自己的角色。Codex 4、5 用 `python3 tools/codex_queue.py` 看全量队列，并通过关联 PR 接续书面派工。

总控在队列所在分支统一派单。实施者在独立 worktree 上开发，通过 PR 返回提交与验证证据。任务分支可能早于本次协作配置，请从共享的协调分支或其已合并的 main 读取最新任务记录和工具，再按卡片固定的代码提交开展工作。

每次开工、恢复、准备提交或切换任务时查询对应 PR 的最新状态，并检查独立审计、阻断及依赖。仅当前提交的通过结论可以用于当前提交。产品和技术准入按正式合同执行，实施及交付权限以[最新授权台账](docs/specification-baseline/management/AUTHORIZATION-LEDGER.json)为准。

每次交付后继续推进下一项可执行任务。队列用尽时由总控对照完整的批准范围补卡；全局完成、暂时全阻断与等待复审分别记录。轮换及停用条件见[持续开发规则](docs/specification-baseline/management/FOUR-CODEX.md#持续开发与停止条件)。
