# #343 部分可见的分支保护规则

跟进 [03:50 的复核意见](https://github.com/2667598938/yanshi/issues/343#issuecomment-8197888060)。代码父版本为 [#396](https://github.com/2667598938/yanshi/commit/e0ced775f03b894a8773ad2bba3907ac019af06c)，规范基线为 [main](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)。只改本地检查工具、回归和记录。

## 读取结果

工具按分支列出 `unverified_requirements`。受保护分支缺少传统保护详情时，仍保留已知的生效规则、检查缺项、审批要求和 HTTP 状态。目标分支存在未核实条件时，以 `unknown_target_rules` 阻断，命令退出 2。默认分支的未核实条件单独展示。只有默认分支本身是本次目标时，其条件才计入阻断。

| 情况 | 观察 |
| --- | --- |
| 名称匹配，传统保护详情为 403 或 404 | `check_sources` 和 `approval_conditions` 均未核实。即使名称匹配并成功，结果仍为阻断。 |
| 传统保护只列出名称，另一规则集列出了相同名称和应用 | 传统来源仍待核实。明确返回应用编号或明确不限定来源时，该项才可核对。 |
| 审批人数、代码所有者要求、末次推送审批字段缺失或类型错误 | 报告 `approval_conditions` 未核实。只对读到的有效要求判断是否缺少审批。 |
| 部分规则可见，必需检查的实际应用不符 | 同时保留 `unknown_target_rules` 和 `required_check_missing`。 |
| 历史 #352 目标 dev，默认 main 保护详情不可见 | main 两项待核实。dev 当时显示未受保护，仍以草稿阻断。原有字段与历史快照逐项一致。 |

## 复验

```bash
python -m unittest discover tools
ruff check tools/codex_merge_gate.py tools/test_codex_merge_gate.py
ruff format --check tools/codex_merge_gate.py tools/test_codex_merge_gate.py
python tools/codex_queue.py
git diff --check
```

Python 3.12.14、Ruff 0.17.8，以上检查全部退出 0。历史回放使用 [#352 留存快照](../20261229-review-352/github.json) 还原 PR 与分支状态，检查原有字段及新增的分支未核实项。

| 检查 | 结果 | 输出 SHA-256 |
| --- | --- | --- |
| 父版本加回归 | 78 项，13 个断言失败、3 个错误，退出 1 | `8e4c2c59fdaca9cbdb2a2a2a1574f3d34aa6744a00a51430b661b88bcc0ac0b4` |
| 补充错误类型和跨应用缺项 | 80 项，1 个断言失败，退出 1 | `c6ff93acc7661b99cdfd5e1e5257c3e10ef972d77bc50b477b06e1605a505fea` |
| 工具回归 | 80 项通过，退出 0 | `dd7911e531ee0d3063642791302c3e8ee71d03d34db6b2659b565b34021a21b8` |
| 历史回放 | 通过，退出 0 | `0e50b72d63f40a36da3605b463c262428c0a56e20d8201cb0c7915f6b96d0028` |

本轮再次直连 main 和 dev 的分支详情、生效规则和传统保护接口，6 次均为 HTTP 403。缺少实时配置对照，不能断言当前分支是否受保护或满足合并条件。需在可读会话使用 `python tools/codex_merge_gate.py "$PR" --expect-head "$HEAD_SHA" --expect-base "$BASE_SHA"` 复查。未改保护、工作流或合并策略。独立审查和同版 CI 另验。
