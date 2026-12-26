# 研时 Yanshi — Specification Baseline v2.7

状态：部分批准（R0-01 八项、R0-02 七项及新增 OWN-D01、AUTH-D09 Approved；HOME-D01–08 Approved（累计25项）；CAT-D01–10 Approved（累计35项，09–10按补充修订）；R0-05 PLAN-D01–09 Approved（累计44项）；R0-06 FOCUS-D01–10 Approved（累计54项）；R0-07 Approved（累计64项）；R0-08及BILL-D01 Approved（累计75项）；R0-09 Approved（累计85项）；R0-10 Approved（累计97项）；R0-11及SOC-D13/MEM-D01 Approved（累计111项）；R0-12及MEM-D02/03 Approved（累计127项）；R0-13及HOME-D09 Approved（累计140项）；R0-14 OWN-D02–15 Approved（累计154项）；R0-15审计完成首轮、工程合同未冻结；其余未批准条款仍为 Proposed）；2026-12-01。旧代码快照：yanshi-main-4aaa00e(1).zip / yanshi-4aaa00e。本文档仓库不是产品代码，不修改旧业务代码；本目录为规范快照。除明确标注的旧项目证据外，全部 SHALL/MUST 表述都是新项目目标规范，不代表现状已实现或已验收。

## 产品宪章
研时是 AI 原生的考研备考操作系统：学习者通过目标—计划—执行—记录—评估—调整闭环管理备考；AI 是可独立调用又嵌入每个领域的受控能力；Owner 是运营、商业、AI、内容、体验和运行治理的控制中心。不得把产品做成番茄钟+聊天页面+CRUD 后台的拼盘。默认考研优先，复试调剂延伸，不替用户做录取承诺。

## 阅读顺序及规范优先级
1. [00 旧项目静态审计](spec/00-audit.md)：旧快照证据、冲突和处置。
2. [01 产品宪章与决策登记](spec/01-product.md)：唯一业务原则、范围、决策待确认。
3. [02 功能与业务流程](spec/02-learning.md)：学习核心、功能保留/替换/延期。
4. [03 身份、权限与共学](spec/03-identity-social.md)：账号、隔离、房间、内容。
5. [04 AI 原生系统](spec/04-ai.md)：运行时、路由、工具、确认、流式、质量。
6. [05 商业与 Token 账本](spec/05-billing.md)：会员、订单、购买、计量、结算、退款。
7. [06 Owner 控制中心](spec/06-owner.md)：配置发布、营销、AI、用户体验、运营工作流。
8. [07 用户与 Owner 界面规格](spec/07-ux.md)：导航、页面、设计系统和状态。
9. [08 架构与数据契约](spec/08-architecture.md)：应用边界、数据库、状态机、事件。
10. [09 API、同步及事件协议](spec/09-api-sync.md)：接口族、命令、离线与幂等。
11. [10 安全、可靠性与运营](spec/10-security-ops.md)：安全、SLO、部署及数据权利。
12. [11 迁移与开发路线](spec/11-delivery.md)：阶段闸门、旧数据迁移、AI 开发纪律。
13. [12 验收与追踪矩阵](spec/12-acceptance.md)：需求 ID 到验收，禁止假完成。
14. [13 开发 AI 总指令](spec/13-handoff.md)：可直接交给编码代理。

优先级：Owner 批准的 ADR > 本仓库产品与领域规范 > 接口与设计派生文档 > 实现。后续如有冲突，禁止自行选择有利于快速实现的条款；登记冲突，给出影响面与决策提案，批准后更新所有引用。README 不覆盖领域规则。旧仓库文档仅为考古资料，不得自动继承。需求 ID 是跨 PRD/API/DB/UI/测试的稳定键；技术参数为候选默认值，未经实测不得宣传为能力。

