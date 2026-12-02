# 140 F3 68项领域缺口具体合同与F4/F5承接
555项原始需求稳定ID及原文字不改。340项已有部分直接候选支持；33项F4、114项F5、68项领域缺口继续独立。68项均已明确推荐服务职责、权威实体候选、具体守卫及验收样例，但并非68项已补齐或新增68条HTTP路由。内部服务/聚合读/现有命令扩展优先，真正缺外部能力才单独设计OpenAPI。新实体及服务名均须评审。此轮不把F4/F5计入API覆盖率。
| 稳定ID | 原子要求 | 候选职责 | 入口策略 | 权威候选 | 守卫 | 验收场景 |
| --- | --- | --- | --- | --- | --- | --- |
| AUTH-D01-R02 | 游客仅有限体验 | identity.guest_capability.resolve (local/internal) | public.experience.get + local namespace | capability_registry/page_registry | guest cannot authorize formal writes; local timer/tasks stored separately; explicit import preview only | guest can use local tasks, cannot call user/Owner mutation; imported record not rewarded |
| AUTH-D07-R01 | Owner可配注册礼包 | commerce.registration_benefit.policy.draft | Owner config/release draft | campaign_versions, tier_grant_policies | registration offer keyed by immutable eligibility slot; scope and budget; only actual AccountCreated | change offer after accepted registration does not duplicate or retroactively shrink |
| AUTH-D07-R02 | 会员赠予独立 | commerce.registration_benefit.fulfill membership slot | internal verified eligibility | order_fulfillments/entitlement_grants or independent grant origin (model decision pending) | membership gift not paid order; distinguish gift term and Token grants; no false payment | duplicate event creates one gift term only, no payment transaction |
| AUTH-D07-R03 | Token唯一发放 | commerce.registration_benefit.fulfill quota slot | internal verified eligibility | wallet_buckets/wallet_ledger | one account+stable benefit slot; scope/expiry/budget snapshot; idempotent ledger | recovery/binding/login do not reissue gift |
| ONB-D06-R03 | 默认建议七天 | planning.onboarding.suggest | deterministic preview, existing planning.schedule.preview adapter | template_versions/planning_drafts | seven-day suggestion is editable onboarding template, not forced deadline; no external model without paid AI request | skip, change days, empty goals still supported; no task until confirm |
| ONB-D07-R01 | Owner调整引导流程及文案 | profile.onboarding.template.draft | registered Owner draft and release | template_versions/config_versions | versioned step/copy keys, protected skip/resume, current active version | new flow affects new adoption not accepted steps |
| ONB-D07-R02 | 模板和分群 | profile.onboarding.template.target | registered segment reference | segments/rollout_assignments/template_versions | stable cohort without discriminatory security bypass; deterministic scope | same eligible subject stable assignment, revoked cohort not authorization |
| ONB-D07-R03 | 活动 | profile.onboarding.campaign.reference | reference published campaign only | campaign_versions/template_versions | campaign copy references genuine terms, never compulsory conversion | expired campaign not offered; ordinary onboarding remains |
| OWN-D01-R02 | 调整注册组件 | operations.studio.component.registration | Owner selects reviewed component version; platform registration separate engineering | component_registry/page_registry | Owner adjusts registered components only, not arbitrary executable code | unknown component rejected, protected slots preserved |
| HOME-D03-R02 | 布局/组件/内容/主题/分群可配 | operations.studio.manifest.compose | existing studio draft+preview, concrete props per component | studio_manifests/studio_component_instances | same renderer, all registered pages progressively; theme tokens and audience versioned | synthetic mobile/desktop preview; AI/timer/carousel protected |
| HOME-D07-R01 | 活动可配置 | operations.home.campaign.placement | registered campaign slot draft | studio_component_instances/campaign_versions | slot visibility does not grant rights; no timer obstruction; real eligibility | inactive campaign invisible without changing core timer |
| HOME-D08-R03 | 无渠道人工核验 | identity.recovery.manual_review | separate restricted case workflow | recovery_requests/recovery_reviews/support_access_grants | no trusted channel remains closed until real independent reviewer, evidence and risk policy approved | single owner cannot simulate dual review or issue password |
| CAT-D03-R01 | 按年度/院系/方向/学习方式区分 | catalog.offering.search | dedicated read/filter service; existing compare/get reused | offerings/offering_versions/departments | published release/year and institution/department/direction/mode filter | same major code across years stays distinct |
| CAT-D03-R02 | 动态考试单元 | catalog.exam_units.resolve | published offering unit projection | offering_exam_units/exam_unit_versions | choice group and ordering, no fixed subject list | dynamic units follow selected offering version, unknown distinct |
| CAT-D04-R01 | 更新提示 | catalog.adoption.diff | read version diff + notification intent | goal_candidates/catalog_claims/catalog_releases | adopted version remains until user explicit adopt | new data prompts not overwrites goal |
| CAT-D05-R03 | 收藏 | catalog.watch.set | dedicated user watch/favorite relationship candidate | new user catalog watch relation (not exam transfer watchlist) | scope by account and stable target, no public share | repeat favorite unique; archived release remains historical |
| CAT-D05-R04 | 提醒 | catalog.watch.notification | internal change detection and notification preference | catalog watch candidate/notifications | dedupe per watched target and material version; respect withdrawal | no duplicate alert on same release, no alert after unsubscribe |
| CAT-D07-R01 | 目录工作台 | catalog.owner.workbench.query | read import jobs/claims/release evidence | catalog_import_jobs/catalog_claims | show unknown/provenance/conflicts; no raw private data | readiness reflects actual verified evidence |
| CAT-D07-R03 | 回滚 | catalog.release.rollback.draft | new release referencing verified previous content, then publish | catalog_releases/catalog_claims | rollback prospective; adopted goals unchanged; CAS active catalog pointer | old release event cannot undo newer pointer |
| CAT-D08-R01 | 自动发现及提取 | catalog.discovery.job | internal registered source discovery with human verification | sources/source_documents/catalog_import_jobs | source permissions and provenance; no auto-publish | failed extraction remains unknown, not guessed values |
| CAT-D08-R02 | 差异草稿 | catalog.import.diff.preview | read candidate-vs-active evidence diff | catalog_import_jobs/catalog_claims | separate proposed fields, conflicts and source locator | reject stale base; publish requires human review |
| PLAN-D03-R01 | 固定日程 | planning.availability.set | versioned fixed schedule edit command | availability_rules/schedule_blocks | current owner and timezone, conflict preview; no fabricated completion | overlap returned as conflict, cannot silently erase obligations |
| PLAN-D03-R05 | 可调弹性 | planning.flexibility.policy | registered personal constraints / deterministic schedule preview | availability_rules/planning_drafts | budget and buffer bounds; no arbitrary override of fixed schedule | tight budget yields explicit conflicts not deleted tasks |
| PLAN-D04-R01 | 结转 | planning.carry_forward.preview_apply | typed reschedule draft reused | planning_drafts/tasks/plan_obligations | original due/baseline unchanged; separate current schedule | carry repeatedly does not raise denominator |
| PLAN-D05-R04 | 版本化模板 | planning.template.adopt | versioned template preview and explicit adoption | template_versions/planning_drafts | stable adoption key; repeated apply idempotent; no auto overwrite | new template version does not rewrite prior plan |
| FOCUS-D04-R01 | 游客及正式用户离线计时 | focus.local_candidate.import | guest namespace import + focus.candidate.submit | focus_candidates/focus_fact_versions | real source/interval proof; no reward upgrade from local | guest/local accepted duration marked source, stale account rejected |
| REV-D10-R02 | 归档 | review.entry.archive | typed lifecycle command candidate | mistake_entries/review_cycles | pause future occurrences; retain historical attempt/settlement | archive does not delete past review metrics |
| REV-D10-R04 | 恢复 | review.entry.restore | typed lifecycle command candidate | mistake_entries/review_cycles/deletion_tombstones | restore only retained archive; cannot revive deleted or old share | restore current rights; deleted tombstone rejects |
| MAT-D01-R03 | 容量待核 | material.capacity.resolve | read effective limit + write reservation | entitlement_grants/objects/object_references | count bytes once by defined ownership policy; quarantine and reservation bounded; base cap unapproved | over-limit prevents new write, no data deletion |
| MAT-D02-R04 | 联动错题任务 | material.link.propose | typed link to task/mistake and versioned annotation | material_annotations/tasks/mistake_entries | independent state; same owner and current reference authorization | deleting link does not delete either fact |
| MAT-D03-R04 | 导出删除 | material.data.scope | specific registered export/delete scope | data_requests/data_request_items/object_references | export owned authorized data; remove references before garbage collection; sharing revocation | delete own ref never destroys other legitimate owner's data |
| CLZ-D01-R02 | AI草稿 | material.cloze.propose | AI draft creation + confirmed material.card.publish | ai_proposals/cloze_versions/cloze_blanks | stable blank keys and valid answer structure, no strict exam assistance | draft no formal card or review progression |
| STAT-D03-R03 | 科目/活动趋势 | analytics.metric.trend | registered subject/activity dimensions read | metric_versions/metric_snapshots | same time rule/unit and source eligibility, unknown not zero | compare periods only compatible metric definitions |
| STAT-D07-R01 | 多维证据评估 | analytics.diagnostic.evaluate | evidence multidimensional rule service | metric_snapshots/diagnostic_observations | explicit source/limitation, no single fake mastery or admission score | missing dimension remains unknown with explanation |
| STAT-D09-R01 | Owner指标字典/投影/运营聚合/模板AIStudio | analytics.owner.metric.draft | versioned metric dictionary/projection and template release | metric_versions/projection_generations/template_versions | no arbitrary SQL; domain validation/rebuild and generation CAS | new metric version does not alter immutable report |
| STAT-D10-R01 | 私人报告 | analytics.report.list_get | private report query | report_snapshots/report_metrics | owner and profile, explicit authorized share separate | other account cannot enumerate reports |
| STAT-D10-R04 | 删除传播及访问控制 | analytics.report.erase | registered deletion item and projection invalidation | data_request_items/deletion_tombstones/report_snapshots | synchronous access revoke, async actual erasure and legal hold | stale link/cache cannot reveal deleted report |
| AI-D04-R01 | 全域最小权限读及草稿 | ai.tool.dispatch.registry | internal typed read/proposal services, not generic proxy | ai_tool_versions/ai_tool_invocations/ai_context_grants | 62 disabled, least privilege, egress consent and strict exam gate | unregistered tool/actor forgery denied |
| AI-D05-R04 | 受控撤销 | ai.proposal.compensate | domain-specific inverse command after confirmation | ai_execution_receipts/command_receipts | undo only supported effects; no rollback of paid ledger or private external send | stale inverse version conflicts; receipt retains history |
| AI-D08-R01 | 文字图片PDF公式代码 | ai.input.block.validate | registered text/image/PDF/math/code blocks | ai_messages/objects/object_references | scan/format/authorization and model capability; no hidden OCR/model cost | unsupported kind rejects before dispatch |
| AI-D11-R01 | Owner模型路由工具提示成本活动Studio版本治理 | ai.owner.version.workbench | registered provider/model/route/tool/prompt/meter references | ai_provider_versions/ai_model_versions/ai_tool_versions/config_versions | Owner independent audience; no secrets/SSRF; activation validates real capability | draft/verified/activated distinct; no user wallet |
| SOC-D01-R03 | 自愿匹配 | social.match.opt_in | dedicated voluntary settings and matching service | match_preferences | opt-in, coarse fields and block gate; never opens stranger messaging | withdrawal prevents new matches and removes stale projection |
| SOC-D06-R02 | 语音视频屏幕独立门 | social.media.grant | independent media authorization service | media_grants/room_memberships | voice/video/screen independently consented, real channel readiness, no monitoring | revoked member cannot join media; default disabled |
| SOC-D08-R03 | 通知勿扰 | notification.preference.resolve | registered category/channel/device DND resolver | preference_values/notification_deliveries | distinguish read/delivery; security/legal exceptions separately approved | DND changes suppress ordinary notification not message fact |
| SOC-D11-R03 | 媒体高级按商业门 | social.media.entitlement.resolve | resolve paid advanced media capability separate from membership | entitlement_grants/media_grants | capability verified plus explicit media grant; ordinary room free | membership does not override disabled media or consent |
| SOC-D12-R01 | Owner房间/匹配/社区/消息/激励/隐私/实时/AI/Studio治理 | social.owner.policy.workbench | registered version references across existing domains | config_versions/component_registry/capability_registry | no arbitrary private room actions; moderation case receipt; protected member state | unsafe policy cannot publish; support access bounded |
| COM-D01-R04 | 后续等级可配 | commerce.tier.draft | typed tier and SKU draft authoring | membership_tiers/tier_versions/sku_versions | future configurable tier only verified benefits; preserve old promises | draft cannot be purchased before readiness |
| COM-D05-R01 | 新销售计量及未来授予可调 | commerce.offer_meter.publish | typed future price/meter/grant versions | sku_versions/meter_versions/tier_grant_policies | accepted quote/run/issued buckets locked; new effective scope only | price change leaves accepted quote unchanged |
| COM-D11-R01 | 退款规则公示 | commerce.refund.policy.read | versioned terms and refund applicability projection | sku_versions/refund_requests | show actual terms/current case, no guarantee unknown real channel | refund quote references exact original payment and policy |
| COM-D12-R01 | 礼包试用兑换码券 | commerce.promotion.draft | registered gift/trial/code/coupon types | commercial_codes/campaign_versions/commercial_redemptions | one effect per stable qualification; no double budget, no fake payments | duplicate redemption same receipt, expired code denied |
| COM-D14-R02 | 成本贡献分析 | commerce.cost_contribution.query | read aggregate paid receipts minus refunds and observed cost | payment_transactions/refund_requests/cost_observations | cash receipts != profit; unknown cost separate; currency not mixed | unknown costs cannot report precise profit |
| COM-D14-R03 | Studio及发布 | commerce.studio.offer.bind | reference verified offer in protected component | studio_manifests/sku_versions | layout preview not actual sale or entitlement grant | unready SKU cannot be shown as purchasable |
| PREF-D01-R03 | 统一统计 | profile.workbench.metrics | same analytics.query projection | metric_snapshots | private workspace only, no duplicate client computation | home/profile/report match same snapshot |
| PREF-D04-R01 | 学习专注预设复用域 | profile.study_preset.adopt | typed preset with domain refs | preference_definitions/preference_values/focus_policies | personal preferences do not change active session rules | new preset prospective, running focus locked |
| PREF-D05-R01 | 通知类别渠道设备及勿扰 | notification.settings.update | registered per-category/channel/device preferences | preference_values/devices | current actual OS permission separate from requested setting | disabled system permission not claimed sent |
| PREF-D07-R02 | 多目标引用 | profile.vision.goal_refs | private board-to-goal association candidate | vision_boards/goal_candidates | multiple authorized goal references, no forced primary | removing vision reference not deleting goal |
| PREF-D08-R02 | 官方估计自定义未知 | profile.milestone.source.validate | typed day/instant/unknown precision | personal_milestones/catalog_events | source official/estimated/custom/unknown; date and instant not conflated | unknown date renders unknown, no fabricated countdown |
| PREF-D08-R03 | 模板预览 | profile.milestone.template.preview | versioned template diff and adoption | milestone_template_adoptions/template_versions | preview only; stable adoption key, user confirm | duplicate template not duplicate milestones |
| PREF-D08-R04 | 更新提示 | profile.milestone.version_notice | source change notification and adopt | catalog_events/personal_milestones/notifications | preserve personal override, suggest diff | no automatic replacement of user date |
| PREF-D09-R02 | 自定义寄语可关闭 | profile.motto.preference | private text and visibility toggle | vision_boards/preference_values | ordinary personalization free, content rights separate | disabled quotes hidden; no loss of private note |
| PREF-D09-R03 | 习惯打卡请假独立 | habit.occurrence.excuse | distinct check/leave/skip command | habit_occurrences/habit_events | no manufactured streak or focus fact; versioned rule | leave not credited as completed study |
| PREF-D10-R02 | 复试准备 | exam.retest.prepare | private task/checklist plan plus evidence calculator | tasks/admission_scenarios/transfer_watchlist | no official application or fabricated ratio; fixed rules | unknown retest formula not defaulted |
| PREF-D11-R02 | 增强按权益 | commerce.entitlement.resolve | effective typed entitlement read/gate | entitlement_definitions/entitlement_grants | advanced feature only; protect free baseline and data rights | expiry blocks new excess only, no data loss |
| PREF-D11-R03 | AI计量 | ai.billing.route.resolve | same quote/reserve/settle pipeline | ai_quotes/meter_versions/wallet_buckets | all active AI metered, ordinary auxiliary use free, Owner only measure | replay and confirm not billed twice |
| PREF-D12-R01 | Owner偏好默认/素材/模板/招生规则/数据治理/帮助Studio | operations.preference_content.workbench | registered defaults/assets/templates/catalog release/help | config_definitions/template_versions/asset_collections/catalog_releases | version refs, same Studio renderer, protected privacy | default change does not overwrite personal preference |
| OWN-D08-R05 | 数据权利 | operations.data.rights.queue | purpose-limited data request query and audited domain handling | data_requests/data_request_items/support_access_grants | rights free; case/field scope; no arbitrary impersonation | support cannot browse unrelated export or private payload |
| OWN-D09-R01 | 商业等级钱包AI活动内容复用权威 | operations.commerce_ai_control.workbench | single domain authority references in shared workbench | tier_versions/sku_versions/ai_tool_versions/campaign_versions | no second price or wallet authority; domain command/approval | duplicate config cannot override actual ledger |
| OWN-D11-R04 | 实验 | operations.experiment.resolve | stable assignment and aggregated experiment evidence | segments/rollout_assignments/metric_snapshots | no unsafe experiments on security/paid floor; sample/denominator/watermark | same assignment stable, missing data not causal proof |
## 33项F4原型承接
| ID | 需求 | 场景 | 状态 |
| --- | --- | --- | --- |
| ONB-D01-R01 | 游客本地计时 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D01-R02 | 游客本地任务 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D02-R01 | 引导可跳过 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D02-R02 | 保存断点 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D02-R03 | 恢复 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D02-R04 | 重新配置 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D03-R04 | 未知倒计时不伪造 | 游客、首次用户、断点恢复、未知目标 | not_run |
| HOME-D01-R01 | 桌面六主入口 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D01-R02 | 移动五入口及更多 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D01-R03 | 行动优先 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D02-R01 | 用户可调整非核心组件 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D02-R02 | 主题 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D02-R03 | 快捷入口 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D06-R01 | 独立AI页 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D06-R02 | 全局入口 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D06-R03 | 业务上下文入口 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D07-R02 | 不遮挡核心学习 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D07-R03 | 不遮挡计时 | 桌面、移动、合成预览、异常及空态 | not_run |
| FOCUS-D02-R01 | 后台锁屏计时 | 运行、锁屏、断网及恢复 | not_run |
| STAT-D03-R02 | 热力 | 同指标水位、未知、区间及来源 | not_run |
| AI-D01-R02 | 独立全局业务Owner入口 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| SOC-D07-R04 | 避免泛社交 | 房间、隐私、成员状态及降级 | not_run |
| PREF-D02-R03 | 搜索 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D04-R03 | 主题声音无障碍 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D06-R01 | 缓存清除 | 设置、隐私、无障碍、多端与到期 | not_run |
| OWN-D02-R01 | 统一15工作区 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D02-R02 | 任务异常行动优先 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D05-R03 | 暂停手动减少动效 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D05-R04 | 不可永久移除 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D15-R01 | 工作流式后台 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D15-R02 | 响应式无障碍 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D15-R03 | 列表向导画布回执 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D15-R04 | 非CRUD堆积 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
## 114项F5不变量承接
| ID | 需求 | 场景 | 状态 |
| --- | --- | --- | --- |
| AUTH-D01-R03 | 私人云端访问拒绝 | 普通用户、Owner、游客、撤权、风险恢复 | not_run |
| AUTH-D02-R02 | 注册准入配置不能绕过身份核验 | 普通用户、Owner、游客、撤权、风险恢复 | not_run |
| AUTH-D05-R01 | 不强制绑定手机 | 普通用户、Owner、游客、撤权、风险恢复 | not_run |
| AUTH-D08-R03 | 普通凭据不能访问后台 | 普通用户、Owner、游客、撤权、风险恢复 | not_run |
| AUTH-D09-R02 | 不得替本人设置密码 | 普通用户、Owner、游客、撤权、风险恢复 | not_run |
| ONB-D01-R04 | 样例不导入 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D03-R01 | 无院校可学习 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D03-R02 | 无专业可学习 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D03-R03 | 无日期可学习 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D05-R02 | 用户确认后生效 | 游客、首次用户、断点恢复、未知目标 | not_run |
| ONB-D06-R01 | 手工及确定性模板免费 | 游客、首次用户、断点恢复、未知目标 | not_run |
| OWN-D01-R03 | 禁止任意代码和私人数据 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| HOME-D04-R01 | 同渲染器 | 桌面、移动、合成预览、异常及空态 | not_run |
| HOME-D04-R03 | 无真实副作用 | 桌面、移动、合成预览、异常及空态 | not_run |
| CAT-D02-R01 | 官方来源优先 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D02-R02 | 字段级证据 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D02-R03 | 覆盖及未知公开 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D04-R03 | 保留历史 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D06-R01 | 普通查询免费 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D08-R03 | 关键事实人工核验 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D09-R04 | 禁止系统教学库 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D10-R01 | 私人笔记及标签隔离 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D10-R02 | 公共分类独立 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D10-R03 | 学习状态独立 | 发布版本、来源证据、未知及私人隔离 | not_run |
| CAT-D10-R05 | 统计不重复 | 发布版本、来源证据、未知及私人隔离 | not_run |
| REV-D03-R04 | 无教学库 | 错题及正式复习证据 | not_run |
| EXM-D01-R04 | 不建教学题库 | 严格考试与候选答卷 | not_run |
| MAT-D01-R02 | 基础操作免费 | 私有资料、共享、容量与数据权利 | not_run |
| MAT-D03-R01 | 私人/共享/审核公共分离 | 私有资料、共享、容量与数据权利 | not_run |
| MAT-D03-R02 | 安全 | 私有资料、共享、容量与数据权利 | not_run |
| STAT-D01-R03 | 首页/AI/导出一致 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D02-R01 | 有效区间 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D02-R03 | 来源及缺失区分 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D02-R04 | 个人和竞争独立 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D03-R04 | 未分类保留 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D04-R01 | 原兑现/实时完成/实际量 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D04-R02 | 逐日目标版本独立 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D05-R01 | 错题复习/模考/背诵证据 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D05-R02 | 仅可比成绩对照 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D06-R03 | 确定性模板免费 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D06-R04 | 快照 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D07-R02 | 不虚构综合分/录取率 | 同指标水位、未知、区间及来源 | not_run |
| STAT-D08-R01 | AI区分事实假设建议 | 同指标水位、未知、区间及来源 | not_run |
| AI-D01-R03 | 非AI路径独立 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D02-R04 | BYOK非首发 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D03-R03 | 受控回退 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D04-R02 | 禁止裸SQL任意执行 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D05-R05 | 高危专审批 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D06-R05 | 提示注入隔离 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D08-R04 | 无教学库 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D09-R04 | 乱码专项测试 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D11-R02 | 安全不可覆盖 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D12-R03 | 降级 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| AI-D12-R04 | 普通功能可用 | 独立AI、业务入口、严格考试、Owner独立受众 | not_run |
| SOC-D01-R04 | 陌生私信默认关 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D03-R03 | 多端镜像 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D03-R04 | 成员/在线/媒体容量独立 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D04-R02 | 归属区间 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D04-R03 | 心跳恢复 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D05-R03 | 隐私模式 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D06-R03 | 默认关 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D06-R04 | 不强制监督 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D09-R02 | 全站/房间时长分离 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D09-R03 | 合规事实 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D10-R01 | 星光不兑Token现金 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D10-R02 | 唯一奖励 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D10-R04 | 冲正 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D10-R05 | 非负 | 房间、隐私、成员状态及降级 | not_run |
| SOC-D11-R01 | 普通共学及社交免费 | 房间、隐私、成员状态及降级 | not_run |
| COM-D02-R02 | 基础功能及数据权利免费 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D03-R04 | 永久权益保护 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D04-R04 | 最早到期优先 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D05-R02 | 保护已付及已发 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D05-R03 | 追加独立 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D06-R01 | 到期保留数据房间购买Token | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D06-R02 | 超额限新增不删 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D08-R03 | 未知限时 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D08-R04 | 退款冲正非负 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D09-R01 | 微信支付宝分批验收 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D09-R03 | 唯一履约 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D09-R04 | 未验不收款 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D11-R03 | 指定额度冻结 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D12-R02 | 单层归因 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D12-R03 | 独立用途 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D12-R04 | 反滥用 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D13-R02 | 原子预算 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D13-R04 | 耗尽新报价 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| COM-D14-R04 | 价格容量验证 | 免费底线、权益、钱包、真实交易与失效 | not_run |
| PREF-D01-R04 | 字段授权 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D01-R05 | 会员可隐藏 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D03-R03 | 离线安全白名单 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D04-R02 | 运行锁规则 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D05-R02 | 真实权限状态 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D06-R05 | 免费 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D07-R03 | 私照和公共目录隔离 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D09-R04 | 不造时长奖励 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D10-R05 | 不代办官方 | 设置、隐私、无障碍、多端与到期 | not_run |
| PREF-D11-R01 | 普通工具免费 | 设置、隐私、无障碍、多端与到期 | not_run |
| OWN-D02-R03 | 不复制权威 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D03-R02 | 唯一权威 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D03-R05 | 禁任意代码 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D04-R01 | 同渲染器 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D07-R01 | 首期单Owner | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D07-R03 | 最小委派 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D07-R04 | 对象授权 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D07-R05 | 风险复核 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D09-R02 | 禁止改私人事实余额 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D11-R03 | 脱敏授权下钻 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D11-R05 | 净收款非利润 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D13-R01 | 环境隔离 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D13-R04 | 撤权和账本对账 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D13-R05 | 上线门 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D14-R04 | 合规核验 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
| OWN-D14-R05 | 不冒充 | 15工作区、最小授权、发布、风险/异常回执 | not_run |
详细正反例承接记录见机器JSON。当前仅定义证据方向及部分具体领域场景；F5还需精确测试数据和可复算预期，未运行。
