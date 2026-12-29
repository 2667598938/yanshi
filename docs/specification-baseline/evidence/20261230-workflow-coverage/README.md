# #343 专项工作流缺项检查

规范使用 [main](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)，代码父版本为 [#395](https://github.com/2667598938/yanshi/commit/e403f6a2ba79b7ab89065f6c44cb747928424b78)。本次只修改状态读取工具、回归用例及交接材料。

## 检查依据

#395 的中央队列在 `required_workflows_by_pr` 中登记了 #376 及部分较早候选。后续 PR 若没有显式登记专项要求，旧工具会检查已出现的专项运行，但无法识别本应出现却完全缺席的运行。#395 实际有 CI、身份及迁移运行。本次使用合成缺项复现风险。

根据仓库现有的 `pull_request` 条件判断范围，保留队列及命令行显式要求。测试核对两个工作流的 8 条路径和分支条件。

| 专项 | 适用范围 |
| --- | --- |
| [身份验收](../../../../.github/workflows/r1-identity.yml) | 任意目标分支，修改 R1-01A 实现、准入合同或对应工作流 |
| [PostgreSQL 迁移](../../../../.github/workflows/postgres-migrations.yml) | 目标 main 或 dev，修改 Alembic、指定迁移回归、脚本、服务端依赖锁或对应工作流 |

只有在本仓库中存在尚未覆盖的专项时，才分页读取改动文件。改名时同时检查新旧路径。若已确定全部缺项，可提前结束文件扫描。若仍需排除其他路径，文件列表不全、重复或无效时停止判断。运行必须对应同一 PR、提交、目标 SHA 和目标分支名。检查期间改换目标或文件数变化时重读。已有失败维持失败，草稿及独立审查要求不变。

## 本地回归

```bash
python -m unittest discover tools
ruff check tools/codex_pr_status.py tools/test_codex_pr_status.py
python tools/codex_queue.py
git diff --check
```

Python 3.12.14、Ruff 0.17.8。最终四项命令均退出 0。下表为各轮新增回归的独立观察，数量不累加。

| 观察 | 结果 | 输出 SHA-256 |
| --- | --- | --- |
| 父版本与新增专项回归 | 68 项，16 个断言失败，1 个错误，退出 1 | `045d9ccc9694511f583c6594204fc47e0ecf3c6c02a8c6cf36b44188db8f61d2` |
| 同一目标 SHA 上切换分支 | 72 项，2 个断言失败，退出 1 | `e887ea2db14e2725de6654582fe4864735fb0767e389fb576029ff6af5a5da49` |
| 缺失文件名与目标分支名 | 73 项，3 个断言失败，退出 1 | `d52e59d94d8d773cb1aa90c4dc0eee049927472fd4db1a3a2118b7bb27ff29a5` |
| 工具全量 | 73 项通过，退出 0 | `e0bfbf5e866da4e61872dda758a0c8f4f53a648cd4646bf3c325e577d908eb01` |
| 离线对照回放 | 16 份保留原判，48 份缺项准确识别，退出 0 | `62d06db1d35c7c88ec6c00e967110d7576aa31ba60baf8cba8061ec136c6d5ee` |

## 回放方法与限制

取 [#395 的交接台账](https://github.com/2667598938/yanshi/blob/e403f6a2ba79b7ab89065f6c44cb747928424b78/docs/specification-baseline/management/HANDOFF-REGISTER.json) 中 `current_checkpoint.integration_checks` 在 #376 至 #394 范围内的 16 份记录，输入 SHA-256 为 `b63bdd718427049319c86e77a2399f6a06b4cfb9d9ca5cd7413ae303d7c9b1ca`。保留各自的 PR 编号、提交、目标 SHA、草稿、审查及运行结果。为状态工具合成 dev 的 PR 关联和两个工作流文件路径。先用完整记录对照父版本，再分别去掉身份、迁移、两项同时去掉。

- 完整对照中 14 份 CI 成功、2 份进行中。新旧结果逐字段一致，均维持草稿并等待审查。
- 48 份合成缺项中，旧工具返回 39 次成功、6 次等待、3 次缺项。新工具全部返回 `missing`，缺少的路径逐项一致。
- 该实验未改动任何 GitHub 运行。在线任务状态工作流读取默认分支的工具。候选尚未合入，当前线上读数不能用于证明本次改动已生效。仍需同版 CI、独立审查及实时规则核对。