## 当前需要 Owner 核定的事项
默认采用平台 AI 额度为主、不保留 BYOK 作为首发主链路；购买额度不随会员到期失效（退款/关闭账户除外），订阅赠额按周期到期；会员额度调整默认下周期，允许明确的即时增量活动发放，禁止无声减少已发额度；隐私默认不共享学习明细；音视频、积分商城、复试调剂高级工具作为后续独立发布门。具体金额、额度、比率、容量、供应商、服务级别均未由 Owner 最终确认。定价、法规、支付合同、模型质量与实际部署需要实测/核定。本基线不声称已完成这些工作。

## R0 研究增量（2026-12-01）
- [14 认证与准入专题](spec/14-r0-01-auth.md)：AUTH-D01–08 已批准；其余安全、接口、实现方案为候选派生规范。
- [15 新用户引导与备考初始化](spec/15-r0-02-onboarding.md)：ONB-D01–07 已批准；派生实现细则仍待核定。
- [16 决策与冲突登记](spec/16-decision-log.md)：逐项记录批准范围及尚待决策的问题。
- 历史版本曾取代 v1.5，当前以v2.0为准；旧版本留档。R0-02 不覆盖已经批准的身份规则。全文禁止把候选设计标为已确认。

- [17 R0-03 工作台与 Product Studio](spec/17-r0-03-workspace-studio.md)：HOME-D01–08 已批准；派生实现和验收仍待审。
- [18 Owner 账号恢复补充规范](spec/18-owner-account-recovery.md)：AUTH-D09/HOME-D08 已批准，恢复凭证与安全流程细节仍为候选。
- [19 跨域一致性与需求追踪](spec/19-r0-03-consistency.md)：本轮冲突处置、尚未冻结事项与测试映射。


- [20 R0-04 招生目录与考试方案](spec/20-r0-04-academic-catalog.md)：全国范围、字段级证据、版本、目录运营及用户择校，CAT-D01–08 Approved。
- [21 R0-04 知识体系与科目映射](spec/21-r0-04-knowledge.md)：科目、大纲索引、学习标签及按需AI讲解，CAT-D09–10 Approved（修订）。
- [22 R0-04 数据治理、验收与决策](spec/22-r0-04-governance.md)：Owner 工作区、接口/数据合同、冲突与测试。所有测试 not_run。

## v1.4 范围纠正（Owner批准）
本仓库为 Yanshi（研时），不是独立项目 Yanxu（研序）。旧版名称误用已纠正。不建设系统性知识点讲解库、教材课程、教学图谱或教学内容审核流水线；保留官方大纲索引、学习分类标签、私人笔记、按需AI讲解与解题。不得把另一项目的工作引入本项目。旧版本仅存档。
- [23 R0-05 计划与任务领域](spec/23-r0-05-planning.md)
- [24 R0-05 调度、重复任务及AI](spec/24-r0-05-scheduling.md)
- [25 R0-05 交互、Owner及验收](spec/25-r0-05-governance.md)
R0-05 九项产品决策已批准，技术细则仍候选；不写业务代码；所有测试 not_run。

## v1.5 R0-06 专注专题
- [26 专注领域与学习事实](spec/26-r0-06-focus-domain.md)
- [27 计时协议与离线同步](spec/27-r0-06-timer-protocol.md)
- [28 用户端、Owner、决策与验收](spec/28-r0-06-focus-ux-governance.md)
R0-06 FOCUS-D01–10 Approved，50项既有测试均未运行。跨日按有效区间及档案时区切分已批准，不得静默替换历史口径。

## v1.6 R0-07 复习专题
- [29 专注环境补充](spec/29-r0-06-focus-environment.md)：FOCUS-D10 Approved，14项候选验收。
- [30 错题领域](spec/30-r0-07-mistake-domain.md)：静态证据、个人题目、附件、AI讲解。
- [31 复习调度与接口](spec/31-r0-07-review-scheduling.md)：事件、并发、重做、队列及迁移。
- [32 用户端、Owner及验收](spec/32-r0-07-review-ux-governance.md)：REV-D01–10 Approved，50项候选验收。
总批准64项，新增64项测试均 not_run。


---

## v1.6.1 决策确认
R0-07十项全部获Owner批准；共64项。技术细则仍候选，所有测试not_run。

