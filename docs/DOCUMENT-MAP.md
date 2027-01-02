# 研时文档地图

入口复核于 2026-12-31，依据 main [886d6b99](https://github.com/2667598938/yanshi/tree/886d6b99f78febec3e506903e828681b19d96a34)。当前进度只查[项目状态](specification-baseline/management/STATUS.md)及其中链接的 PR 和 issue。**仍无全量验收或生产放行结论。**

[逐文件清单](DOCUMENT-INVENTORY.csv)的统计基线固定在 [df91dd29](https://github.com/2667598938/yanshi/tree/df91dd29a82f6e9a693cf354da4b42d29ebd9526)，可按路径、主题、时效和归档去向筛选。[审计与清理建议](DOCUMENT-AUDIT.md)列出相同内容、口径差异、引用阻塞及复核方法。三类按主要用途划分，原件是否搬迁另看清单。

## 当前有效

### 唯一推荐阅读顺序

1. **确认权限与版本。** 读 [AGENTS](../AGENTS.md)、[当前协作模式](specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式)及[任务流程](specification-baseline/management/NEXT-TASK.md)，再查[项目状态](specification-baseline/management/STATUS.md)与[授权记录](specification-baseline/management/AUTHORIZATION-LEDGER.json)。平台、后端、前端、文档按路径并行，目标为 main。[旧队列](specification-baseline/management/FOUR-CODEX-QUEUE.json)和[交接](specification-baseline/management/HANDOFF-REGISTER.json)用于追溯。
2. **确定需求与决策。** 读[工程索引](specification-baseline/ENGINEERING-INDEX.md)、[开发入口](specification-baseline/DOUBAO-START-HERE.md)和[规范基线](specification-baseline/README.md)，再定位[决策 16](specification-baseline/spec/16-decision-log.md)的条款及后续批准增量。区分已批准方向、拟议细节和实现授权。
3. **识别实际系统。** 先看[实现记录](implementation-status.md)与[架构](design-2026-10-25/02-ARCH-系统架构设计.md)、[数据](design-2026-10-25/03-DB-数据库设计.md)、[同步](design-2026-10-25/04-SYNC-离线同步引擎设计.md)。按下表回查对应主线实现、配置和专项说明。身份隔离服务另读 [R1 集成边界](../rebuild/r1-01a/INTEGRATION.md)和 [39 份文件去向及依赖](archive/rebuild/r1-01a/README.md)。
4. **核对合同。** 从 [F0 身份证据](specification-baseline/spec/62-f0-auth-evidence-contract.md)、[F1 架构](specification-baseline/spec/63-f1-architecture-adr.md)、[F2 数据模型](specification-baseline/spec/69-f2-erd-overview.md)到 [F3 接口总纲](specification-baseline/spec/79-f3-api-contract-overview.md)与[补卷](specification-baseline/spec/89-f3-supplement-operations.md)。按操作 ID 查[机器合同](specification-baseline/contracts/)和[字段跟踪](specification-baseline/contracts/trace/)，再用 [F4 联动原型](specification-baseline/prototype/f4-04-linked-preview.html)核对交互。
5. **核对验收和发布。** 从[人工用例](acceptance-checklist.md)到 [F5 矩阵](specification-baseline/spec/187-f5-unified-acceptance-matrix.md)、[不变量](specification-baseline/spec/188-f5-engineering-invariant-specs.md)、[切片准入](specification-baseline/spec/189-f5-slice-admission.md)与[发布门禁](specification-baseline/spec/192-f5-release-gates-and-review.md)。按[合并检查](specification-baseline/management/MERGE-GATES.md)核对同一候选的 CI 七项、迁移和 R1 两个专项。状态快照仅供参考。另查独审与实际环境验收。[交付矩阵](specification-baseline/management/DELIVERY-CROSSWALK.tsv)和[12 月 9 日发布清单](release-readiness-2026-12-09.md)保存历史口径。

### 人工用例中的旧预期

[原清单](acceptance-checklist.md)受[候选摘要](specification-baseline/evidence/20261229-reasons-receipt-order/SHA256SUMS.txt)约束，保留当时的步骤与“未测”标记。使用前先核对下列差异。

- 登录看 [T225 所在章节](acceptance-checklist.md#qq-邮箱登录策略与第三方渠道保留2026-12-09-新增)和[配置默认值](../server/app/config.py)。默认仅 email、qq.com、上限 100。页首 GitHub 与 10,000 的描述不能证明实际开放。
- [T69](acceptance-checklist.md#新规则补充验收优先执行)、[T95、T96](acceptance-checklist.md#新计时校验与独立准入验收)与 [T102、T103](acceptance-checklist.md#剩余功能补全验收)涉及旧共享、审批和增量读取。以[房间授权与撤权](room-sharing-2026-10-29.md)为准。跨成员读不到个人记录和题图才符合当前权限。

### 按问题查阅

| 主题 | 定位 | 适用边界 |
| --- | --- | --- |
| 学习、错题、离线 | [学习规则](specification-baseline/spec/02-learning.md) · [错因兼容](mistake-reason-compatibility.md) · [同步路由](../server/app/routers/sync.py) | 按账号隔离，核对事务入队、回执、断网、换号、冲突与恢复 |
| 身份与注册 | [主应用配置](../server/app/config.py) · [身份实现差异](specification-baseline/review-archives/R1-01A-admission/evidence/a5-formal-entry-admission.md) · [隔离十操作](specification-baseline/review-archives/R1-01A-admission/contracts/ten-operation-contracts.candidate.json) | 主应用与隔离身份入口分别取证。归档目录中仍有运行依赖 |
| 共学与媒体 | [房间共享](room-sharing-2026-10-29.md) · [席位](room-seats-rules.md) · [SFU](sfu-room-operation.md) | 共享看字段授权和撤权。席位顺序与容量分开，mesh 为 6 人，SFU 目标 25 人 |
| AI | [网关合同](ai-sprint/20261207/API-CONTRACT.md) · [增量交接](ai-sprint/20261207/GATEWAY-HANDOFF.md) · [主路由](../server/app/routers/ai.py) | 核对模型目录、派发、预算、流事件、计量与用户权限。旧个人密钥流程已变化 |
| 商业与支付 | [商业和工单](commerce-support-operation.md) · [人工交易](manual-commerce-operation.md) · [支付](payment-operation.md) · [结算](coupon-settlement-operation.md) · [营销](marketing-operation.md) | 区分订单、到账、履约、退款与对账，真实商户链路另验 |
| 客服 | [分配](support-assignment-operation.md) · [附件](support-attachment-operation.md) · [评价](support-rating-operation.md) · [响应](support-response-operation.md) · [工时与 SLA](support-worktime-sla.md) | 派单、权限、时限和报表按当前设置核对 |
| 内容与运营 | [帮助](help-center-operation.md) · [反馈](help-feedback-operation.md) · [公告](notice-operation.md) · [实时事件](realtime-events-operation.md) · [分群](user-segments-operation.md) · [驾驶舱](cockpit-operation.md) · [装修](site-appearance-operation.md) | 核对可见性、发布版本、站内送达及回滚 |
| 工程流程 | [ADR](adr/README.md) · [验证目录](specification-baseline/validation/) · [工作流](../.github/workflows/) | ADR 0001 记录积压 PR 的批次收口。以实际触发范围和候选 SHA 判断检查是否齐全 |

### 12 月 31 日新增问题

[#445](https://github.com/2667598938/yanshi/pull/445) 的归档清单与 [#470](https://github.com/2667598938/yanshi/pull/470) 的复核证据见[审计增补](DOCUMENT-AUDIT.md#两次文档变更)。下表按问题列出查阅起点，验收结果以对应 issue 的证据为准。

| 问题 | 相关资料 | 核对重点 |
| --- | --- | --- |
| [#449](https://github.com/2667598938/yanshi/issues/449) | [人工交易](manual-commerce-operation.md) · [驾驶舱](cockpit-operation.md) | 确认实收后，终止前如何处置账款，待履约订单是否可见 |
| [#450](https://github.com/2667598938/yanshi/issues/450) | [计费](specification-baseline/spec/05-billing.md) · [网关合同](ai-sprint/20261207/API-CONTRACT.md) | 商品能否消费，正式价目与供应商预算是否一致 |
| [#451](https://github.com/2667598938/yanshi/issues/451) | [产品规范](specification-baseline/spec/01-product.md) · [网关交接](ai-sprint/20261207/GATEWAY-HANDOFF.md) | BYOK 退役后，历史密钥是否仍会自动启用 |
| [#452](https://github.com/2667598938/yanshi/issues/452) | [会员规则](specification-baseline/spec/47-r0-12-membership.md) | 普通购买与赠送是否保留永久权益 |
| [#453](https://github.com/2667598938/yanshi/issues/453) | [商业和工单](commerce-support-operation.md) · [钱包](specification-baseline/spec/48-r0-12-wallet.md) | 管理员重复赠送能否按业务请求去重并独立留痕 |
| [#454](https://github.com/2667598938/yanshi/issues/454) | [营销](marketing-operation.md) · [用户分群](user-segments-operation.md) | 领取、审核和分群写入是否与审计记录一同提交 |
| [#455](https://github.com/2667598938/yanshi/issues/455) | [支付](payment-operation.md) · [营销](marketing-operation.md) | 新增记录后，较早的待审退款和营销领取能否按总数逐页查全 |
| [#469](https://github.com/2667598938/yanshi/issues/469) | [体验规范](specification-baseline/spec/07-ux.md) · [梦校轮播](../web/src/components/SchoolHero.vue) | 相册撤图后，即使新图加载失败也应停止展示旧图 |
| [#471](https://github.com/2667598938/yanshi/issues/471) | [会员与支付](specification-baseline/spec/169-f3-membership-payment-refund-campaign.md) | 后台直接续期重试能否返回原回执，旧页面能否覆盖新状态 |

## 历史归档

- [本次迁入的原件](archive/)包括 10 月[内测登录策略](archive/functional-qa-2026-10-29.md)、[旧登录布局](archive/login-layout-2026-10-28.md)、[房型变更](archive/room-type-edit-2026-10-30.md)、[旧图集](archive/screenshots/)、[AI 视觉复核](archive/ai-sprint/20261207/GEMINI-VISUAL-AUDIT.md)及[本地冒烟](archive/specification-baseline/evidence/20261209-deploy-readiness/README.md)。旧目录保留同名 `.ARCHIVED.md`，按清单末两列可以双向定位。
- [旧设计包](design-2026-10-25/)、[阶段验收](phase0-acceptance.md)、[旧派工](four-codex/)、[AI 冲刺](ai-sprint/20261207/)仍有外部入口或局部有效内容。历史标题中的“当前”“最新”只适用于对应日期。
- [评审归档](specification-baseline/review-archives/)保存原件、路径映射、版本清单和核验记录。旧 `.review.md`、[R-HIST 报告](specification-baseline/review-archives/R-HIST-round2/README.md)及 [已归档的 002 提案](archive/rebuild/r1-01a/review-pending/README.md)不能作为新任务、迁移或发布指令。

## 证据留存

**同一数字可能衡量完全不同的对象。** 从[证据目录](specification-baseline/evidence/)进入包内 README，先查版本和环境，再查原始输出。只有摘要相符时才能确认字节相同，运行结论仍需按版本审查。

| 证据 | 本基线仍可采信 | 不能据此认定 |
| --- | --- | --- |
| [R1 入库状态](specification-baseline/review-archives/unified-inventory-20261202/import-status.json) | [固定提交回读](specification-baseline/evidence/20261231-document-recheck/README.md#原件核验)通过，准入 18/18、交接 11/11、B 研究 17/17、隔离 CI 8/8 | 54/54 是历史跨分支入库统计。身份 [48 项专项](specification-baseline/review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json)须逐项核验，[#27](https://github.com/2667598938/yanshi/issues/27) 独审仍开放 |
| [F4 交接](specification-baseline/spec/186-f4-04-f5-handoff.md)及[锁定来源](specification-baseline/evidence/sources/) | 合成主链 18/18，视口 464/464。33 项直接要求中 9 通过、19 部分、5 未执行 | 仍有 24 项遗留。F5 的 555 项及其中 114 项不变量在候选合同里均为 `production_acceptance=not_run` |
| [12 月 7 日交接](specification-baseline/evidence/serial-handoff-20261207/README.md)、[8 日环境观察](specification-baseline/evidence/20261208-production-check/README.md)、[9 日 HTTP](archive/specification-baseline/evidence/20261209-deploy-readiness/run.json) | 早期分支和当时环境记录。HTTP 为 18 通过、0 失败、1 跳过 | 当前生产版本、上线结果、真实邮件、支付或模型计费 |
| [旧依赖门禁](specification-baseline/evidence/20261229-ci-gate-343/README.md) → [#352 工作流](specification-baseline/evidence/20261229-image-codecs-ci/README.md) → [同版本独审](specification-baseline/evidence/20261229-review-352/README.md) | #345 的失败与 #352 的九个作业通过对应不同提交。#352 独审为 **fail** | 后续提交继承旧绿灯，或通过 CI 即完成独审。另查 [#343](https://github.com/2667598938/yanshi/issues/343) |
| [12 月 28 日媒体实验](specification-baseline/evidence/20261228-sfu-livekit-media/README.md)及[后续交接](specification-baseline/management/HANDOFF-REGISTER.json) | [容量记录](specification-baseline/management/SFU-ACCEPTANCE.md)中全互订首帧三轮分别为 1,078、1,110、1,144，均未达到 1,200 | [#426](https://github.com/2667598938/yanshi/issues/426) 全互订 1,200 路待独立验收，[#431](https://github.com/2667598938/yanshi/issues/431) 要求验收前保持 SFU 关闭 |

[ROOM-09 至 ROOM-12 核验](specification-baseline/evidence/20261231-document-recheck/README.md#房间候选)区分 PR 关闭、提交进入主线、证据登记和独审。[旧链接对照](specification-baseline/evidence/20261231-document-recheck/README.md#历史链接对照)给出 28 个失效相对路径的核验入口，原件保持不变。

在 df91dd29，12 月 28–30 日的 98 份日期目录 README 均含完整提交号，部分同时列出规范、父提交、候选及模拟合并版本。不得把文中第一个 SHA 默认当成验收对象。清单中的提交摘录用于检索，实际判定须回读原包。
