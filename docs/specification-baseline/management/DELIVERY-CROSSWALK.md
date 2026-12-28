# 全项目需求及验收对账

## 2026-12-28 单写集成的变更

按唯一编号重算，定向实测从 152 增至 158／1773，其中 F5 从 80 增至 86／555。新增 6 项均为部分断言，未新增正式验收。缺少逐项分值和独审依据，保留负责人折算 748／1411（53.0%），剩余 663 点。测试数、PR 数和已建表数不参与折算。

新增定向记录为 COM-D03-R01、R03、R04，COM-D04-R02，AI-D03-R02、R03。AI-D10-R04 补跨日、迟到账单、重复提交和混合分配证据，不重复计数。COM-D04-R03 与 R04 保留待核。[移植、回归和待办](../../development/integration-pr244-20261228.md)

## 47171e0 与前次交接的差额

交付矩阵按编号去重，定向实测 129 → 152，其中 F5 为 57 → 80。23 条新增定位来自既有能力的部分验证，另 23 条已有定位补证。正式验收新增 0，沿用 748/1411（53.0%），剩余 663 点。

| 核对口径 | 计分基线 6ab181b6 | 上轮 5e30cdb | 本轮 47171e0 及补证 |
| --- | ---: | ---: | ---: |
| 唯一交付编号 | 1773 | 1773 | 1773 |
| 有定向运行记录 | 70 | 129 | 152 |
| 其中 F5 原子编号 | 25 | 57 | 80 |
| 历史验收测试引用 | 662 | 706 | 717 |
| 不同测试定位原文 | 424 | 467 | 478 |

[逐组断言、用例和未覆盖范围](../../development/verification-47171e0.md)涵盖 L1 至 L8 和身份、退款、赠额、资料恢复。555 个 F5 中另有 4 条前端局部核对、1 条本地及 CI 局部核对，470 条仍未对账。各记录以各自候选为准。缺原始逐项分值，任何一列均不可直接折分。

### 动手前先定位

470 条待对账项中，有 432 条的父决策原列路径全部失效，另 35 条部分失效，3 条原路径仍全可用。按[50 组重构路径](../../development/handoff-paths.tsv)校验文件，保留矩阵历史字段。运行 `python3 tools/handoff.py --out <新目录>`，先在 F5.tsv 核对本项当前入口，再从父决策当前入口追到现有实现和测试。缺本项定位不能判为缺功能，父级文件存在也不能证明断言成立。

其中 277 条的原分类是 direct-partial-candidate，先查现有实现和用例才可判缺口。其余按原分类为 F5 101 条、domain-gap 63 条、F4 29 条。这里的原分类来自原子表，不能替代负责人的分值汇总。矩阵中本次更新行的代码基线取 47171e0 的第一父提交 af51d18，跨 7 笔的整体差异从 5e30cdb 起看。

## 此前记录

本轮 55d1c22 更新 12 个决策候选的定位及待验范围。[专项与限制](../../development/backend-readiness.md) 仅记录定向证据，独审、验收、发布及折算点数均不变。

[交付矩阵 TSV](DELIVERY-CROSSWALK.tsv) 的初始主线快照为 `591ad256a69d0e30e276ba58f1b125934fd6bc49`。按 `requirement_id` 查询；`spec_ref` 中的 # 后为源文件中的记录 ID，固定源码引用用 `SHA:路径#ID`。每个切片核对具体行为后补充精确代码位置、完整候选 SHA、验证、审计、发布及阻断证据。

已登记 `candidate_sha` 的行以该提交的第一父提交作为 `code_base_ref`，可直接核对单次提交范围。跨多提交的交付差异从关联 PR 读取。历史身份 #32 的行保留固定历史候选及其集成父提交；当前 #145 用该历史候选和主线构建替代候选。尚未登记候选的行沿用初始主线取样。

