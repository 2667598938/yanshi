# F3 字段语义专项候选（v2.7.8）
源 f19df568；重新解析远程旧7卷索引，历史2439位置：886协议、849同名候选、225歧义、435未定位、25阻断、19已人工候选。此次从225+435中挑出全部69处expected_revision、65处state、44处id，共178处逐位置提出权威来源或明确DTO拆分/注册阻断。

- [逐位置TSV](111-f3-field-semantic-resolution.tsv) · [机器索引](../contracts/field-semantic-resolution-v2.7.8.candidate.json)。candidate只表示建议语义，blocked表示仍需模型/权限/DTO/外部证据裁决；两者都未验收、未自动回写旧索引。
- CAS保护对象的revision，不等于业务version、fence、writer_epoch、permission_epoch、stream watermark；对联合事务还须校验全部对象/当前指针及hash。新建/不存在与已有revision=0不能混淆，待M12及各upsert明确。
- 例如退款请求状态不是渠道尝试状态，申请入房不是成员active，上传完成不是扫描ready，run终态不等于计费终态。动态topic/citation/context引用必须由注册kind选择权威对象并当前鉴权，不从UUID推测权限。
- 发现原声明表缺plans（baseline.lock）、ai_runs（budget.extend）、rooms（transfer.request），应在下一轮候选合同增加真实依赖，不能自动修改七卷。其余源列、nullable/枚举及转换规则仍需逐域裁决。

## 核验材料
下列行仅用于精确核对旧索引中的operation/position/pointer；每一行均Proposed。