## v1.7 R0-08 研究增量
R0-07 REV-D01–10 Approved，累计64项；R0-08十项决策 Approved，所有50项新增验收 not_run。历史工作基线v1.7，现由v1.8取代；不改变既有代码。
- [33 真题与模考](spec/33-r0-08-paper-exam.md)
- [34 个人资料与挖空背诵](spec/34-r0-08-material-cloze.md)
- [35 Owner、交互、决策与验收](spec/35-r0-08-ux-governance.md)

## v1.8 R0-09 研究增量
R0-08十项与BILL-D01已批准，累计75项；R0-09十项现已Approved，55项候选验收not_run。全局AI计费以05/16批准条款为准。
- [36 统计事实、指标与计算合同](spec/36-r0-09-statistics.md)
- [37 个人复盘、评估与AI分析](spec/37-r0-09-review-assessment.md)
- [38 用户端、Owner与验收](spec/38-r0-09-ux-governance.md)

## v1.9 R0-10 AI原生能力中枢
R0-09十项明确批准，累计85项。R0-10十二项现已Approved；64项新增验收全部not_run；不修改业务代码。BILL-D01适用于全部AI入口。
- [39 AI运行时、能力目录与模型网关](spec/39-r0-10-ai-runtime.md)
- [40 工具授权、确认、上下文与记忆](spec/40-r0-10-ai-tools-context.md)
- [41 流式协议、计量与可靠性](spec/41-r0-10-ai-protocol.md)
- [42 AI交互、Owner控制及验收](spec/42-r0-10-ai-governance.md)

## v2.0 R0-11 共学、社区与学习激励
R0-10十二项明确批准，累计97项。R0-11十二项Proposed；64项候选验收全部not_run。文字共学优先，音视频及实物/商业权益商城独立发布门。未修改业务代码。
- [43 好友、房间与实时共学](spec/43-r0-11-social-rooms.md)
- [44 社区、共享、消息及安全](spec/44-r0-11-community-privacy.md)
- [45 排行、挑战与星光激励](spec/45-r0-11-incentives.md)
- [46 用户端、Owner、决策与验收](spec/46-r0-11-ux-governance.md)

## v2.1 R0-12 商业、会员、Token及活动
R0-11十二项及SOC-D13、MEM-D01明确批准，累计111项。R0-12十四项Proposed；72项候选验收全部not_run。无正式定价、无真实收款、无业务代码修改。
- [47 会员权益、商品及订阅](spec/47-r0-12-membership.md)
- [48 Token钱包、计量及成本](spec/48-r0-12-wallet.md)
- [49 支付、订单、退款及财务](spec/49-r0-12-payment.md)
- [50 营销活动、Owner、决策及验收](spec/50-r0-12-commerce-governance.md)

## v2.2 R0-13 个人中心、设置与辅助工具
R0-12十四项及MEM-D02/03明确批准，累计127项；R0-13十二项Proposed。首期基础会员、底层多等级配置；本地专用与通用Token分范围。新增60项候选验收全部not_run，未修改业务代码。
- [51 个人中心、偏好及数据权利](spec/51-r0-13-profile-settings.md)
- [52 梦校、时间节点、习惯及复试调剂](spec/52-r0-13-study-utilities.md)
- [53 用户端、Owner、决策及验收](spec/53-r0-13-ux-governance.md)

## v2.3 R0-14 Owner全局控制中心与安全治理
R0-13十二项及HOME-D09批准，累计140项；R0-14十四项Proposed。首页校园轮播保留。新增72项候选验收全部not_run；仅规范，无业务代码修改。
- [54 Owner统一工作台与能力矩阵](spec/54-r0-14-owner-workspaces.md)
- [55 配置控制平面与Product Studio](spec/55-r0-14-control-plane.md)
- [56 权限、客服、安全与运行治理](spec/56-r0-14-security-ops.md)
- [57 交互、决策与验收](spec/57-r0-14-governance-acceptance.md)

