# F3-D 80事件消费者协议及验收
见[逐事件登记](100-f3-event-consumers.tsv)，与远程80个候选事件对应；消费者键为候选名称，不是已注册运行服务。保持现有F1/F2所有权，不新增微服务。每行生产条件、消费职责、顺序及补偿须经领域评审后冻结。

## 通用执行规则
生产者只在真实事实与命令回执同一数据库事务内写Outbox。事件按event_id唯一，同聚合revision可多事件；排序需要稳定事件序号/提交水位，当前F2序号未完整落实则不假设任意全序。至少一次投递；消费者本地效果和Inbox(consumer_key,event_id)同事务，成功后才ACK。外部副作用采用独立持久化意图及业务唯一键、查询真实渠道结果，未知不盲重试。消费者失败不撤销源事实；投影可重建，商业事实只能领域命令补偿。未知schema隔离、告警并核对缺口，禁止无声丢弃；重放按原event_id去重，已成功项不重做。跨聚合不保证全局顺序，因果关联仅供诊断。授权撤销和删除的权威门必须同步生效，投影清理和通知不能替代授权。事件payload仅最小引用；读取时重新授权，不广播原始私人内容或凭据。

## 优先整改
- EventConsumed 是投递观测，不应递归生产业务事件；建议保留历史Schema作为非业务观测候选，正式下线其Outbox生产路径须批准，不直接删旧审计。
- AiRunReserved 作为用户run dispatch触发候选，QuotaReserved仅刷新钱包；AiOwnerRunAccepted独立触发Owner dispatch。最终同run/attempt唯一调度键；禁止双事件重复供应商请求。
- AccountDeletionRequested 和 DataDeletionRequested 可能触发同一删除流程，须统一request_id及item稳定业务键，不发两次删除。
- RefundIntentRecorded/RefundDispatchUnknown/RefundSubmitted/RefundResolved分别是冻结、未知、提交、核定终态，不能因收到命令直接发Submitted；未批准政策和真实渠道阻断。
- RoomJoinRequested非成员激活；ContentReviewDecided非发布；AttachmentReady必须真实扫描；消费者不能从较早事件推出较晚事实。
- 80事件中的aggregate_ref最小载荷仍须具体聚合语义、字段、版本及消费者输入契约；本卷不改现行JSON，不声称全事件状态机冻结。

每个事件至少有正例：真实生产条件达到后投递一次产生预期效果；反例：条件未达到不生产；重复事件不产生第二效果；乱序/缺口不覆盖新事实；失败后安全重放；删除/撤权后无权读拒绝；特殊门控按登记行。以上全部not_run，不计为已执行运行测试。
