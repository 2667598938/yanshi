# F1 业务命令及事件字典候选
56个核心命令族及56个对应事件名；不是最终完整OpenAPI，不宣称覆盖全部154项的原子需求。命令名稳定候选，HTTP路径F3归并。每行事件只由权威事务或经核实的外部结果产生，不由客户端或AI文本伪造。
## 通用命令合同
command_id、operation_id、actor（server injected）、audience、scope、aggregate_ref、expected_revision、idempotency_key、canonical_payload_hash、policy_versions、trace_id、requested_at。服务端返回 applied/replayed/conflict/rejected/retryable/unknown + receipt_id、new_revision、event_ids、逐组结果。未成功不得宣称已写；同主体/命令族/幂等键同hash复用结果，不同hash 409候选；回执查询重新授权。批次原子组明确，部分成功逐组记录；外部未知不盲重试。读查询无隐藏写操作或AI收费。
| 命令ID | 权威域 | actor | 状态机 | 事件 | 事务边界 | 核心守卫 |
|---|---|---|---|---|---|---|
| identity.registration.confirm | identity | 本人/已验证注册意图 | SM01/02 | AccountCreated | 账户+身份+同意+receipt/outbox | proof/terms/policy/unique |
| identity.binding.replace | identity | 本人+step-up | SM03 | IdentityBindingChanged | 同一账户有效方式集合 | 旧/新证明与唯一归属 |
| identity.session.revoke | identity | 本人/受权安全命令 | SM04 | SessionRevoked | session+epoch | 授权及会话范围 |
| identity.recovery.complete | identity | 目标本人+有效恢复凭证 | SM05 | AccountRecovered | 消费凭证+更新凭据+撤会话 | 独审门/一次性 |
| identity.deletion.request | identity | 本人+step-up | SM06 | AccountDeletionRequested | 申请+权限epoch | 本人范围 |
| profile.onboarding.apply | profile | 本人 | SM07/08 | OnboardingApplied | 草稿版本+档案+引用 | 显式确认 |
| profile.target.adopt | profile | 本人 | SM08 | GoalVersionAdopted | 目标快照+revision | 目录版本/确认 |
| profile.preference.update | profile | 本人 | SM08独立偏好 | PreferenceChanged | scope/key+revision | 白名单/字段CAS |
| catalog.release.publish | catalog | 授权Owner | SM09 | CatalogReleasePublished | 发布指针+outbox | 证据及release hash |
| planning.task.create | planning | 本人/已确认AI草稿 | SM10 | TaskCreated | 任务+事件 | owner/合法字段 |
| planning.task.reschedule | planning | 本人/已确认AI草稿 | SM10 | TaskRescheduled | 任务+历史 | 原定日/截止独立 |
| planning.task.complete | planning | 本人/已确认批量 | SM10 | TaskCompleted | 状态+事件 | 验收/版本 |
| planning.task.reopen | planning | 本人 | SM10 | TaskReopened | 状态+事件 | 保留完成历史 |
| planning.series.apply | planning | 本人/已确认草稿 | SM11 | SeriesVersionApplied | 系列+实例唯一键 | 例外/未开始范围 |
| focus.lease.acquire | focus | 本人设备 | SM13 | FocusLeaseGranted | 主权+epoch | 单主/fence |
| focus.session.pause_resume | focus | 当前主设备 | SM12/13 | FocusSegmentChanged | 区间+revision | fence |
| focus.session.finish | focus | 当前主设备/本地候选 | SM12/14 | FocusClosed | 事实+释放租约+回执 | 旧fence不权威 |
| focus.conflict.resolve | focus | 本人受控裁决 | SM14 | FocusFactRevised | revision+区间 | 来源不升级 |
| review.entry.capture | review | 本人/确认草稿 | SM15 | MistakeCaptured | 原题引用+条目 | 附件ready/owner |
| review.occurrence.settle | review | 本人 | SM16 | ReviewSettled | 唯一接受结果+下轮 | 到期/版本/冲突 |
| exam.attempt.start | exam | 本人 | SM17 | ExamStarted | 卷快照+deadline | 模式及单主 |
| exam.answer.save | exam | 主写设备 | SM17 | ExamAnswerSaved | 答卷版本 | deadline/epoch |
| exam.attempt.submit | exam | 本人/到时服务 | SM17 | ExamSubmitted | 封存答案+回执 | 幂等/超时 |
| exam.score.revise | exam | 本人确认 | SM17 | ExamScoreRevised | 评分修订事件 | 不改已交卷答案 |
| material.attachment.complete | attachment | 本人 | SM18 | AttachmentReady | 扫描及引用状态 | 真实格式/授权 |
| material.card.publish | material | 本人/确认草稿 | SM19 | CardVersionCreated | 卡片版本 | 原文/多空 |
| analytics.projection.activate | analytics | 受权worker | SM20 | ProjectionActivated | 水位+generation指针 | 校验完整性 |
| ai.run.start | ai | 本人/独立Owner | SM21/24 | AiRunReserved | run+预算预约+outbox | 授权报价/范围可行 |
| ai.run.cancel | ai | run主体 | SM21/22 | AiCancellationRequested | 取消标记+epoch | 不假称外部已终止 |
| ai.proposal.confirm | ai | 本人或授权Owner | SM23 | AiProposalConfirmed | 最终集合hash+确认记录 | 权限/版本/MFA |
| ai.proposal.execute | ai→目标域 | 已确认服务编排 | SM23 | AiProposalApplied | 领域命令+各组receipt | 复核授权、禁止直接写表 |
| commerce.usage.reserve | commerce | 受权AI编排 | SM24 | QuotaReserved | wallet/buckets/reservation | 范围化最大预算 |
| commerce.usage.settle | commerce | 受权worker | SM24 | AiRunSettled | 计量/扣减/释放/收据 | 唯一结算及真实交付 |
| social.friend.accept | social | 申请接收人 | SM25 | FriendshipCreated | 关系+申请状态 | block复核 |
| social.room.join | social | 本人/审批主体 | SM26 | RoomMemberJoined | 成员/容量 | 资格和邀请 |
| social.position.enter | social | 本人 | SM27 | RoomPositionChanged | 位置epoch+区间 | 在线席位 |
| social.share.revoke | social | 授权主体 | SM28 | ShareRevoked | 权限epoch+outbox | 即时拒新读取 |
| content.publication.review | content | 授权审核者 | SM29 | ContentReviewDecided | 审核/版本 | 不得改原作者内容 |
| incentive.award.grant | incentive | 受权事件消费者 | SM30/31 | StarsGranted | 资格+预算+账本 | 唯一source+规则族 |
| incentive.award.reverse | incentive | 授权裁决 | SM31 | StarsReversed | 反向事件/待处理 | 非负，不动AI钱包 |
| habit.occurrence.check | habit | 本人 | SM32 | HabitChecked | 实例+事件 | 不产生时长 |
| commerce.order.create | commerce | 本人 | SM34 | OrderCreated | 锁定报价+订单 | 已售权益/就绪 |
| commerce.payment.verify | commerce | 渠道adapter/worker | SM35 | PaymentVerified | inbox+txn+outbox | 签名/查单/金额 |
| commerce.order.fulfill | commerce | 授权worker | SM33/34 | OrderFulfilled | 权益/桶+唯一履约 | 真实付款 |
| commerce.subscription.grant_cycle | commerce | 授权worker | SM33 | CycleQuotaGranted | 服务月唯一授予 | scope/承诺 |
| commerce.refund.confirm | commerce | 本人/授权财务 | SM36 | RefundSubmitted | 冻结+退款意图 | 原订单/MFA/条款 |
| commerce.refund.reconcile | commerce | 授权渠道worker | SM36 | RefundResolved | 真实状态+冲正或释放 | 不重复退款 |
| commerce.campaign.activate | commerce | 授权Owner | SM37 | CampaignActivated | 版本+预算门 | 依赖有效 |
| operations.release.publish | operations | 授权Owner | SM38 | ReleaseActivated | manifest+审计/outbox | hash/基线/依赖 |
| operations.release.rollback | operations | 授权Owner | SM38 | ReleaseRolledBack | 新兼容版本 | 不回滚事实 |
| operations.work_item.resolve | operations | 受权处理人 | SM39 | WorkItemResolved | 工单+引用回执 | 真实域状态 |
| operations.job.retry | operations | 授权Owner/worker | SM40 | JobRetryScheduled | 新epoch+intent | 未知先查 |
| operations.data.export | operations | 本人 | SM41 | DataExportRequested | job+scope | 重新鉴权 |
| operations.data.import_confirm | operations→各域 | 本人 | SM41 | DataImportResolved | 每原子组receipt | dry-run hash/墓碑 |
| operations.data.delete | operations→各域 | 本人+step-up | SM41 | DataDeletionRequested | 撤权及分域任务 | 法定留存单独 |
| notification.deliver | notification | 授权worker | SM42 | NotificationDeliveryChanged | 渠道attempt+receipt | 不重复投递 |
## 事件通用envelope
event_id、event_type、schema_version、producer_domain、aggregate_id/type/revision、actor_ref（最小化）、owner_scope_ref、occurred_at/effective_at/ingested_at UTC、correlation_id/causation_id、command_receipt_id、policy_version_refs、payload（仅允许字段）。事件不含OTP、密码、恢复凭证、私聊正文、完整提示词、供应商密钥或支付敏感凭据。生产者与业务事实同事务写outbox；至少一次投递；消费者以consumer_id+event_id唯一inbox/事务效果；按aggregate_revision防旧事件覆盖，缺口拉源/补齐，跨聚合不假设全局顺序。同步游标另需按提交可见顺序生成，不能直接以分配序列号当提交水位。schema演进加可选字段/版本转换，不兼容消费者先升级；未知类型隔离且告警，不忽略安全撤权。
## 关键事件订阅及最小payload候选
| 事件 | 消费者 | 业务效果 | 最小字段 |
|---|---|---|---|
| AccountCreated | commerce,profile | 注册礼包唯一资格；不默认创建虚假档案 | account_id,registration_policy_version |
| FocusClosed | analytics,incentive | 按有效区间与资格投影 | session_id,revision,source,rule_version |
| FocusFactRevised | analytics,incentive | 受影响日期重算，奖励资格复核 | session_id,revision,change_kind |
| ReviewSettled | analytics,incentive | 正式occurrence唯一计数 | occurrence_id,revision,result_ref |
| ShareRevoked | social,attachment,analytics,ai | 撤权门立即执行，异步清理不是权限门 | grant_id,permission_epoch,scope_ref |
| AiRunSettled | ai,analytics,operations | 显示收据/成本，不再扣减 | run_id,receipt_id,billing_state |
| PaymentVerified | commerce | 仅触发一次履约；非浏览器事实 | order_id,transaction_ref,amount_minor,currency |
| OrderFulfilled | commerce,notification | 更新权益投影与通知 | order_id,fulfillment_id,benefit_refs |
| CatalogReleasePublished | profile,analytics,notification | 提示采纳，不替用户改目标 | release_id,changed_refs |
| ReleaseActivated | 各注册域,studio | 失效通知；消费时重验有效指针 | release_id,manifest_hash,dependency_versions |
| DataDeletionRequested | identity,social,material,review,planning,focus,exam,analytics,ai,attachment | 先阻断相关访问再分域删除 | request_id,scope_ref,permission_epoch |
其余事件至少携带聚合引用/版本/变更类型与回执，具体payload逐事件在F3 schema冻结，不把任意JSON作为合同。AiProposalConfirmed不代表领域写成功；只有目标域回执支持展示已执行。PaymentVerified不代表履约；OrderFulfilled不代表财务日终对账。通知/统计/星光失败不回滚已确认源事实。读取投影必须显示水位与未知；撤销权限不依赖消费者及时性。
## v2.7.4 事件边界勘误
commerce.refund.confirm仅在真实冻结后产生RefundIntentRecorded，RefundSubmitted由渠道提交事实产生；social.room.join申请只产生RoomJoinRequested，激活后才RoomMemberJoined；content.publication.review仅ContentReviewDecided，实际发布产生PublicationPublished。历史表事件示例不得作为提前发事件依据。详95。
