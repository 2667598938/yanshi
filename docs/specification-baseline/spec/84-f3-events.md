# F3 事件Schema
[机器可读JSON Schema](../contracts/domain-events.schema.json)。60事件候选，其中39个明确核心payload，其余为最小聚合引用占位，必须补专门schema；不声称所有新增HTTP都已定义专门事件。
| event | producer | 来源 | payload | 状态 |
|---|---|---|---|---|
| AccountCreated | identity | identity.registration.confirm | account_id:u registration_policy_version:l | typed-core |
| IdentityBindingChanged | identity | identity.binding.replace | identity_id:u state:s | typed-core |
| SessionRevoked | identity | identity.session.revoke | session_id:u auth_epoch:l | typed-core |
| AccountRecovered | identity | identity.recovery.complete | account_id:u auth_epoch:l | typed-core |
| AccountDeletionRequested | identity | identity.deletion.request | request_id:u permission_epoch:l | typed-core |
| OnboardingApplied | profile | profile.onboarding.apply | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| GoalVersionAdopted | profile | profile.target.adopt | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| PreferenceChanged | profile | profile.preference.update | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| CatalogReleasePublished | catalog | catalog.release.publish | release_id:u changed_refs:u[] | typed-core |
| TaskCreated | planning | planning.task.create | task_id:u revision:l | typed-core |
| TaskRescheduled | planning | planning.task.reschedule | task_id:u revision:l scheduled_day:d~ original_day:d~ | typed-core |
| TaskCompleted | planning | planning.task.complete | task_id:u revision:l | typed-core |
| TaskReopened | planning | planning.task.reopen | task_id:u revision:l | typed-core |
| SeriesVersionApplied | planning | planning.series.apply | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| FocusLeaseGranted | focus | focus.lease.acquire | session_id:u fence:l expires_at:t | typed-core |
| FocusSegmentChanged | focus | focus.session.pause_resume | session_id:u revision:l phase:s | typed-core |
| FocusClosed | focus | focus.session.finish | session_id:u revision:l source_kind:s rule_version:l | typed-core |
| FocusFactRevised | focus | focus.conflict.resolve | session_id:u revision:l change_kind:s | typed-core |
| MistakeCaptured | review | review.entry.capture | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| ReviewSettled | review | review.occurrence.settle | occurrence_id:u result_ref:u revision:l | typed-core |
| ExamStarted | exam | exam.attempt.start | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| ExamAnswerSaved | exam | exam.answer.save | attempt_id:u answer_id:u answer_revision:l | typed-core |
| ExamSubmitted | exam | exam.attempt.submit | attempt_id:u submission_id:u | typed-core |
| ExamScoreRevised | exam | exam.score.revise | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| AttachmentReady | attachment | material.attachment.complete | object_id:u | typed-core |
| CardVersionCreated | material | material.card.publish | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| ProjectionActivated | analytics | analytics.projection.activate | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| AiRunReserved | ai | ai.run.start | run_id:u reservation_id:u quote_id:u | typed-core |
| AiCancellationRequested | ai | ai.run.cancel | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| AiProposalConfirmed | ai | ai.proposal.confirm | proposal_id:u confirmation_id:u version_id:u | typed-core |
| AiProposalApplied | ai | ai.proposal.execute | proposal_id:u confirmation_id:u result_state:s | typed-core |
| QuotaReserved | commerce | commerce.usage.reserve | run_id:u reservation_id:u | typed-core |
| AiRunSettled | commerce | commerce.usage.settle | run_id:u receipt_id:u billing_state:s | typed-core |
| FriendshipCreated | social | social.friend.accept | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| RoomMemberJoined | social | social.room.join | membership_id:u room_id:u | typed-core |
| RoomPositionChanged | social | social.position.enter | position_id:u room_id:u epoch:l | typed-core |
| ShareRevoked | social | social.share.revoke | grant_id:u permission_epoch:l | typed-core |
| ContentReviewDecided | content | content.publication.review | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| StarsGranted | incentive | incentive.award.grant | eligibility_id:u ledger_entry_id:u | typed-core |
| StarsReversed | incentive | incentive.award.reverse | eligibility_id:u ledger_entry_id:u | typed-core |
| HabitChecked | habit | habit.occurrence.check | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| OrderCreated | commerce | commerce.order.create | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| PaymentVerified | commerce | commerce.payment.verify | order_id:u transaction_ref:u amount_minor:l currency:s | typed-core |
| OrderFulfilled | commerce | commerce.order.fulfill | order_id:u fulfillment_id:u benefit_refs:u[] | typed-core |
| CycleQuotaGranted | commerce | commerce.subscription.grant_cycle | subscription_id:u cycle_grant_id:u cycle_start:t grant_slot_key:s | typed-core |
| RefundSubmitted | commerce | commerce.refund.confirm | refund_id:u payment_transaction_id:u | typed-core |
| RefundResolved | commerce | commerce.refund.reconcile | refund_id:u state:s | typed-core |
| CampaignActivated | commerce | commerce.campaign.activate | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| ReleaseActivated | operations | operations.release.publish | release_id:u manifest_hash:s | typed-core |
| ReleaseRolledBack | operations | operations.release.rollback | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| WorkItemResolved | operations | operations.work_item.resolve | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| JobRetryScheduled | operations | operations.job.retry | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| DataExportRequested | operations | operations.data.export | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| DataImportResolved | operations | operations.data.import_confirm | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| DataDeletionRequested | operations | operations.data.delete | request_id:u permission_epoch:l | typed-core |
| NotificationDeliveryChanged | notification | notification.deliver | delivery_id:u state:s | typed-core |
| AiAttemptDispatched | ai | ai.attempt.dispatch | attempt_id:u run_id:u | typed-core |
| DataItemErased | operations | operations.data.erase_item | request_id:u item_id:u | typed-core |
| EventConsumed | operations | operations.outbox.consume | aggregate_ref:u revision:l change_kind:s | minimal-ref-pending |
| AiOwnerRunAccepted | ai | ai.run.start owner audience | run_id:u quote_id:u | typed-core |
event_id唯一、schema_version及event_type判别、aggregate_revision及UTC occurred/effective/ingested、correlation/causation、receipt；不含私密正文、OTP、密钥、原支付报文。Outbox与事实同事务，至少一次传输；Inbox(consumer,event_id)与消费者效果同事务；同revision可有多事件，不按revision直接丢弃。单聚合顺序，缺口补齐；未知版本隔离告警，外部效果持久intent，不能承诺全局exactly-once。AccountCreated唯一礼包；FocusClosed/FactRevised统计及资格重算；ReviewSettled正式唯一；PaymentVerified→唯一履约；OrderFulfilled通知；ShareRevoked/SessionRevoked先同步阻断权限再清投影；ReleaseActivated重读active manifest；DataDeletionRequested逐域删除；AiRunSettled更新收据不再扣款。完整消费者拓扑、事件语义及保留待核。内部事件不得直接公开广播。
## v2.7.4 事件产生点修订（优先于历史F1示例）
- RefundIntentRecorded：确认并实际完成冻结后；不代表已向渠道提交
- RefundDispatchUnknown：渠道提交结果未知，保持冻结并核对
- RoomJoinRequested：申请已持久化而非已入房
- PublicationPublished：实际发布指针成功激活，不是审核通过
RefundSubmitted须由真实渠道提交证据产生；RoomMemberJoined须真实成员激活；审核通过不等于PublicationPublished。详95。统一事件集合80个候选，消费者与专门payload仍未完全闭合。