## v2.4 R0-15 一致性审计及研发准入
基线输入：868afe2117f266dd7785f300695e05cac7084c14；59份文档逐文件获取、规则扫描及关键合同复核，旧源码按重点路径补查。154项正式决策唯一ID；其他会话认证专项另列证据，未冒充完整原文。历史专题标题/累计数/候选接口属于当时快照，不是并列现行规则；以16正式批准记录及58冲突处置为准。所有测试not_run，禁止进入全面业务开发。
- [58 一致性审计与整改登记](spec/58-r0-15-consistency-audit.md)
- [59 154项决策追踪及测试索引](spec/59-r0-15-traceability.md)
- [60 研发准入、领域所有权及交付门](spec/60-r0-15-readiness.md)
- [61 认证专项证据与旧功能保留](spec/61-r0-15-auth-legacy.md)

## v2.5 F0–F1 工程合同候选
输入dbe1ec5fe694b77a0b9ed638eb1b6e348b496252；63份规范全部重新获取，按专题抽取合同复核。154项Approved保持，F0部分阻断（跨项目认证证据隔离），F1形成候选合同而非批准技术实现。62–68为本轮设计；68为R0-15跟踪状态增量，58保留历史审计。所有新增用例not_run。禁止业务编码及进入真实发布。
- [62 F0认证证据及身份合同](spec/62-f0-auth-evidence-contract.md)
- [63 F1架构ADR](spec/63-f1-architecture-adr.md)
- [64 F1权威领域及边界](spec/64-f1-domain-ownership.md)
- [65 F1状态机](spec/65-f1-state-machines.md)
- [66 F1业务命令及事件字典](spec/66-f1-command-event-catalog.md)
- [67 F1安全不变量及跨域协议](spec/67-f1-invariants-protocols.md)
- [68 F1冲突收口、准入及验收](spec/68-f1-gate-review.md)

## v2.6 F2数据合同
输入75240dc66203b3d28b6ca7cf7924fa71deaddd81；ENG-D01–06工程方向已批准，覆盖15项ADR方向；154项产品决策不变。295个候选逻辑表、2867个展开字段、613条显式FK候选，52项新增验收not_run。F0及参数阻断保持，无业务代码/DDL/迁移脚本。69–78为候选设计，不是最终数据库。
- [69 数据模型总体及全关系索引](spec/69-f2-erd-overview.md)
- [身份、档案及招生目录字段字典](spec/70-f2-identity-profile-catalog.md)
- [计划、专注、错题、考试及资料字段字典](spec/71-f2-learning-exam-material.md)
- [AI运行、上下文、统计及报告字段字典](spec/72-f2-ai-analytics.md)
- [共学、社区、星光、习惯及内容字段字典](spec/73-f2-social-incentive-content.md)
- [会员、范围化Token、活动及支付字段字典](spec/74-f2-commerce-wallet-payment.md)
- [Owner控制面、附件、通知、同步及审计字段字典](spec/75-f2-control-infrastructure.md)
- [76 约束、事务及索引](spec/76-f2-transactions-constraints.md)
- [77 旧数据迁移设计](spec/77-f2-migration-design.md)
- [78 静态复核及准入](spec/78-f2-review-gates.md)

## v2.7 F3 API候选
ENG-D07–12已批准，共12工程方向、154产品决策。新增79–88十份规范及8份机器可读合同；212个HTTP操作（含1渠道阻断占位）、16内部条目、56/56 F1命令映射、60事件候选、295实体逐项追踪（53未直接关联）、46新增候选验收not_run。F0及未决参数阻断保持，不开发业务代码/DDL/实际迁移。
- [spec/79-f3-api-contract-overview.md](spec/79-f3-api-contract-overview.md)
- [spec/80-f3-operation-register.md](spec/80-f3-operation-register.md)
- [spec/81-f3-permission-matrix.md](spec/81-f3-permission-matrix.md)
- [spec/82-f3-error-catalog.md](spec/82-f3-error-catalog.md)
- [spec/83-f3-idempotency-transactions.md](spec/83-f3-idempotency-transactions.md)
- [spec/84-f3-events.md](spec/84-f3-events.md)
- [spec/85-f3-offline-sync.md](spec/85-f3-offline-sync.md)
- [spec/86-f3-realtime.md](spec/86-f3-realtime.md)
- [spec/87-f3-contract-gaps.md](spec/87-f3-contract-gaps.md)
- [spec/88-f3-f2-traceability-gates.md](spec/88-f3-f2-traceability-gates.md)
- [OpenAPI与事件/实时合同目录](contracts/)

