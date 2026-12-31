# 并行任务流程

1. 确定[所属通道与可写路径](../COLLABORATION-PROTOCOL.md)，检查实际授权、合同、硬依赖与阻断。运行 `git fetch origin`、`git status --short --branch`、`git worktree list`，核对远端已有分支与 PR。
2. 在独立 clone 或工作树从最新 `origin/main` 建 `<通道>/<任务>` 分支。恢复时核对已有 HEAD 和未提交修改。分别记录规范、代码基线的完整 SHA。无须编辑共享队列、领取锁或等待交接。
3. 只改本通道，先做针对性验证，再核对 `git diff --name-status origin/main...HEAD`。一任务一 PR。按[队列说明](FOUR-CODEX.md)复查静态数据，按实际 PR 检查 CI 和评审。
4. 在 PR 更新任务 ID、分支、候选与基线、验收结果、失败和下一步。跨通道只读核对、说明所需改动并互链。审查绑定候选，未完成项保持待审或阻断。保留 [依赖](DEPENDENCY-GRAPH.json)、[授权](AUTHORIZATION-LEDGER.json)和[历史阻断](BLOCKER-REGISTER.json)。
