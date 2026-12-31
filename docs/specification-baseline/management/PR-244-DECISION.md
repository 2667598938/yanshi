# PR #244 只读评估与提取决策

**建议保持开放，禁止整包合入。** [原 PR](https://github.com/2667598938/yanshi/pull/244) 从旧 main 分叉，独有 **241 个提交、1,395 个变更文件**。与本次 main 做三方合并实测冲突 **264 个文件**。单独提取可验证的测试和业务差量，目录重排放到最后。本次未写入原 PR、原分支、评论、评审或状态。

## 复算依据

2026-12-31 使用 Git 2.56.1。GitHub [固定比较](https://github.com/2667598938/yanshi/compare/df91dd29a82f6e9a693cf354da4b42d29ebd9526...c4880a16d330eff3a030e39b9fb836cfffd25fec) 返回 ahead_by=241、behind_by=299。基线按远端 main 取值，不能沿用旧 PR 页面缓存的基线。已校验三个提交及其 Git 树。

| 对象 | 提交 | 树 |
| --- | --- | --- |
| 共同祖先 | `89aee4c75d0fcfc61aec987359e27d28b3112d67` | `63bd61d095d52b6d1600d664dfb7c7cb775ca408` |
| main | `df91dd29a82f6e9a693cf354da4b42d29ebd9526` | `599bdf909282845dc6e58ef7dc94b0ea07469b7a` |
| [原分支头](https://github.com/2667598938/yanshi/tree/c4880a16d330eff3a030e39b9fb836cfffd25fec) | `c4880a16d330eff3a030e39b9fb836cfffd25fec` | `d56fd1e5e44ee517d961e890b116d7562957ba66` |

以下命令只读取固定提交。merge-tree 计算临时合并树，不切换工作树、移动分支或产生合并提交。冲突时退出码应为 1，首行是临时树 ID，余下非空行是冲突路径。

```bash
base=89aee4c75d0fcfc61aec987359e27d28b3112d67
main=df91dd29a82f6e9a693cf354da4b42d29ebd9526
head=c4880a16d330eff3a030e39b9fb836cfffd25fec
git diff --shortstat "$base" "$head"
git diff --name-status "$base" "$head" | cut -c1 | sort | uniq -c
result=$(git -c core.quotePath=false merge-tree --write-tree --name-only --no-messages \
  --merge-base="$base" "$main" "$head") && rc=0 || rc=$?
test "$rc" = 1 || exit 2
printf '%s\n' "$result" | sed '1d;/^$/d' | sort -u | wc -l
```

- 默认重命名识别下新增 353、删除 430、修改 256、重命名 356，合计 1,395，增加 79,345 行、删除 43,475 行。GitHub PR 字段 changed_files 为 1,484，关闭重命名识别得到 1,751。两端树直接比较则有 1,848 项，包含主线独自演进，不能用于统计 PR 增量。
- 冲突分布为 web 138、server 117、docs 7、deploy 1、根 README 1。冲突清单以原输出顺序移除首行及空行后 SHA-256 为 `92337e4483ba1763a58a12750d38a5ce2f9a801086d780d5acea59263543d325`。授权、队列、交接和验收矩阵都冲突，保留当前治理记录。
- 分支新增 29 个 Alembic 版本文件，12 个同路径也见于 main。至少 `51db6b2c73a8`、`76d2a0e487ab`、`f7834a9c60bd` 有内容冲突。逐项比对实际 DDL、父链和数据迁移，不重放同 ID 历史版本。新路径也可能是搬迁或同等实现，文件数不折算为完成率。

## 建议提取顺序

下表路径均相对[固定候选](https://github.com/2667598938/yanshi/tree/c4880a16d330eff3a030e39b9fb836cfffd25fec)。每一项先在新 main 上用合成数据复现缺口。已有等效实现时只补缺失断言。涉及多个通道时按目录拆 PR，互链验收，禁止整批 cherry-pick。

| 顺序与主责 | 可保留的独有价值和证据 | 提取与停止条件 |
| --- | --- | --- |
| 1 · 平台、文档 | [发布快照校验](https://github.com/2667598938/yanshi/blob/c4880a16d330eff3a030e39b9fb836cfffd25fec/tools/check_release_snapshot.py)、JUnit 索引、证据映射、第三方许可核对 | 先对齐当前路径、报告格式和 SHA。单列 PyMuPDF、MiSans 与 LiveKit 声明依据。旧 CI 和旧签字不可沿用，排除旧单写治理。 |
| 2 · 后端、前端 | `test_identity_consent.py`、`test_owner_recovery.py`、`workspace-gate.test.js`、`recovery-binding.test.js` 涵盖授权、恢复、换号与本地工作区 | 用当前会话和同步实现核对 #354、#355、#430。先验证换号时旧请求、草稿和待同步附件均不能越界，再考虑移植逻辑。 |
| 3 · 后端、平台 | [退款冻结与商户账单](https://github.com/2667598938/yanshi/blob/c4880a16d330eff3a030e39b9fb836cfffd25fec/docs/development/integration-pr244-20261228.md)、`legacy_refund_holds.sql`、`test_integrated_entitlements.py`、`test_refund_recovery.py` | 优先提取只读对账和失败重放用例。核对原单、权益桶、分次冲正、到期与幂等。账单导入不触发交易。保留 #234 与迁移阻断，禁止真实扣款和真实订单。 |
| 4 · 后端、前端 | `test_ai_task_import_lifecycle.py`、`check_ai_branch.py`、房间授权与撤销、学习同步的交叉场景 | 对照现有 AI 钱包、历史分支、房主转让和备份。仅提取未覆盖的撤销回执、重试和权限断言。#426、#431 的 25 人容量仍单独验收。 |
| 5 · 后端、前端 | `test_strict_exam.py`、`check_exam_relaunch.py`、`mock-score-link.test.js`、`test_cloze_review.py`、`weekly-plan.test.js` | 分开验证模考草稿恢复、跨端交卷、成绩关联、完形复习与周计划。保留旧数据兼容、时区、离线和三小时真机长考待验项。 |
| 6 · 四通道分别实施 | [页面、接口与测试索引](https://github.com/2667598938/yanshi/blob/c4880a16d330eff3a030e39b9fb836cfffd25fec/docs/development/modules.md)、后端 modules、前端 features 与 platform、部署镜像共用目录 | 最后单域搬迁，保留公共导出、路由、存储键和回退路径。镜像路径同步核查两云构建和发布工作流，保留当前依赖审计、备份恢复及关闭配置。 |

每个小 PR 固定来源、主线父提交、行为差异、失败与修复证据。涉及持久化时在隔离副本验证升降级、恢复和并发。全部适用 CI 绿灯及独立审查仅覆盖对应候选。此次只做静态差量与冲突复算，未运行原分支业务代码，也未据其历史报告解除任何发布阻断。
