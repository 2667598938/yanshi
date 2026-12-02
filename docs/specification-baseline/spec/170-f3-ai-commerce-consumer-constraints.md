# 170 AI与商业事件消费约束
沿用97种事件、144条关系。本轮核对29条，独立业务效果与投影不混用；传输唯一(consumer_key,event_id)之外必须有真实业务键。实际表/约束、Worker及并发测试未完成。

| 事件 | 消费者 | 权威候选约束 |
|---|---|---|
| AiRunReserved | ai.dispatch_scheduler | 锁定run、当前epoch与持久attempt；唯一(run_id,attempt_no)；用户必须已预约，Owner独立成本许可；同一run不因QuotaReserved重复调度 |
| AiCancellationRequested | ai.cancel_dispatch | 锁run与attempt；取消意图稳定slot，外部unknown查证；不据取消请求释放有效预约 |
| AiProposalConfirmed | ai.proposal_executor | 唯一(confirmation_id,group_key)，重验当前权限及目标版本，真实领域回执后提交；重复事件不再次执行 |
| AiProposalApplied | ai.proposal_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| QuotaReserved | commerce.wallet_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| AiRunSettled | ai.billing_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| AiRunSettled | commerce.cost_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| OrderCreated | commerce.order_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| PaymentVerified | commerce.fulfillment_worker | 先读真实payment及order，订单级唯一benefit/非空cycle slot；第二笔付款走异常，不产生第二份履约 |
| PaymentVerified | commerce.reconciliation | 按真实subject_kind/ref及case_kind登记，重复证据更新现有开放case；关闭后新异常的代际策略待审 |
| OrderFulfilled | commerce.entitlement_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| OrderFulfilled | notification.order | 仅真实已确认状态触发通知；按账户/用途/稳定事实及合法transition版本唯一；不由送达回调反向再发 |
| CycleQuotaGranted | commerce.wallet_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| CycleQuotaGranted | notification.quota | 仅真实已确认状态触发通知；按账户/用途/稳定事实及合法transition版本唯一；不由送达回调反向再发 |
| RefundSubmitted | commerce.refund_reconciler | 同退款attempt的持久核对作业；真实查询决定终态，重复事件不生成新退款 |
| RefundSubmitted | commerce.refund_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| RefundResolved | commerce.reconciliation | 按真实subject_kind/ref及case_kind登记，重复证据更新现有开放case；关闭后新异常的代际策略待审 |
| RefundResolved | notification.refund | 仅真实已确认状态触发通知；按账户/用途/稳定事实及合法transition版本唯一；不由送达回调反向再发 |
| CampaignActivated | commerce.offer_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| CampaignActivated | operations.campaign_monitor | campaign版本、注册规则与时间窗口；监控不自动改费率或余额 |
| AiAttemptDispatched | ai.run_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| AiAttemptDispatched | commerce.cost_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| AiOwnerRunAccepted | ai.dispatch_scheduler | 锁定run、当前epoch与持久attempt；唯一(run_id,attempt_no)；用户必须已预约，Owner独立成本许可；同一run不因QuotaReserved重复调度 |
| RefundIntentRecorded | commerce.refund_dispatcher | 真实冻结后持久化唯一(refund_id,request_key)；渠道unknown保留冻结，禁止生成新的request key绕过 |
| RefundIntentRecorded | commerce.wallet_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| RefundDispatchUnknown | commerce.refund_reconciler | 同退款attempt的持久核对作业；真实查询决定终态，重复事件不生成新退款 |
| AiConversationCreated | ai.conversation_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| AiContextGranted | ai.context_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
| AiMemorySaved | ai.memory_projection | 只按当前权威根/版本刷新受权投影；generation与root唯一，旧事件不得倒退；缺具体投影表或键保留阻断，不执行扣款或履约 |
