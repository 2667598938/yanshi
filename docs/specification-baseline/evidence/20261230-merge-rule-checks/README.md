# #343 目标分支的必需检查与审批条件

规范取自 [main](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)，代码父版本为 [#394](https://github.com/2667598938/yanshi/commit/56e9aa78f464308858278d851409d3fbe012ee75)。本次仅验证只读检查工具，不修改工作流、保护设置或合并状态。

## 修复与验收范围

- 对目标分支汇总传统保护和所有生效规则集的条件。默认分支另行展示，其条件不会误加到另一个目标分支。
- 保留必需检查的名称和来源。若指定 GitHub App，同名的其他应用、没有应用标识的状态或可选检查都无法满足要求。缺项列入 `missing_checks`，已出现但未成功的必需检查另行阻断。
- 审批人数、代码所有者审批或最后一次推送的审批要求生效时，同时检查 GitHub 的审核结论及当前提交的有效审查。缺少必要规则参数时报告 `unknown_target_rules`。
- 读取前后比对 PR、检查与分支规则。规则在读取期间变化时，放弃该次结果。保护详情被拒绝访问时保留 HTTP 状态，不将拒绝访问解释为关闭保护。

## 本地证据

使用 Python 3.12.14 和 Ruff 0.17.8。在仓库外用 `@octokit/openapi-types@30.0.0` 核对 REST 字段，用 `graphql@16.16.0` 对 `@octokit/graphql-schema@16.0.0` 的定义执行 `validate`。未变更项目依赖。两轮失败来自不同的新增用例，表内次数不累加。

| 验证 | 结果 | 日志 SHA-256 |
| --- | --- | --- |
| 父版本加首轮用例 | 53 项，14 个断言失败，2 个错误，退出 1 | `71acc14ef82b3f88060d5c60edcbdded7b2affc2b4c2f3018c758772d8e74de1` |
| 补充重复声明、来源参数等边界 | 58 项，3 个断言失败，2 个错误，退出 1 | `df1b4cf6b9bf9a97014c5ea01822e47e9dc93b2deec9a712476b265b438451d2` |
| 修复后工具测试 | 58 项全部通过，退出 0 | `0406be409ae9ad06911a21be70d44861dc670c33cc9b07df8cbf18f0a98b4318` |
| GraphQL 查询静态校验 | 无错误，退出 0 | `37517e5f3dc66819f61f5a7bb8ace1921282415f10551d2defa5c3eb0985b570` |
| #352 历史回放 | 原有字段全部一致，新增缺项列表为空，退出 0 | `d49637a3a45ade693460e7db11edc9bf4d9e898b9b9eb9dd2408980ca4c355f8` |

从 [#352 历史快照](../20261229-review-352/github.json) 还原 `assess` 的输入，使用当时的目标 dev、合并父提交、11 条检查、审查及分支信息。对比全部已存字段，CI 仍为成功，审查仍在等待，草稿仍阻断。输入 SHA-256 为 `d9405938699f3a634fcf49747263130bf89d8ca6660387cb5155864685aff4de`。

在仓库根目录执行下列本地检查，均退出 0。

```bash
python -m unittest discover tools
ruff check tools/codex_merge_gate.py tools/test_codex_merge_gate.py
ruff format --check tools/codex_merge_gate.py tools/test_codex_merge_gate.py
python tools/codex_queue.py
git diff --check
```

## 实时复验待办

本地直连 GitHub 的 main 和 dev 分支详情、规则及保护接口均返回 HTTP 403。工具的在线验收仍待可读的 GitHub 会话，历史快照和查询静态校验不能证明当前设置。取得实时读权限后，按候选 PR 和目标分支的完整 SHA 重新执行。

```bash
python tools/codex_merge_gate.py "$PR" --expect-head "$HEAD_SHA" --expect-base "$BASE_SHA"
```

成功读取且有阻断时退出 2，读取失败或版本漂移时退出 1。退出 0 仅代表未发现可观察的阻断。仍需核实独立审计、依赖、同版 CI 与合并授权。更新候选或目标后重新取证。
