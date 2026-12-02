# 165 AI及商业分卷101处同名字段核定
输入远程 f19df568d04da287dcc69a6975970c342a8dfb3d；来源field-audit-ai.json。101个唯一位置，FNV-1a32 e5dd1e72 与连接器重新读取结果一致。候选不是冻结；原349项不变。

{'retained': 69, 'corrected': 22, 'blocked': 4, 'derived': 6}

| 操作 | 字段 | 原列 | 权威候选 | 分类 |
|---|---|---|---|---|
| ai.models.list | response /items/*/model_key | ai_models.model_key | ai_models.model_key | retained |
| ai.models.list | response /items/*/readiness | ai_model_versions.readiness | ai_model_versions.readiness | retained |
| ai.conversation.create | request /title | ai_conversations.title | ai_conversations.title | retained |
| ai.conversation.create | response /data/conversation_id | ai_branches.conversation_id | ai_conversations.id | corrected |
| ai.messages.list | path /branch_id | ai_messages.branch_id | ai_branches.id | corrected |
| ai.messages.list | response /items/*/sequence | ai_messages.sequence | ai_messages.sequence | retained |
| ai.messages.list | response /items/*/role | ai_messages.role | ai_messages.role | retained |
| ai.branch.create | path /conversation_id | ai_branches.conversation_id | ai_conversations.id | corrected |
| ai.branch.create | request /fork_message_id | ai_branches.fork_message_id | ai_branches.fork_message_id | retained |
| ai.branch.create | response /data/branch_id | ai_messages.branch_id | ai_branches.id | corrected |
| ai.context.authorize | request /conversation_id | ai_context_grants.conversation_id | ai_context_grants.conversation_id | retained |
| ai.context.authorize | request /refs/*/kind | principals.kind | ai_context_grants.scope_schema 中注册引用类型 | blocked |
| ai.context.authorize | request /external_allowed | ai_context_grants.external_allowed | ai_context_grants.external_allowed + M05独立有效同意 | derived |
| ai.quote.create | request /model_version_id | ai_quotes.model_version_id | ai_quotes.model_version_id | retained |
| ai.quote.create | response /data/quote_id | ai_quote_budgets.quote_id | ai_quotes.id | corrected |
| ai.quote.create | response /data/quote_hash | ai_quotes.quote_hash | ai_quotes.quote_hash | retained |
| ai.quote.create | response /data/budgets/*/budget_key | ai_quote_budgets.budget_key | ai_quote_budgets.budget_key | retained |
| ai.quote.create | response /data/budgets/*/meter_key | meter_versions.meter_key | ai_quote_budgets.meter_version_id → meter_versions.meter_key | derived |
| ai.quote.create | response /data/expires_at | ai_quotes.expires_at | ai_quotes.expires_at | retained |
| ai.run.start | request /branch_id | ai_runs.branch_id | ai_runs.branch_id | retained |
| ai.run.start | request /context_grant_id | ai_runs.context_grant_id | ai_runs.context_grant_id | retained |
| ai.run.start | response /data/billing_state | ai_runs.billing_state | ai_runs.billing_state | retained |
| ai.run.get | path /run_id | usage_settlements.run_id | ai_runs.id | corrected |
| ai.run.get | response /run/billing_state | ai_runs.billing_state | ai_runs.billing_state | retained |
| ai.run.get | response /run/last_seq | ai_runs.last_seq | ai_runs.last_seq | retained |
| ai.run.get | response /run/terminal_at | ai_runs.terminal_at | ai_runs.terminal_at | retained |
| ai.run.events | path /run_id | ai_run_events.run_id | ai_runs.id | corrected |
| ai.run.cancel | path /run_id | ai_run_attempts.run_id | ai_runs.id | corrected |
| ai.run.cancel | response /data/billing_state | ai_runs.billing_state | ai_runs.billing_state | retained |
| ai.run.budget.extend | request /quote_id | reservation_authorizations.quote_id | ai_quotes.id | corrected |
| ai.run.budget.extend | request /quote_hash | ai_quotes.quote_hash | ai_quotes.quote_hash | retained |
| ai.run.budget.extend | response /data/authorization_id | reservation_allocations.authorization_id | reservation_authorizations.id | corrected |
| ai.run.receipt | response /state | usage_settlements.state | usage_settlements.state | retained |
| ai.run.receipt | response /metered_tokens | usage_settlements.metered_tokens | usage_settlements.metered_tokens | retained |
| ai.run.receipt | response /finalized_at | usage_settlements.finalized_at | usage_settlements.finalized_at | retained |
| ai.proposal.get | path /proposal_id | ai_proposal_versions.proposal_id | ai_proposals.id | corrected |
| ai.proposal.get | response /proposal/version_id | ai_proposal_items.version_id | ai_proposal_versions.id | corrected |
| ai.proposal.get | response /proposal/state | ai_proposals.state | ai_proposals.state | retained |
| ai.proposal.get | response /proposal/expires_at | ai_proposals.expires_at | ai_proposals.expires_at | retained |
| ai.proposal.get | response /proposal/items/*/item_key | ai_proposal_items.item_key | ai_proposal_items.item_key | retained |
| ai.proposal.get | response /proposal/items/*/group_key | ai_proposal_items.group_key | ai_proposal_items.group_key | retained |
| ai.proposal.get | response /proposal/items/*/command_key | ai_proposal_items.command_key | ai_proposal_items.command_key | retained |
| ai.proposal.get | response /proposal/items/*/selected | ai_proposal_items.selected | ai_proposal_items.selected | retained |
| ai.proposal.get | response /proposal/items/*/target_revision | ai_proposal_items.target_revision | ai_proposal_items.target_revision | retained |
| ai.proposal.revise | path /proposal_id | ai_proposal_versions.proposal_id | ai_proposals.id | corrected |
| ai.proposal.revise | response /data/version_id | ai_proposal_items.version_id | ai_proposal_versions.id | corrected |
| ai.proposal.confirm | path /proposal_id | ai_proposal_versions.proposal_id | ai_proposals.id | corrected |
| ai.proposal.confirm | request /version_id | ai_confirmations.version_id | ai_proposal_versions.id | corrected |
| ai.proposal.confirm | response /data/state | ai_proposals.state | ai_proposals.state | retained |
| ai.proposal.receipts | response /items/*/group_key | ai_execution_receipts.group_key | ai_execution_receipts.group_key | retained |
| ai.proposal.receipts | response /items/*/state | ai_execution_receipts.state | ai_execution_receipts.state | retained |
| ai.memory.list | response /items/*/id | ai_memory_items.id | ai_memory_items.id | retained |
| ai.memory.list | response /items/*/body | ai_memory_items.body | ai_memory_items.body | retained |
| ai.memory.list | response /items/*/state | ai_memory_items.state | ai_memory_items.state | retained |
| ai.memory.list | response /items/*/consent_version | ai_memory_items.consent_version | ai_memory_items.consent_version | retained |
| ai.memory.delete | response /data/state | ai_memory_items.state | ai_memory_items.state | retained |
| commerce.wallet.get | response /scopes/*/scope_key | quota_scope_versions.scope_key | wallet_buckets.scope_version_id → quota_scope_versions.scope_key | derived |
| commerce.wallet.get | response /scopes/*/available | wallet_buckets.available | 同钱包有效scope版本的wallet_buckets.available精确求和 | derived |
| commerce.wallet.get | response /scopes/*/reserved | wallet_buckets.reserved | 同钱包scope版本的wallet_buckets.reserved精确求和 | derived |
| commerce.wallet.buckets | response /items/*/scope_version_id | wallet_buckets.scope_version_id | wallet_buckets.scope_version_id | retained |
| commerce.wallet.buckets | response /items/*/source_kind | wallet_buckets.source_kind | wallet_buckets.source_kind | retained |
| commerce.wallet.buckets | response /items/*/available | wallet_buckets.available | wallet_buckets.available | retained |
| commerce.wallet.buckets | response /items/*/reserved | wallet_buckets.reserved | wallet_buckets.reserved | retained |
| commerce.wallet.buckets | response /items/*/expires_at | wallet_buckets.expires_at | wallet_buckets.expires_at | retained |
| commerce.wallet.ledger | response /items/*/bucket_id | wallet_ledger.bucket_id | wallet_ledger.bucket_id | retained |
| commerce.wallet.ledger | response /items/*/kind | wallet_ledger.kind | wallet_ledger.kind | retained |
| commerce.wallet.ledger | response /items/*/delta_available | wallet_ledger.delta_available | wallet_ledger.delta_available | retained |
| commerce.wallet.ledger | response /items/*/delta_reserved | wallet_ledger.delta_reserved | wallet_ledger.delta_reserved | retained |
| commerce.wallet.ledger | response /items/*/delta_consumed | wallet_ledger.delta_consumed | wallet_ledger.delta_consumed | retained |
| commerce.wallet.ledger | response /items/*/occurred_at | wallet_ledger.occurred_at | wallet_ledger.occurred_at | retained |
| commerce.offers.list | response /items/*/kind | products.kind | products.kind | retained |
| commerce.offers.list | response /items/*/price_minor | sku_versions.price_minor | sku_versions.price_minor | retained |
| commerce.offers.list | response /items/*/currency | sku_versions.currency | sku_versions.currency | retained |
| commerce.offers.list | response /items/*/service_months | sku_versions.service_months | sku_versions.service_months | retained |
| commerce.entitlements.get | response /items/*/entitlement_key | entitlement_definitions.entitlement_key | entitlement_definitions.entitlement_key | retained |
| commerce.entitlements.get | response /items/*/effective_value/schema_version | entitlement_definitions.schema_version | entitlement_definitions.schema_version + 版本化解析器 | derived |
| commerce.entitlements.get | response /items/*/source_kind | entitlement_grants.source_kind | entitlement_grants的有效来源集合 | blocked |
| commerce.entitlements.get | response /items/*/expires_at | entitlement_grants.expires_at | 有效权益各来源及下次解析边界 | blocked |
| commerce.subscription.get | response /items/*/tier_id | subscriptions.tier_id | subscriptions.tier_id | retained |
| commerce.subscription.get | response /items/*/renewal_mode | subscriptions.renewal_mode | subscriptions.renewal_mode | retained |
| commerce.subscription.cycles | path /subscription_id | cycle_grants.subscription_id | subscriptions.id | corrected |
| commerce.subscription.cycles | response /items/*/cycle_start | cycle_grants.cycle_start | cycle_grants.cycle_start | retained |
| commerce.subscription.cycles | response /items/*/cycle_end | cycle_grants.cycle_end | cycle_grants.cycle_end | retained |
| commerce.subscription.cycles | response /items/*/grant_slot_key | cycle_grants.grant_slot_key | cycle_grants.grant_slot_key | retained |
| commerce.order.quote | request /sku_version_id | order_quotes.sku_version_id | order_quotes.sku_version_id | retained |
| commerce.order.quote | response /data/quote_hash | order_quotes.quote_hash | order_quotes.quote_hash | retained |
| commerce.order.quote | response /data/expires_at | order_quotes.expires_at | order_quotes.expires_at | retained |
| commerce.order.create | request /quote_hash | order_quotes.quote_hash | order_quotes.quote_hash | retained |
| commerce.order.create | response /data/state | purchase_orders.state | purchase_orders.state | retained |
| commerce.order.get | response /order/order_no | purchase_orders.order_no | purchase_orders.order_no | retained |
| commerce.order.get | response /order/payable_minor | purchase_orders.payable_minor | purchase_orders.payable_minor | retained |
| commerce.order.get | response /order/paid_at | purchase_orders.paid_at | purchase_orders.paid_at | retained |
| commerce.payment.start | path /order_id | payment_attempts.order_id | purchase_orders.id | corrected |
| commerce.payment.start | request /channel_id | payment_attempts.channel_id | payment_attempts.channel_id | retained |
| commerce.payment.check | request /attempt_id | payment_transactions.attempt_id | payment_attempts.id | corrected |
| commerce.refund.quote | request /payment_transaction_id | refund_requests.payment_transaction_id | payment_transactions.id | corrected |
| commerce.refund.quote | response /data/expires_at | wallet_buckets.expires_at | 退款试算候选 refund_quote.expires_at | blocked |
| commerce.refund.get | path /refund_id | refund_attempts.refund_id | refund_requests.id | corrected |
| commerce.refund.get | response /refund_id | refund_attempts.refund_id | refund_requests.id | corrected |
| commerce.refund.get | response /amount_minor | refund_requests.amount_minor | refund_requests.amount_minor | retained |
| commerce.refund.get | response /currency | refund_requests.currency | refund_requests.currency | retained |