追加 [#244 集成及验证记录](../../development/backend-readiness.md) 至 `b1a4e6ea152c6a6fb8ae4a058d446578c6b7e9d1`。身份投递、备份残留、退款、原桶核账、卡片调度、模板采纳、自评回查与 PDF 定位按实际行为登记。正式独审和发布仍待办。

追加 [恢复回归](../../development/backend-readiness.md) 至 `1f9cd7c381e3401af9d2cd4d0d0299b41ea55c5b`。原令牌、旧共享、续期回执和按人删除的 PDF 参照恢复已核。无参照不能推断后续删除，独审及发布待办。

追加 [身份与 PDF 验证](../../development/backend-readiness.md) 至 `4728a8a5ff3bd03d5f401062a1bedaf32ce6e18a`。覆盖原确认与私人 PDF 文字层的物理页码。独立审查和放行待办。

本轮 [#244 验证记录](../../development/backend-readiness.md) 覆盖后台撤权、恢复隔离、赠额、模板排期、卡片策略与严格场次。最新业务实施 `bb26618db35e197a4ca82c9b569b2b6d86402a45`，含重启与截止回归的候选 `1d1d1d11203cb0e8919848b5563f0b0f8825b2c6`。矩阵只登记实际覆盖的行为，未签独立审查，未合并或部署。

| 来源 | 已登记 | 用法 |
|---|---:|---|
| [产品决策](../spec/16-decision-log.md) | 154 | 逐条核对 Approved，按父 ID 关联 F5 原子测试。 |
| [工程方向](../spec/16-decision-log.md#f1工程方向批准记录2026-12-01) | 12 | 按对应 ADR、工程合同及迁移闭环填证据。 |
| [F5 原子验收](../contracts/f5-atomic-acceptance-matrix.candidate.json) | 555 | 当前为候选规格；每片核定合同、代码、场景和证据。 |
| [工程不变量](../contracts/f5-invariant-test-specs.candidate.json) | 114 | 同一 F5 原子测试 ID 下补充第二个源引用。 |
| [身份专项](../review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json) | 48 | 历史状态来自固定 #32，当前 SHA 各项独立核对。 |
| [AI 专项](../spec/42-r0-10-ai-governance.md) | 64 | ID 来自原测试表，实际场景与当前回归逐项对应。 |
| [Owner 新增首期政策](AUTHORIZATION-LEDGER.json) | 第 16、18 节 | 免费额度、限额、平台预算和熔断独立核验。 |
| [领域、工程专题和历史回归](../spec/59-r0-15-traceability.md) · [QA](../spec/12-acceptance.md) | 949 个编号，含已列 AI 专项 64 项 | 以专题表首列的单项编号为索引。范围式引用在原表查询。按切片锁定场景，核对语义重叠。 |
| [一致性问题](../spec/58-r0-15-consistency-audit.md) · [F0 认证门禁](../spec/145-f0-auth-evidence-and-threat-gates.md) · [F5 发布阻断](../contracts/f5-blocker-release-gates.candidate.json) · [项目阻断](BLOCKER-REGISTER.json) | 28、9、11、6 | 保留原编号和状态来源，开卡时引用确实影响该切片的条目。 |

`domain_sources_to_review` 表示基线存在相关领域入口，逐原子路径仍须确认。`unmapped` 表示尚未定位对应实现。`unreconciled` 表示历史材料尚未与当前要求逐行对账。`historical_covered`、`historical_partial` 继承旧候选映射的证据范围。规范来源、用例定义和原实现记录不能替代当前候选的运行证据。

`source_issue_tracked` 和 `source_gate_tracked` 表示已经登记原问题或门禁。历史处置以及候选验收依赖保留在 `blockers` 和 `next_action`。同一个行为可能出现在专题、QA、F5 等清单，只有场景与预期结果核对后才共用运行证据。

当前身份复验跟踪 [#145](https://github.com/2667598938/yanshi/pull/145)。中央任务状态及阻断以[现有队列](FOUR-CODEX-QUEUE.json)、[交接](HANDOFF-REGISTER.json)和[发布门禁](../spec/192-f5-release-gates-and-review.md)为准。

## 换工作区后重建

在当前 PR 分支根目录运行 `python3 tools/handoff.py` 校验来源，或加 `--out ../handoff-新目录名` 输出接续摘要及十张 UTF-8 TSV。用 `python3 -m unittest discover -s tools -p test_handoff.py` 复验。仅用 Python 标准库，已有目录拒绝覆盖。工作簿、原始日志、制品和导出结果留在仓库外。

- [估算输入](../../development/progress.json)沿用负责人汇总。折算点数除以总点数，百分比保留一位，剩余点数用总点数减折算点数，与模块剩余合计互校。模块百分比已舍入，不反算点数。原始逐项评分缺失，不按候选状态分配四档编号。
- 交付矩阵按唯一编号连接决策、F5 原子 TSV 和专题原表。历史验收由 [原操作](../../qa/acceptance-checklist.md)、[分组结论](../../development/backend-readiness.md)和[测试定位](../../development/release-evidence.tsv)连接，按竖线拆分，重复引用保留。历史状态与本轮自测、独审分开。
- [作业索引](../../development/ci-evidence.tsv)按作业 ID 登记已回读候选、实际检出、结果及可用的制品编号和摘要。每次接任先从 PR 头按完整 SHA 查工作流和作业，核对检出日志，补录上次终态。最新提交自身的 CI 在 PR 正文回读，不能由父提交推定。摘要不保证 GitHub 过期后仍可下载制品。

- [专项用例](../../development/junit-index.tsv)按 JUnit 模块及测试名去重，保留实际通过的制品编号。对照作业索引中的 SHA256，检查归档、错误、失败与跳过后再追加通过记录。仅记录合成用例标识，不收集日志、请求参数和主机名。
