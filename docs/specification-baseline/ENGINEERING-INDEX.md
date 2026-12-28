# Yanshi 研时｜统一工程规范总索引

> 当前执行按[单执行者研发协议](COLLABORATION-PROTOCOL.md#当前协作模式)。下文保留历史分工、工程门禁及原始交接记录。

> **2026-12-06 四人开发入口。** 当前分工和派单见[协作手册](management/FOUR-CODEX.md)。下文记录原 C2 流程。实施与远端操作的权限按[C2.2 授权台账](management/AUTHORIZATION-LEDGER.json)执行，具体任务仍须核验正式合同、技术依赖和验收证据。

状态：2026-12-02，Owner 已授权文档入库；R1-01A/B 与最新 CI 原件 54/54 已完成固定远端 SHA-256 回读；历史归档待处置。B1/B2/R1-02 研究闸门按核验记录决定，实施授权不变。

## 权威阅读顺序
1. [产品与工程基线](README.md)，[正式决策](spec/16-decision-log.md)。154 产品决策与适用批准增量；旧版规则只作历史参考。
2. F0/F1 [认证证据](spec/62-f0-auth-evidence-contract.md)、[架构 ADR](spec/63-f1-architecture-adr.md)；F2 [数据模型](spec/69-f2-erd-overview.md)；F3 [API 合同](spec/79-f3-api-contract-overview.md) 及 [合同目录](contracts/)；候选不自动冻结。
3. F4 [联动原型](prototype/f4-04-linked-preview.html)、[交接](spec/186-f4-04-f5-handoff.md)、[历史映射](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/path-map-F4-04.json)。F5 [验收](spec/187-f5-unified-acceptance-matrix.md)、[不变量](spec/188-f5-engineering-invariant-specs.md)、[切片](spec/189-f5-slice-admission.md)、[发布闸门](spec/192-f5-release-gates-and-review.md)、[原始映射](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F5/path-map.json)。
4. R1-00 [隔离审计](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/rebuild/r1-00-foundation/evidence/closeout-review/final-bounded-admission.md)。A00-05 partial、A00-08 blocked、F0-A01–09 blocked；A1–A5 仅既有本地隔离例外，不扩权。
5. [豆包唯一开发入口](DOUBAO-START-HERE.md)。[原始指令](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R1-01A-handoff/DOUBAO-%E5%BC%80%E5%8F%91%E6%80%BB%E6%8C%87%E4%BB%A4.md)、[B 研究准备](review-archives/R1-01A-handoff/contracts/R1-01B-research.candidate.json)、[R1-02 准备](review-archives/R1-01A-handoff/contracts/R1-02-preparation.json)、[R1-02 深化准备](review-archives/R1-01B/contracts/R1-02-preparation.refined.json) 为原件。完整归档见 [A 准入](review-archives/R1-01A-admission/)、[A 交接](review-archives/R1-01A-handoff/)、[B 研究](review-archives/R1-01B/)；每包均保存 original.zip 及原始成员。

## 资产与交付状态
- R1-00 原始 CI ZIP 及 7 个成员在 [隔离分支归档](https://github.com/2667598938/yanshi/tree/deb4f444126905b90fef07dca35081ee347dc661/rebuild/r1-00-foundation/evidence/ci-archive/46814131987)，不得合并进 main。
- [49 ZIP 与96独立文件的历史清点原件](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/unified-inventory-20261202/inventory.json)，[原索引](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/unified-inventory-20261202/ENGINEERING-INDEX.review.md)，[原开发入口](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/unified-inventory-20261202/DOUBAO-START-HERE.review.md)。历史原件保留其当时状态，不代表最新状态。
- [本次入库状态与摘要](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/unified-inventory-20261202/import-status.json)。公开仓库；含 .env、数据库或其他可能敏感内容的旧包隔离，禁止无审查原样公开。
- 固定父基线 main 6bcca995ad06fbd6ce70957b9f18da62e758d63f；本轮实际提交以 Git 历史与远端验证为准，不改旧业务代码。

## 每轮强制交付纪律（Owner 已批准）
[三方协作协议 C2](COLLABORATION-PROTOCOL.md) 为研究、实施、审计、授权与交接的共同流程入口；不改变业务及实施权限。
专题研究 → 用户产品/工程决策 → 原件和 ZIP 冻结及 SHA-256 → 安全与差异审计 → 用户对本轮推送范围明确授权 → GitHub 实际提交 → 固定 SHA 远端逐路径/逐摘要核验 → 同步更新本索引、开发入口和交接 → 下一轮研究。
每轮必须报告真实提交、失败/缺失、版本和准入范围；未推送不得称入库，未核验不得开启依赖阶段。未来每轮单独授权推送，不得重复征求已明确批准的同一范围；不得以历史/候选替代已批准规范。禁止生产数据、部署或未授权业务实施。

## C2 研发管理
[总路线图及四个任务池](management/MASTER-ROADMAP.md) · [项目状态](management/PROJECT-STATUS.md) · [Issues 对照](management/ISSUE-REGISTER.json)。研究与实施并行；历史归档闸门、A 本地例外、B/R1-02 实施禁令不变。

[下一任务领取合同](management/NEXT-TASK.md) 是 C2 任务交接入口；不改变现有授权。历史原件继续补齐，未完成完整核验前保留研究闸门。

## R-HIST 第二轮 Owner 已批准（部分原件归档）
R-HIST 第二轮：历史49 ZIP中45条已有固定远端SHA-256回读记录（38此前、7本轮）；F4-04原ZIP待远端归档、3条隔离待处置。96独立文件：77同摘要父ZIP成员、2固定远端Git blob匹配、17待处置；并非96条独立远端SHA-256验证。HIST仍open，R-B1/B2/R-02研究阻断。
[原始报告](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/README.md) · [独立工程审计](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/INDEPENDENT-AUDIT.md) · [7条原始回读证据](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/remote-readback-delta.json) · [豆包交接](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/DOUBAO-CONTINUE.md) · [原候选索引](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/INDEX-UPDATE-CANDIDATE.md) · [原清单摘要](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/SHA256SUMS.txt)。上述6文件原字节Git blob回读一致；disposition.json与原始研究ZIP尚未传输，清单不是完整入库凭证。已批准不等于已完整归档。保留旧报告原文及所有授权闸门。
