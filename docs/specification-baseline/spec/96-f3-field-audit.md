# F3-A 258个HTTP操作字段来源初审（v2.7.5候选）
输入cdff49b852472638e3b7c7c22f1363aa39d847e0；实际重读7份OpenAPI和6卷F2字段字典，295实体。展开路径/query/header、请求体、2xx响应的Schema叶位置（数组*、oneOf分支分别计数，nullable不另计）；统一错误体不重复展开；回调原字节及SSE按协议定位。2439个字段出现位置，非独立字段总数。32个人工关键字段合同命中；未命中不计入。
| 分类 | 数量 | 含义 |
|---|---:|---|
| ambiguous_name_type | 225 | 多表同名，需裁决 |
| unresolved_semantic | 435 | 未定位权威来源 |
| blocked | 25 | 明确阻断或模型/注册缺口 |
| protocol | 886 | 协议派生，非ORM直接映射 |
| single_name_type_candidate | 849 | 同名类型候选，非语义证明 |
| reviewed | 19 | 明确关键来源/守卫，待实测 |
| 分卷 | HTTP操作 | 字段出现位置 | 机器索引 |
|---|---:|---:|---|
| core | 57 | 481 | [contracts/trace/field-audit-core.json](../contracts/trace/field-audit-core.json) |
| learning | 52 | 615 | [contracts/trace/field-audit-learning.json](../contracts/trace/field-audit-learning.json) |
| ai | 35 | 302 | [contracts/trace/field-audit-ai.json](../contracts/trace/field-audit-ai.json) |
| social | 29 | 259 | [contracts/trace/field-audit-social.json](../contracts/trace/field-audit-social.json) |
| owner | 39 | 385 | [contracts/trace/field-audit-owner.json](../contracts/trace/field-audit-owner.json) |
| f3-supplement | 45 | 395 | [contracts/trace/field-audit-f3-supplement.json](../contracts/trace/field-audit-f3-supplement.json) |
| callbacks | 1 | 2 | [contracts/trace/field-audit-callbacks.json](../contracts/trace/field-audit-callbacks.json) |
## 人工关键字段合同
| operation | 位置 | 字段 | 状态 | 来源/守卫 |
|---|---|---|---|---|
| identity.registration.intent | response | /intent_ticket | blocked | 91用途凭证候选：随机秘密只回一次，持久摘要、期限及消费待核 |
| identity.registration.confirm | request | /intent_ticket | blocked | 91用途凭证候选：绑定已验证身份/intent及purpose，一次消费 |
| identity.registration.confirm | request | /accepted_document_ids/* | reviewed | legal_documents.id → legal_acceptances.document_id；精确版本且本人同意 |
| identity.login | response | /access_token | blocked | 认证签发；auth_sessions及credential lineage；F0/refresh传输未核，不回放秘密 |
| focus.lease.acquire | response | /data/fence | reviewed | focus_epochs.last_fence → focus_leases.fence；单调、事务锁，不用Redis可丢计数 |
| focus.lease.acquire | request | /device_id | reviewed | devices.id；真实session设备及principal校验 |
| focus.session.finish | request | /fence | reviewed | focus_leases.fence；当前主权，旧epoch只候选 |
| focus.session.finish | response | /data/accepted_seconds | reviewed | focus_fact_versions.accepted_seconds；有效区间重算，未知null |
| planning.task.reschedule | request | /scheduled_day | reviewed | tasks.scheduled_day；不改original_day或plan_obligations |
| exam.answer.save | request | /write_epoch | reviewed | exam_attempts.write_epoch；截止及当前设备 |
| exam.answer.save | request | /expected_answer_revision | reviewed | exam_answer_versions.answer_revision；同attempt+item最新合法版本CAS |
| exam.attempt.submit | request | /answer_manifest_hash | reviewed | exam_submissions.answer_manifest_hash；服务器重算封存答案集，不信客户端 |
| exam.score.revise | request | /total_score | reviewed | exam_score_versions.total_score；人工或核定题项计算，未知非0 |
| ai.quote.create | request | /prompt | blocked | 91 canonical_request_hash绑定候选；最终原文ai_messages.body_blocks，不隐藏收费调用 |
| ai.run.start | request | /quote_hash | blocked | ai_quotes.quote_hash；91输入/branch/grant/用途持久绑定未核 |
| ai.run.start | request | /quote_id | reviewed | ai_quotes.id；同主体、期限及唯一消费，预占成功才dispatch |
| ai.run.start | response | /data/run_id | reviewed | ai_runs.id；持久化后dispatch，202非完成 |
| ai.run.receipt | response | /charged_tokens | reviewed | usage_settlements.charged_tokens；实际结算，未知非0 |
| ai.proposal.confirm | request | /hash | reviewed | ai_proposal_versions.canonical_hash；最终选择、权限、版本及期限 |
| ai.owner.run.start | response | /data/billing_state | reviewed | ai_runs.billing_state；Owner只计量，禁用户钱包预占 |
| commerce.refund.quote | response | /data/refund_quote_id | blocked | 91退款quote版本ID候选；试算不冻结 |
| commerce.refund.confirm | request | /refund_quote_id | blocked | 91试算ID候选；原交易、可退桶、币种、政策及revision |
| commerce.refund.confirm | request | /refund_quote_hash | blocked | 91试算canonical_hash；锁原交易重算，不信客户端 |
| commerce.order.create | request | /quote_id | reviewed | order_quotes.id；同账户、期限及唯一订单 |
| commerce.payment.start | response | /data/payment_url | blocked | 真实渠道受控短期支付跳转；未核签约不开放 |
| social.room.members.list | response | /items/*/online_state | reviewed | presence_devices/room_positions/room_memberships及viewer授权投影；hidden/stale非offline |
| operations.release.publish | request | /manifest_hash | reviewed | release_bundles.manifest_hash；审批、依赖、当前基线共同核验 |
| operations.config.draft | request | /value/value | blocked | config_versions.value；按config_definitions.value_schema，未闭合拒写 |
| profile.preference.update | request | /value/value | blocked | preference_values.value；作用域及注册definition，隐私不得覆盖 |
| sync.changes.pull | response | /watermark | reviewed | sync_stream_heads提交可见水位不透明编码，绑定scope/epoch |
| realtime.ticket.create | response | /ticket | blocked | 91实时ticket_digest候选；短期单次、Origin/epoch消费未核 |
| realtime.owner.ticket | response | /ticket | blocked | 91 Owner独立ticket_digest候选；独立audience与运营主题 |
未命中预设（未计入）：无。
## 准入边界
自动同名类型匹配仅产生候选，绝不可据此生成读写代码。id/status/revision等尤其易歧义。逐字段还需权威来源、读写白名单、精度、nullable、派生/转换、对象权限、事务及测试，不能把未匹配当成缺DB列；正式字段映射未冻结。错误响应复用82；WS和SSE具体帧另86；全部合同未实现/未运行。保留F0、商业参数与G11等阻断。
