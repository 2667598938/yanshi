# 全项目需求及验收对账

[交付矩阵 TSV](DELIVERY-CROSSWALK.tsv) 的初始主线快照为 `591ad256a69d0e30e276ba58f1b125934fd6bc49`。按 `requirement_id` 查询；`spec_ref` 中的 # 后为源文件中的记录 ID，固定源码引用用 `SHA:路径#ID`。每个切片核对具体行为后补充精确代码位置、完整候选 SHA、验证、审计、发布及阻断证据。

| 来源 | 已登记 | 用法 |
|---|---:|---|
| [产品决策](../spec/16-decision-log.md) | 154 | 逐条核对 Approved，按父 ID 关联 F5 原子测试。 |
| [工程方向](../spec/16-decision-log.md#f1工程方向批准记录2026-12-01) | 12 | 按对应 ADR、工程合同及迁移闭环填证据。 |
| [F5 原子验收](../contracts/f5-atomic-acceptance-matrix.candidate.json) | 555 | 当前为候选规格；每片核定合同、代码、场景和证据。 |
| [工程不变量](../contracts/f5-invariant-test-specs.candidate.json) | 114 | 同一 F5 原子测试 ID 下补充第二个源引用。 |
| [身份专项](../review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json) | 48 | 历史状态来自固定 #32，当前 SHA 各项独立核对。 |
| [AI 专项](../spec/42-r0-10-ai-governance.md) | 64 | ID 来自原测试表，实际场景与当前回归逐项对应。 |
| [Owner 新增首期政策](AUTHORIZATION-LEDGER.json) | 第 16、18 节 | 免费额度、限额、平台预算和熔断独立核验。 |
| [领域和历史测试目录](../spec/59-r0-15-traceability.md) | 以原表为准 | 各专题 ID、简述及历史回归按切片锁定，核对语义重叠。 |
| [一致性问题](../spec/58-r0-15-consistency-audit.md) · [F5 发布阻断](../contracts/f5-blocker-release-gates.candidate.json) · [项目阻断](BLOCKER-REGISTER.json) | 以各原登记为准 | 保留原编号，开卡时引用确实影响该切片的条目。 |

`domain_sources_to_review` 表示基线存在相关领域入口，逐原子路径仍须确认。`unmapped` 表示尚未定位对应实现。`unreconciled` 表示历史材料尚未与当前要求逐行对账。`historical_covered`、`historical_partial` 继承旧候选映射的证据范围。规范来源、用例定义和原实现记录不能替代当前候选的运行证据。

当前身份复验跟踪 [#145](https://github.com/2667598938/yanshi/pull/145)。中央任务状态及阻断以[现有队列](FOUR-CODEX-QUEUE.json)、[交接](HANDOFF-REGISTER.json)和[发布门禁](../spec/192-f5-release-gates-and-review.md)为准。
