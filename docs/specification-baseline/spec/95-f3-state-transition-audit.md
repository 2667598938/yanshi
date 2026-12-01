# F3-B 42组状态机追踪及事件产生点审计（v2.7.4候选）
输入fe02e8a8afb82e434f96f99d71dfa12b0568e84a；65/66原状态及56命令保留，按实际领域入口及内部职责定位，以下为聚合级初审，不是逐转换全覆盖。具体命令权限、版本、事务、失败及测试仍需逐条冻结。
| ID | 聚合及原状态路径 | F1命令→事件 | 入口/内部职责候选 | 不变量 | 待细化 |
|---|---|---|---|---|---|
| SM01 | identity.registration：draft→verified→confirmed→created；expired/rejected | identity.registration.confirm→AccountCreated | identity.registration.intent / confirm | 注册意图→本人确认→建号原子 | 拒绝/过期、重放；F0 |
| SM02 | identity.challenge：issued→verified→consumed；expired/locked/revoked | 待专门命令 | identity.challenge.issue / verify | 发送非核验，核验非消费 | 次数/锁定/期限、用途票据；F0 |
| SM03 | identity.binding：pending→active→restricted/unlinked；换绑事务 | identity.binding.replace→IdentityBindingChanged | identity.binding.add / replace / unlink | 同主体新证明与保留方式 | 受限、最后方式竞态；F0 |
| SM04 | identity.session：active→revoked/expired | identity.session.revoke→SessionRevoked | identity.session.revoke | 会话撤销与epoch | 过期、refresh重放；F0 |
| SM05 | identity.recovery：created→delivery_pending→awaiting_proof→verified→reset_completed；manual_review/expired/revoked/failed | identity.recovery.complete→AccountRecovered | identity.recovery.initiate / complete | 本人证明及设密 | 无渠道独审、送达及失败；F0 |
| SM06 | identity.account_deletion：requested→verified→restricted→erasing→completed；canceled/blocked | identity.deletion.request→AccountDeletionRequested | identity.deletion.request | 先撤权再逐域处理 | 取消及合法保留 |
| SM07 | profile.onboarding：not_started→in_progress→deferred/completed；deferred→in_progress | profile.onboarding.apply→OnboardingApplied | profile.onboarding.apply | 显式采纳 | 跳过/恢复/重新配置 |
| SM08 | profile.study_profile：draft→active→archived；显式切换 | profile.target.adopt→GoalVersionAdopted；profile.preference.update→PreferenceChanged | profile.profile.create / activate | 单当前档案 | 归档、旧目标历史 |
| SM09 | catalog.release：draft→staged→validated→reviewed→published→superseded/withdrawn | catalog.release.publish→CatalogReleasePublished | catalog.import.create / release.publish | 证据审核及版本激活 | 撤回/回滚及预检 |
| SM10 | planning.task：draft→todo→in_progress↔paused→done；todo可done；活动态→canceled；done→todo重开 | planning.task.create→TaskCreated；planning.task.reschedule→TaskRescheduled；planning.task.complete→TaskCompleted；planning.task.reopen→TaskReopened | planning.task.create / edit / reschedule / complete / reopen / cancel | 原承诺不变 | 开始/暂停/归档/拆分 |
| SM11 | planning.recurring：draft→active→paused→archived | planning.series.apply→SeriesVersionApplied | planning.series.apply | 稳定原实例键 | 新建/暂停/例外/归档 |
| SM12 | focus.session：ready→running↔paused→closing→closed；discarded | focus.session.pause_resume→FocusSegmentChanged；focus.session.finish→FocusClosed | focus.session.prepare / start / pause / resume / finish | 单主、会话独立 | 丢弃/异常结束/恢复 |
| SM13 | focus.authority：leased/local_pending→lease_lost/released；接管新epoch | focus.lease.acquire→FocusLeaseGranted | focus.lease.acquire / heartbeat | 持久fence单调 | 接管与心跳竞态 |
| SM14 | focus.review：pending→accepted/conflict/rejected；accepted→voided或新修订 | focus.conflict.resolve→FocusFactRevised | focus.candidate.submit / conflict.resolve | 候选非权威 | 补录/修订/删除/资格冲正 |
| SM15 | review.schedule：active↔paused→archived；重加入新版本 | review.entry.capture→MistakeCaptured | review.cycle.enroll | 唯一活动周期 | 暂停/恢复/自定义/归档 |
| SM16 | review.occurrence：scheduled→due→settled；延期/跳过/取消按策略 | review.occurrence.settle→ReviewSettled | review.occurrence.defer / settle / attempt.free | 唯一正式结算 | 离线候选/跳过/取消 |
| SM17 | exam.attempt：draft→in_progress→submitted→grading_pending→finalized；abandoned/expired_pending/voided | exam.attempt.start→ExamStarted；exam.answer.save→ExamAnswerSaved；exam.attempt.submit→ExamSubmitted；exam.score.revise→ExamScoreRevised | exam.attempt.start / answer.save / attempt.submit / score.revise | 固定卷、epoch、截止、封存 | 接管、离线候选、评分确认/作废 |
| SM18 | attachment.object：requested→quarantined→ready/rejected→retired | material.attachment.complete→AttachmentReady | attachment.upload.create / complete | 完成上传非ready | 实际扫描、失败、回收、撤权 |
| SM19 | material.card：draft→active↔paused→archived | material.card.publish→CardVersionCreated | material.card.publish | 手工或草稿确认 | 编辑、暂停、归档 |
| SM20 | analytics.projection：building→validated→active→stale/superseded；failed | analytics.projection.activate→ProjectionActivated | internal analytics.projection.activate | 验证后激活 | 重建、失败、generation水位 |
| SM21 | ai.run：created→authorized→reserved→queued→running→succeeded/failed/canceled/interrupted；interrupted→reconciling→终态 | ai.run.start→AiRunReserved；ai.run.cancel→AiCancellationRequested | ai.run.start / cancel；Owner独立路径 | 用户预约、Owner不预约用户钱包 | 中断、核对、终态/结算分离 |
| SM22 | ai.attempt：prepared→dispatching→accepted/unknown→streaming→completed/failed/canceled/unknown | 待专门命令 | internal ai.attempt.dispatch | 持久意图才dispatch | unknown先查，取消不假完成 |
| SM23 | ai.proposal：draft→ready→confirmed→executing→applied/partial/conflict/failed；expired/rejected/canceled | ai.proposal.confirm→AiProposalConfirmed；ai.proposal.execute→AiProposalApplied | ai.proposal.confirm；internal execute | hash、版本、当前权限 | 取消、逐组回执、受控撤销 |
| SM24 | commerce.settlement：not_required/reserved→settlement_pending→settled/released；disputed独立争议 | commerce.usage.reserve→QuotaReserved；commerce.usage.settle→AiRunSettled | internal commerce.usage.reserve / settle | 逐桶守恒、唯一结算 | 无交付释放、部分交付、争议 |
| SM25 | social.friend_request：pending→accepted/rejected/canceled/expired | social.friend.accept→FriendshipCreated | social.friend.request / accept | 接收者确认 | 拒绝/撤回/解除/拉黑 |
| SM26 | social.room_membership：requested/invited→active→left/kicked/revoked | social.room.join→RoomMemberJoined | social.room.join / join_review / leave | 申请与正式成员分离 | 邀请、踢出、解散 |
| SM27 | social.position：none→entered→exited/stale；切换新epoch | social.position.enter→RoomPositionChanged | social.position.enter / exit | 单位置epoch | 心跳与连接、席位独立 |
| SM28 | social.share_grant：active→revoked/expired | social.share.revoke→ShareRevoked | social.share.create / revoke | 当前字段与历史权限 | 自动过期及撤权竞态 |
| SM29 | content.publication：draft→submitted→approved/rejected→published→withdrawn/removed | content.publication.review→ContentReviewDecided | content.publication.create / submit / review / withdraw | 审核与发布独立 | 发布事件、撤回、申诉 |
| SM30 | incentive.challenge：draft→scheduled→active→settling→completed/canceled | incentive.award.grant→StarsGranted | incentive.challenge.join | 版本及自愿参与 | 退出、资格、终态 |
| SM31 | incentive.redemption：quoted→reserved→fulfilled/released；disputed | incentive.award.reverse→StarsReversed | incentive.reward.redeem | 预占、库存及非负 | 履约/释放/争议 |
| SM32 | habit.occurrence：planned→checked/skipped/on_leave；revision修订 | habit.occurrence.check→HabitChecked | habit.occurrence.check | 自报非时间事实 | 请假/跳过/修订 |
| SM33 | commerce.subscription：trialing/active→expired/refunded；续费意向独立 | commerce.order.fulfill→OrderFulfilled；commerce.subscription.grant_cycle→CycleQuotaGranted | commerce.subscription.get；internal grant_cycle | 公历月、稳定slot | 续费、到期、旧承诺 |
| SM34 | commerce.order：created→pending_payment→paid→fulfillment_pending→fulfilled；closed/failed；paid_after_close | commerce.order.create→OrderCreated | commerce.order.create；internal order.fulfill | 真实付款与唯一履约分离 | 关闭/迟到付款 |
| SM35 | commerce.payment_attempt：prepared→dispatched→pending/unknown→verified/failed | commerce.payment.verify→PaymentVerified | commerce.payment.start / check；internal verify | 真实provider证据 | unknown、重试及回调 |
| SM36 | commerce.refund：requested→reviewed→frozen→submitted→processing/unknown→succeeded/failed | commerce.refund.confirm→RefundSubmitted；commerce.refund.reconcile→RefundResolved | commerce.refund.quote / confirm / owner review；internal reconcile | 试算非冻结，冻结非提交 | 真实提交与退款失败释放 |
| SM37 | commerce.campaign：draft→scheduled→active↔paused→ended→archived | commerce.campaign.activate→CampaignActivated | commerce.owner.campaign.activate | 活动版本及预算 | 暂停/结束、耗尽新报价 |
| SM38 | operations.release：draft→validating→ready→approved→scheduled/publishing→published/superseded；failed | operations.release.publish→ReleaseActivated；operations.release.rollback→ReleaseRolledBack | operations.release.create / validate / approve / publish / rollback | 依赖激活及不可变版本 | 定时/灰度、基线变化 |
| SM39 | operations.work_item：open→assigned→processing→awaiting_review/external→resolved/failed/canceled | operations.work_item.resolve→WorkItemResolved | operations.work_item.resolve | 工单非业务事实 | 分派/等待/失败 |
| SM40 | operations.job：queued→running→retry_wait→running→succeeded/failed/dead_letter/unknown | operations.job.retry→JobRetryScheduled | operations.job.retry | unknown先查 | 执行、死信、重试安全 |
| SM41 | operations.data_request：requested→verified→processing→completed/partial/blocked | operations.data.export→DataExportRequested；operations.data.import_confirm→DataImportResolved；operations.data.delete→DataDeletionRequested | operations.data.export / import_confirm / delete | 本人权利、逐域回执 | 快照/恢复/墓碑 |
| SM42 | notification.delivery：queued→dispatching→sent/failed/unknown；retry_wait | notification.deliver→NotificationDeliveryChanged | internal notification.deliver | 站内可见非外部送达 | 失败/unknown/重试 |
## 高风险事件纠偏
原F1的RefundSubmitted、RoomMemberJoined、ContentReviewDecided必须以真实状态发生为准，不能把接到HTTP请求等同于事实。新增4个事件候选：
| 事件 | 权威域 | 产生条件 |
|---|---|---|
| RefundIntentRecorded | commerce | 确认并实际完成冻结后；不代表已向渠道提交 |
| RefundDispatchUnknown | commerce | 渠道提交结果未知，保持冻结并核对 |
| RoomJoinRequested | social | 申请已持久化而非已入房 |
| PublicationPublished | content | 实际发布指针成功激活，不是审核通过 |
RefundSubmitted只在可核验渠道提交事实发生后产生，不由confirm直接发；RefundDispatchUnknown不等于成功或失败。RoomMemberJoined仅成员实际激活；申请和审批拒绝不是入房。PublicationPublished仅真实发布；撤回及授权核验独立。Owner run不产生用户QuotaReserved；AttachmentReady仅实际扫描成功。所有新事件候选仍未运行测试。