## v2.7.1 F3第二轮深化（候选）
新增45个HTTP操作候选、12个内部合同候选；原53个未关联实体均完成候选定位。新增228条字段及参数来源映射、16个最小事件候选。全量逐字段、事件消费者、未决参数及真实验收仍未关闭。
- [89 补充接口与内部合同](spec/89-f3-supplement-operations.md)
- [90 字段来源与53项差距处置](spec/90-f3-field-trace-supplement.md)
- [补充OpenAPI](contracts/openapi-f3-supplement.json)

## v2.7.2 F3 P0合同深化（候选）
统一76事件候选信封，修复注册意图ticket、登录请求互斥、退款quote定位及Owner实时票据；四项离线命令具体Schema，仍关闭未验证能力。累计258 HTTP候选（含1渠道占位），28内部候选；新增16 P0验收not_run。[91 P0绑定合同](spec/91-f3-p0-binding-contracts.md)。所有真实业务、认证/商业阻断保留。

## v2.7.3 F3配置与工具注册候选
新增44项配置注册、18组权益结构、39个AI工具候选，20项验收not_run。无批准默认值，全部候选禁用/待验证。F0、商业及通用Registered未决保持。 [92配置](spec/92-f3-owner-config-registry.md) · [93工具](spec/93-f3-ai-tool-contracts.md) · [94验收](spec/94-f3-config-tool-gates.md)。

## v2.7.4 状态机与事件边界
42组状态机初审，新增4个领域事件候选（累计80），8项验收not_run；[95 状态机追踪](spec/95-f3-state-transition-audit.md)、[97 事件验收](spec/97-f3-event-boundary-cases.md)。F0和F3剩余阻断保持。

## v2.7.5 字段来源初审
258 HTTP操作、295实体实际重读；2439字段出现位置，32个关键字段人工合同命中，全部分类留痕；不代表完整语义映射。 [96 字段来源初审](spec/96-f3-field-audit.md)。F3仍未冻结，不开发业务代码/DDL。

## v2.7.6 研究草案方向获用户确认（2026-12-02）
用户明确批准：555项候选原子要求及稳定编号；31行优先整改队列；权威字段/派生来源/逐对象权限映射；80种事件消费者设计方向（禁止递归及重复消费）；18组权益逐项合并、到期、超额及恢复（数值未核）；23项新增工具继续细化且正式写需确认；保留阻断直到完整合同及标准验证。仅授权本轮审阅草案入库，未批准业务开发、具体接口/字段冻结或真实迁移。后续每次推送必须再次明确授权。
原审阅14文件原文保留，原草案README移至[审阅记录](spec/98-f3-v2.7.6-review.md)，原manifest移至[校验清单](contracts/review-v2.7.6.manifest.json)，其原路径按此映射；原status为历史审阅状态，非当前推送状态。原完整README保留。五项metadata整改仍仅提案，未改现有OpenAPI。154产品决策、12工程方向及原F0阻断不变。
- [98 原子要求](spec/98-f3-atomic-requirements.tsv) · [稳定编号JSON](contracts/atomic-requirements.candidate.json)
- [99 字段语义与31行接口整改](spec/99-f3-field-and-interface-remediation.md)
- [100 事件消费者](spec/100-f3-event-consumers.tsv) · [协议](spec/100-f3-event-protocol.md)
- [101 配置权益](spec/101-f3-config-entitlement-semantics.md)
- [102 AI工具](spec/102-f3-ai-tool-expansion.md)
- [103 验证](spec/103-f3-schema-validation.md) · [23个实际Schema抽样结果](contracts/schema-sample-results.json)
下一轮v2.7.7从31行接口整改、字段及事件消费者细化开始，单独审阅授权后才能推送。