```tsv
operation_id	position	field_pointer	authority_or_candidate	guard	candidate_state
identity.session.revoke	request	/expected_revision	auth_sessions.revision	session_id，当前principal与audience；撤权同时重验auth_epoch	candidate
identity.binding.replace	request	/expected_revision	auth_identities.revision	identity_id，另锁principal及身份唯一性、核验新旧证明	blocked-F0
identity.binding.unlink	request	/expected_revision	auth_identities.revision	identity_id，锁principal及有效登录方式集合，最后方式保护	blocked-F0
profile.onboarding.apply	request	/expected_revision	onboarding_sessions.revision	当前本人onboarding session；档案及目标版本关联核验	candidate
profile.profile.activate	request	/expected_revision	study_profiles.revision	profile_id与账号；单当前档案锁，另校验当前指针	candidate
profile.target.adopt	request	/expected_revision	study_profiles.revision	profile_id；采用已验证offering版本或合法自定义；目标历史保留	candidate
profile.preference.update	request	/expected_revision	preference_values.revision	definition_id+scope_kind+scope_key，M12缺行与继承CAS	blocked-M12
profile.public.update	request	/expected_revision	public_profiles.revision	本人公开主页，与头像授权独立；缺行需明确创建CAS	blocked-absent
profile.vision.save	request	/expected_revision	vision_boards.revision	board_id存在时CAS；新增明确absent分支；附件当前授权	blocked-upsert
profile.milestone.save	request	/expected_revision	personal_milestones.revision	node_id存在时CAS；新增明确absent分支	blocked-upsert
profile.goals.daily.set	request	/expected_revision	goal_daily_versions.revision	本人profile+study_day+subject稳定当前版本，缺行及版本锁需细化	blocked-current-pointer
operations.data.import_confirm	request	/expected_revision	import_previews.revision	request_id关联唯一预览；另验data_requests.state、manifest hash与逐组源版本；建议字段名expected_preview_revision	blocked-model
notification.read	request	/expected_revision	notifications.revision	notification_id本人；阅读不等同外部送达	candidate
sync.batch.push	request	/operations/*<variant2>/expected_revision	tasks.revision	variant2 planning.task.edit；target_id本人，依赖DAG及operation key	blocked-sync
sync.batch.push	request	/operations/*<variant3>/expected_revision	tasks.revision	variant3 planning.task.reschedule；target_id本人，原承诺保留	blocked-sync
planning.baseline.lock	request	/expected_revision	plans.revision	plan_id；补x-yanshi-f2-tables中的plans；另锁选中task版本并绑定确认hash	blocked-trace-gap
planning.task.edit	request	/expected_revision	tasks.revision	task_id本人，明确可编辑字段，不覆原承诺	candidate
planning.task.reschedule	request	/expected_revision	tasks.revision	task_id本人；原定日/截止/排期分离	candidate
planning.task.complete	request	/expected_revision	tasks.revision	task_id本人；验收标准与有效叶，不能制造学习事实	candidate
planning.task.reopen	request	/expected_revision	tasks.revision	task_id本人；保持历史，按事实重算投影	candidate
planning.task.cancel	request	/expected_revision	tasks.revision	task_id本人；不删除原承诺分母	candidate
planning.schedule.apply	request	/expected_revision	planning_drafts.revision	draft_id；另锁目标tasks/schedule_blocks及source revisions，重算hash	candidate
planning.series.apply	request	/expected_revision	recurring_series.revision	series_id；draft_id与版本及有效日起点联合检查	blocked-M02
focus.lease.acquire	request	/expected_revision	focus_sessions.revision	session_id；另锁focus_epochs及lease，fence独立于revision	candidate
focus.session.start	request	/expected_revision	focus_sessions.revision	session_id；当前fence及真实设备，规则快照	candidate
focus.session.pause	request	/expected_revision	focus_sessions.revision	session_id；当前fence，不延长考试截止	candidate
focus.session.resume	request	/expected_revision	focus_sessions.revision	session_id；当前fence，不重造会话	candidate
focus.session.finish	request	/expected_revision	focus_sessions.revision	session_id；当前fence、唯一关闭事实及有效区间	candidate
focus.conflict.resolve	request	/expected_revision	focus_conflicts.revision	conflict_id；related_revisions必须类型化并全量核验，M03	blocked-M03
review.occurrence.defer	request	/expected_revision	review_occurrences.revision	occurrence_id；锁cycle，原due不改，不能延迟已结算	candidate
review.occurrence.settle	request	/expected_revision	review_occurrences.revision	occurrence_id；cycle未暂停、题版本、唯一settlement	candidate
exam.attempt.submit	request	/expected_revision	exam_attempts.revision	attempt_id；writer epoch、deadline、答案manifest另验	candidate
exam.score.revise	request	/expected_revision	exam_attempts.revision	attempt_id；当前score版本随attempt CAS原子更新；独立正式评分，不改答卷	candidate
habit.occurrence.check	request	/expected_revision	habit_occurrences.revision	occurrence_id本人；自报来源与原定日分离	candidate
ai.context.revoke	request	/expected_revision	ai_context_grants.revision	grant_id本人；同步权限epoch撤权门	blocked-M05
ai.run.cancel	request	/expected_revision	ai_runs.revision	run_id本人；取消请求非终态，与worker_epoch分离	candidate
ai.run.budget.extend	request	/expected_revision	ai_runs.revision	run_id本人；声明表缺ai_runs；另锁原run/预约/quote用途与预算	blocked-trace-gap
ai.proposal.revise	request	/expected_revision	ai_proposals.revision	proposal_id；当前proposal version及新hash绑定	candidate
ai.proposal.confirm	request	/expected_revision	ai_proposals.revision	proposal_id；指定current version/hash、当前权限与对象版本	candidate
ai.memory.delete	request	/expected_revision	ai_memory_items.revision	memory_id本人；墓碑及权限清除独立	blocked-M05
commerce.payment.start	request	/expected_revision	purchase_orders.revision	order_id本人；锁订单及支付尝试唯一资格，渠道阻断	blocked-payment
social.friend.accept	request	/expected_revision	friend_requests.revision	request_id接收方；双方block与唯一好友关系锁	candidate
social.room.join_review	request	/expected_revision	room_join_requests.revision	room_id+request_id；房主/协管权限、容量与正式激活独立	candidate
social.room.leave	request	/expected_revision	room_memberships.revision	room_id+当前account；成员、位置、媒体权限另锁	candidate
social.share.revoke	request	/expected_revision	share_grants.revision	grant_id授予人；同步权限门，不仅异步删除	blocked-M09
content.publication.submit	request	/expected_revision	publications.revision	publication_id；指定version_id必须属于当前稿，版权声明与审批独立	candidate
content.publication.withdraw	request	/expected_revision	publications.revision	publication_id本人；发布版本及当前授权立即阻断	candidate
operations.work_item.resolve	request	/expected_revision	work_items.revision	work_item_id授权委派；真实领域回执绑定而非凭工单改变业务事实	candidate
identity.owner.recovery_assist	request	/expected_revision	recovery_requests.revision	request_id及风险复核，Owner独立MFA；不代设密码	blocked-F0
catalog.release.publish	request	/expected_revision	catalog_releases.revision	release_id；基线及manifest hash、证据完整性、指针CAS	candidate
content.publication.review	request	/expected_revision	publication_versions.revision	version_id；所属publication当前稿/审核权限联合校验，审核不等于发布	candidate
content.paper.approve	request	/expected_revision	paper_versions.revision	version_id；原来源及授权审批，审批非发布	candidate
operations.config.draft	request	/expected_revision	config_versions.revision	definition_id+scope_key的当前草稿基线；需明确创建与已有base、版本序列锁，非全局definition revision	blocked-M13
operations.release.validate	request	/expected_revision	release_bundles.revision	release_id；manifest hash、领域就绪证据及环境	blocked-M13
operations.release.approve	request	/expected_revision	release_bundles.revision	release_id；审批hash、当前基线、独立复核	blocked-M13
operations.release.publish	request	/expected_revision	release_bundles.revision	release_id；active pointer和prepared digest联合CAS	blocked-M13
operations.release.rollback	request	/expected_revision	release_bundles.revision	release_id当前源发布；目标版本、现行pointer、依赖及权限重验，新版本	blocked-M13
operations.studio.draft	request	/expected_revision	studio_manifests.revision	page_id当前草稿；新增absent或base manifest明确分支；注册组件版本	blocked-M13
operations.ai.provider_draft	request	/expected_revision	ai_providers.revision	provider_id；新版本不直接覆盖active，base版本及密钥引用独立；F0/SSRF	blocked-provider
ai.owner.run.cancel	request	/expected_revision	ai_runs.revision	run_id属于当前Owner principal；无用户钱包	candidate
ai.owner.proposal.confirm	request	/expected_revision	ai_proposals.revision	proposal_id属于Owner；current version/hash、step-up与专门发布流程	candidate
commerce.owner.refund.review	request	/expected_revision	refund_requests.revision	refund_id；原交易/冻结/真实渠道及独立审核	blocked-payment
commerce.owner.campaign.activate	request	/expected_revision	campaign_versions.revision	version_id；release及active pointer联合CAS、预算锁	blocked-M13
operations.job.retry	request	/expected_revision	background_jobs.revision	job_id；当前lease_epoch与外部unknown核对	candidate
material.reading_position.set	request	/expected_revision	reading_positions.revision	当前account+material_id；version_id授权与缺行创建CAS	blocked-upsert
analytics.diagnostic.dismiss	request	/expected_revision	diagnostic_observations.revision	diagnostic_id本人；仅提示状态，不改指标	candidate
social.match.disable	request	/expected_revision	match_preferences.revision	当前account偏好；缺行定义为未同意而非伪造记录	blocked-absent
social.room.transfer.request	request	/expected_revision	rooms.revision	room_id当前房主；声明表补rooms；锁当前成员/新房主资格	blocked-trace-gap
social.room.transfer.accept	request	/expected_revision	room_transfer_requests.revision	request_id受邀者；另锁room及现房主版本、资格重新核验	candidate
catalog.institutions.list	response	/items/*/id	institutions.id	机构稳定ID；release证据另字段	candidate
catalog.offering.get	response	/offering/id	offering_versions.id	DTO应明确版本ID，稳定offering_id另列	candidate
catalog.offering.get	response	/units/*/id	exam_unit_versions.id	若列表意图是关系记录则必须显式link_id；版本ID与关联ID不得混用	blocked-dto
catalog.compare	response	/items/*/id	offering_versions.id	对比版本，不用catalog_claims.id代替	candidate
catalog.classifications.list	response	/items/*/id	classification_nodes.id	分类节点；考试单元另字段	candidate
identity.challenge.issue	response	/state	verification_challenges.status	挑战签发状态与delivery送达独立，F0阻断	blocked-F0
identity.registration.intent	response	/state	registration_intents.status	意图状态不等于账户已创建，F0	blocked-F0
identity.recovery.initiate	response	/state	recovery_requests.status	恢复状态不等于邮件送达，F0	blocked-F0
identity.sessions.list	response	/items/*/id	auth_sessions.id	只本人/对应audience，不是device ID	candidate
identity.bindings.list	response	/items/*/id	auth_identities.id	身份绑定不是密码凭据ID，脱敏	candidate
identity.binding.add	response	/data/state	auth_identities.status	实际绑定，证据未验关闭	blocked-F0
identity.binding.replace	response	/data/state	auth_identities.status	新绑定状态与旧撤销回执分离	blocked-F0
identity.binding.unlink	response	/data/state	auth_identities.status	解除状态，不回传凭据	blocked-F0
profile.home.get	response	/components/*/state	component readiness projection	分开组件ready/loading/empty/error/disabled与业务数据状态；不是task.state	blocked-dto
profile.onboarding.apply	response	/data/state	onboarding_sessions.state	向导完成不代表档案全部配置就绪	candidate
profile.profiles.list	response	/items/*/id	study_profiles.id	档案ID，时间规则版本独立	candidate
profile.subjects.list	response	/items/*/id	study_subjects.id	个人科目ID，不是公共考试单元	candidate
profile.vision.list	response	/items/*/id	vision_boards.id	愿景板ID，图像版本及授权另字段	candidate
profile.milestones.list	response	/items/*/id	personal_milestones.id or typed catalog_event ref	若混合个人/公共节点须kind+id；不能把公共节点当私人对象	blocked-dto
operations.data.requests	response	/items/*/id	data_requests.id	请求聚合ID，逐项处理另列表	candidate
operations.data.requests	response	/items/*/state	data_requests.state	总状态按各域回执，不取任意单项	candidate
operations.data.export	response	/data/state	data_requests.state	受理非导出完成，成品独立	candidate
operations.data.import_preview	response	/data/state	import_previews.state	预览状态，不表示导入完成或文件ready	candidate
operations.data.import_confirm	response	/data/state	data_requests.state	执行受理/部分/完成与预览消费独立	candidate
operations.data.delete	response	/data/state	data_requests.state	权威撤权及逐域回执；不能伪造全部删除	candidate
attachment.upload.create	response	/state	upload_intents.state	签发上传意图，不等于文件ready	candidate
attachment.upload.complete	response	/data/state	objects.state	仅隔离/扫描等实际状态；上传意图完成、作业状态独立	candidate
sync.batch.push	response	/data/results/*/state	command_receipts.result_state or per-operation adjudication projection	逐操作applied/conflict/rejected/pending等需注册；不能用sync stream状态	blocked-dto
realtime.ticket.create	request	/topics/*/id	registered topic kind→authoritative object ref	根据topic kind查run/room等真实领域对象；topic ID不是授权凭证，F0票据	blocked-registry
planning.plans.list	response	/items/*/id	plans.id	计划稳定ID，里程碑不代替	candidate
planning.tasks.list	response	/items/*/id	tasks.id	任务稳定ID，不是事件ID	candidate
focus.session.finish	response	/data/state	focus_sessions.phase	候选/裁决/主权分别review_state/authority_state；不能以closed表示已结算	blocked-dto
focus.current.get	response	/session/id	focus_sessions.id	会话ID，租约/fence独立	candidate
focus.history.list	response	/items/*/id	focus_sessions.id or typed legacy/fact ref	历史可能含legacy估时；需kind和事实版本引用，不合并不同实体	blocked-dto
focus.candidate.submit	response	/data/state	focus_candidates.status	提交候选非正式接受	candidate
focus.conflict.resolve	request	/related_revisions/*/id	typed conflict/candidate/fact ref	要求kind+id+revision，M03关系/当前有效事实全量核验	blocked-dto
focus.conflict.resolve	response	/data/state	focus_conflicts.status	裁决状态与新事实review_state分离	candidate
review.mistakes.list	response	/items/*/id	mistake_entries.id	错题条目而非原题或标签	candidate
review.queue.get	response	/items/*/state	review_occurrences.state + review_cycles.state	队列同时展示轮次和暂停；必须拆occurrence_state/cycle_state	blocked-dto
review.occurrence.settle	response	/data/state	review_occurrences.state	本轮settled，cycle下一轮是否完成另列	candidate
exam.attempt.start	response	/data/state	exam_attempts.state	固定卷版本，不能由卷发布状态推断	candidate
exam.attempt.get	response	/attempt/id	exam_attempts.id	尝试ID，交卷/评分独立	candidate
exam.attempt.get	response	/attempt/state	exam_attempts.state	评分状态、未知成绩另列	candidate
exam.score.revise	response	/data/state	exam_score_versions.state	评分版本状态不等于考试尝试状态；另返attempt_state必要时	candidate
material.library.list	response	/items/*/id	materials.id	资料根ID，文件版本/文件夹独立	candidate
material.library.list	response	/items/*/state	materials.state	资料根状态、内容扫描/版本ready另列	candidate
material.cards.list	response	/items/*/id	cloze_cards.id	卡ID与卡版本分开	candidate
analytics.drilldown	response	/items/*/id	metric_fact_links.id or typed source fact ref	明确evidence_link_id与source_domain/ref/revision；不得把link当事实	blocked-dto
ai.models.list	response	/items/*/id	ai_model_versions.id	用于固定模型选择版本；model_id稳定根另列，核对DTO	candidate
ai.messages.list	response	/items/*/id	ai_messages.id	分支内消息ID，当前授权	candidate
ai.messages.list	response	/items/*/state	ai_messages.state	消息状态与run/branch/结算独立	candidate
ai.messages.list	response	/items/*/blocks/*/citation/id	registered citation.kind→authorized version/ref	模型不能凭任意引用ID取得数据；需kind/revision/locator	blocked-registry
ai.context.authorize	request	/refs/*/id	registered context kind→domain object ID	M05用途+字段+当前归属；引用不直接等于外发同意	blocked-M05
ai.run.start	response	/data/state	ai_runs.state	run受理/排队，预约与账本状态独立	candidate
ai.run.get	response	/run/id	ai_runs.id	同principal及分支	candidate
ai.run.get	response	/run/state	ai_runs.state	billing_state独立，EOF非成功	candidate
ai.run.cancel	response	/data/state	ai_runs.state	取消请求非实际终态	candidate
ai.run.budget.extend	response	/data/state	reservation_authorization outcome projection	授权记录没有state；区分accepted/rejected/unknown及run_state，不能虚构列	blocked-dto
ai.proposal.get	response	/proposal/id	ai_proposals.id	当前version_id另列	candidate
commerce.wallet.buckets	response	/items/*/id	wallet_buckets.id	scope_version_id独立，不混通用和本地	candidate
commerce.wallet.ledger	response	/items/*/id	wallet_ledger.id	不可变账本行ID，桶引用另列	candidate
commerce.subscription.get	response	/items/*/id	subscriptions.id	term ID另列；当前已付期限独立	candidate
commerce.subscription.get	response	/items/*/state	subscriptions.state	term状态与renewal mode独立	candidate
commerce.subscription.cycles	response	/items/*/id	cycle_grants.id	月发额资格事实，关联bucket另列	candidate
commerce.subscription.cycles	response	/items/*/state	cycle_grants.state	发额事实状态与余额桶到期不同	candidate
commerce.order.get	response	/order/id	purchase_orders.id	原订单，真实交易及履约独立	candidate
commerce.order.get	response	/order/state	purchase_orders.state	支付与履约状态独立显示	candidate
commerce.payment.start	response	/data/state	payment_attempts.state	渠道提交/未知，不把订单paid	blocked-payment
commerce.payment.check	response	/data/state	payment_attempts.state + verified transaction	明确payment_state/order_state；核验渠道返回，不信客户端	blocked-dto
commerce.refund.confirm	response	/data/state	refund_requests.state	实际冻结/请求受理，非渠道提交	blocked-payment
commerce.refund.get	response	/state	refund_requests.state	渠道尝试状态另列	blocked-payment
commerce.code.redeem	response	/data/state	commercial_redemptions.state	领取记录，不是兑换码库存或活动状态	candidate
social.rooms.list	response	/items/*/id	rooms.id	房间ID与成员ID独立	candidate
social.rooms.list	response	/items/*/state	rooms.state + room_memberships.state	房间生命周期/本人准入状态分别返回；不可混用	blocked-dto
social.room.join	response	/data/state	join outcome projection	申请requested与正式membership.active为不同聚合；建议kind+request_id/membership_id互斥	blocked-dto
social.room.join_review	response	/data/state	room_join_requests.state	审批状态与真实成员激活独立	candidate
social.room.leave	response	/data/state	room_memberships.state	退出位置与成员、个人计时不同	candidate
social.messages.list	response	/items/*/id	social_messages.id	thread及授权另列	candidate
social.messages.list	response	/items/*/state	social_messages.state	消息与会话/成员状态独立	candidate
content.feed.list	response	/items/*/id	publications.id	固定已发布version及授权，非任意草稿	candidate
content.feed.list	response	/items/*/state	publications.state + published version authorization	必须按当前发布指针/撤权过滤，不以最新草稿覆盖旧已发布版	blocked-dto
content.publication.create	response	/data/state	publications.state	草稿创建，version另字段	candidate
content.publication.submit	response	/data/state	publication_versions.state	本版本提交审核，旧发布版本不被覆盖	candidate
content.publication.withdraw	response	/data/state	publications.state	真实撤权与发布指针失效，旧缓存不作为授权	candidate
incentive.challenges.list	response	/items/*/id	challenge_versions.id	固定规则版本，participant另列	candidate
incentive.challenges.list	response	/items/*/state	challenge_versions.state + challenge_participants.state	活动阶段与本人参与状态必须拆开	blocked-dto
incentive.challenge.join	response	/data/state	challenge_participants.state	自愿加入，非活动全局状态	candidate
incentive.reward.redeem	response	/data/state	reward_redemptions.state	库存、履约、星光账本独立	candidate
operations.overview.get	response	/items/*/state	typed observation/work item/projection/reconciliation status	工作区卡必须类型化，未知非健康；禁止通用state混合	blocked-dto
catalog.import.create	response	/data/state	catalog_import_jobs.state	导入任务受理；附件扫描状态另列	candidate
content.publication.review	response	/data/state	moderation_decisions.result + publication_versions.state	审核决策结果与版本状态、是否真正发布分开	blocked-dto
content.paper.approve	response	/data/state	paper_publication_approvals.state	真实授权审批，不代表公开	candidate
operations.config.list	response	/items/*/id	config_definitions.id	定义ID，版本及作用域另列	candidate
operations.release.validate	response	/data/state	release_bundles.state	ready依赖全部真实readiness，非单域通过	blocked-M13
operations.release.publish	response	/data/state	release_bundles.state	scheduled/publishing/published按真实指针，不伪完成	blocked-M13
operations.studio.pages	response	/items/*/id	page_registry.id	页面ID，组件ID独立	candidate
ai.owner.run.start	response	/data/state	ai_runs.state	Owner独立run，不用户预约	candidate
ai.owner.run.get	response	/run/id	ai_runs.id	Owner principal及受众	candidate
ai.owner.run.get	response	/run/state	ai_runs.state	Owner成本结算独立	candidate
ai.owner.run.cancel	response	/data/state	ai_runs.state	取消请求非终态	candidate
commerce.owner.orders.list	response	/items/*/id	purchase_orders.id	订单，授权下钻交易/履约另字段	candidate
commerce.owner.orders.list	response	/items/*/state	purchase_orders.state	核验、履约、退款状态分别展示	candidate
commerce.owner.refund.review	response	/data/state	refund_requests.state	审核/冻结/渠道阶段分离	blocked-payment
operations.jobs.list	query	/state	background_jobs.state	过滤作业而非attempt；枚举随注册状态机	candidate
operations.jobs.list	response	/items/*/id	background_jobs.id	作业ID，尝试ID独立	candidate
operations.jobs.list	response	/items/*/state	background_jobs.state	当前worker/attempt状态另列，unknown先核对	candidate
operations.job.retry	response	/data/state	background_jobs.state	只调度重试，不能宣称成功	candidate
operations.restore.drill	response	/data/state	restore_drills.state	真实演练，不因备份存在认为恢复成功	candidate
realtime.owner.ticket	request	/topics/*/id	registered Owner topic kind→authorized object ID	独立audience和scope，不能用role_grants.id当所有主题；票据关闭	blocked-registry
```