## v2.7.7 用户已确认的研究增量（2026-12-02）
已批准32个独立HTTP候选、13组F2缺口整改方向、原承诺及学习事实保护、独立考试离线候选、80+17候选事件双重去重、注册配置及最小AI工具输出、保留全部未决阻断。具体字段、接口、事件、数值及实施尚未冻结，不开发业务代码或实际迁移。原始审阅包18份内容不变，原README移至[审阅记录](spec/104-f3-v2.7.7-review.md)，manifest移至[摘要清单](contracts/review-v2.7.7.manifest.json)，清单中的README按上述路径映射；原README与87只追加。候选OpenAPI分卷独立，不并入现有七卷，不启用。F2/F0不改。
- [104 接口合同](spec/104-f3-priority-operation-contracts.md) · [字段追踪](spec/104-f3-priority-field-trace.tsv) · [独立OpenAPI](contracts/openapi-f3-priority.candidate.json)
- [105 原子追踪](spec/105-f3-atomic-trace.md) · [106 模型缺口](spec/106-f3-f2-model-gaps.md) · [107 Schema回归](spec/107-f3-schema-regression.md)
- [108 事件合同](spec/108-f3-event-consumer-refinement.md) · [109 工具及配置](spec/109-f3-tool-config-closure.md)
下一轮v2.7.8继续F3深化，单独批准后才能推送；F3尚未冻结。


## F3 v2.7.8-v2.7.15 and F4-01-F4-04 reviewed increments

- Approved original research files are preserved byte-for-byte. See [path mapping and SHA-256 evidence](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/path-map-F4-04.json).
- The 11 engineering blocker classes, 32 unmerged interface candidates and 62 disabled AI tool candidates remain; synthetic prototype evidence is not production acceptance.
- [Integrated offline prototype](prototype/f4-04-linked-preview.html) and [F5 handoff](spec/186-f4-04-f5-handoff.md). F5 and business implementation are outside this import.
- Original READMEs and manifests are archived by version; F4-02 browser evidence is separately archived at [F4-02 validation](review-archives/F4-02/contracts/browser-validation.results.json). F4-03 retains [its original validation path](contracts/browser-validation.results.json).

| Review | Original README | Original manifest |
|---|---|---|
| v2.7.8 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.8/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.8/manifest.json) |
| v2.7.9 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.9/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.9/manifest.json) |
| v2.7.10 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.10/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.10/manifest.json) |
| v2.7.11 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.11/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.11/manifest.json) |
| v2.7.12 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.12/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.12/manifest.json) |
| v2.7.13 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.13/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.13/manifest.json) |
| v2.7.14 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.14/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.14/manifest.json) |
| v2.7.15 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.15/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/v2.7.15/manifest.json) |
| F4-01 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-01/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-01/manifest.json) |
| F4-02 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-02/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-02/manifest.json) |
| F4-03 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-03/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-03/manifest.json) |
| F4-04 | [README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-04/README.md) | [manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F4-04/manifest.json) |


## F5 统一验收与实施准入（已评审，非业务实现）

- [统一验收矩阵](spec/187-f5-unified-acceptance-matrix.md) · [114项不变量](spec/188-f5-engineering-invariant-specs.md) · [实施切片](spec/189-f5-slice-admission.md)
- [实施与迁移计划](spec/190-f5-implementation-and-migration-plan.md) · [F4整改](spec/191-f5-f4-remediation.md) · [发布准入](spec/192-f5-release-gates-and-review.md)
- [555项验收规格](contracts/f5-atomic-acceptance-matrix.candidate.json) · [验证记录](contracts/f5-independent-validation.results.json) · [源证据锁](contracts/f5-source-lock.json)
- [原始README](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F5/README.md) · [原始manifest](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F5/manifest.json) · [原件路径与摘要索引](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/F5/path-map.json)。归档README中的相对路径按原始评审包根目录解析。
- 555项生产验收仍未运行，11类阻断仍保留；24项F4缺口及39项跨阶段启用边界按切片处理。R1-00仅允许隔离底座与合成探针，R1-01需另行批准。
