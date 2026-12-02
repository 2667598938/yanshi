# 126 字段语义增量

源 f19df568d04da287dcc69a6975970c342a8dfb3d，与此前178+22处不重复。90处：明确候选51，保留阻断39。候选来源并非冻结或实际权限验收。

| 操作 | 位置 | 字段 | 权威/候选 | 守卫 | 状态 |
| --- | --- | --- | --- | --- | --- |
| ai.conversation.create | response | /data/branch_id | ai_branches.id | 同principal、conversation且为实际创建的初始分支 | candidate |
| ai.context.authorize | request | /refs/*/revision | 目标资源的权威版本 | 按kind注册、对象权限及版本核验，不使用grant或principal行版本 | blocked |
| ai.context.authorize | response | /data/grant_id | ai_context_grants.id | 返回本次新建授权，外发同意独立 | candidate |
| ai.context.authorize | response | /data/permission_epoch | ai_context_grants.permission_epoch ← principals.permission_epoch | 同事务捕获当前权限版本，撤销线性化待验 | blocked |
| ai.context.revoke | path | /grant_id | ai_context_grants.id | 同主体、撤权与读取共同守卫 | candidate |
| ai.context.revoke | response | /data/revoked | ai_context_grants.revoked_at != null | 仅实际撤销或当前已撤销，非请求受理 | candidate |
| ai.quote.create | request | /branch_id | ai_branches.id | 同principal、受众及当前分支；报价持久绑定待补 | blocked |
| ai.quote.create | request | /context_grant_id | ai_context_grants.id | 当前有效且同会话，报价持久绑定待补 | blocked |
| ai.quote.create | request | /route | 路由注册键 → ai_quotes.route_version_id | 按本地或外部模型资格解析；未核路由不开启 | blocked |
| ai.quote.create | response | /data/estimated_tokens | ai_quotes.estimated_tokens | 总报价；总额与分预算的合并算法须明确 | blocked |
| ai.quote.create | response | /data/max_tokens | ai_quotes.max_tokens | 总预占上限；与分预算全局可行性校验待核 | blocked |
| ai.quote.create | response | /data/budgets/*/max_tokens | ai_quote_budgets.max_tokens | 同quote_id且按budget_key区分，不复制总额 | candidate |
| ai.quote.create | response | /data/budgets/*/estimated_tokens | ai_quote_budgets.estimated_tokens | 按计量版本与分预算；不解释为供应商原始Token | candidate |
| ai.run.start | request | /prompt | ai_messages.body_blocks + 报价canonical_request_hash候选 | 请求变更重报价；缺绑定持久化，禁止dispatch | blocked |
| ai.run.get | response | /run/revision | ai_runs.revision | 仅run对象CAS；消息和结算版本独立 | candidate |
| ai.run.budget.extend | path | /run_id | ai_runs.id | 同主体当前run；新增报价必须绑定追加用途 | blocked |
| ai.run.receipt | path | /run_id | ai_runs.id | 先鉴权run，即使尚无settlement也不泄漏 | candidate |
| ai.run.receipt | response | /run_id | ai_runs.id | 同被查询的run；不因meter_event缺失伪造结算 | candidate |
| ai.proposal.get | response | /proposal/hash | ai_proposal_versions.canonical_hash | 取current_version且同proposal/principal | candidate |
| ai.proposal.get | response | /proposal/items/*/summary | ai_proposal_items.payload的注册脱敏投影 | 禁止直接回显工具参数或秘密；缺专用summary投影 | blocked |
| ai.proposal.revise | request | /selected_item_keys/* | ai_proposal_items.item_key | 仅当前版本内已登记项；依赖与组原子性重验 | candidate |
| ai.proposal.revise | response | /data/hash | ai_proposal_versions.canonical_hash | 新版本摘要，旧确认失效 | candidate |
| ai.proposal.confirm | response | /data/confirmation_id | ai_confirmations.id | 实际确认记录，不等于业务执行成功 | candidate |
| ai.proposal.receipts | path | /proposal_id | ai_proposals.id | 当前主体及草稿可见范围 | candidate |
| ai.proposal.receipts | response | /items/*/receipt_id | ai_execution_receipts.domain_receipt_id → command_receipts.id | 逐组回执；未完成组不得伪造ID | candidate |
| ai.memory.delete | path | /memory_id | ai_memory_items.id | 本人可控删除，撤权优先，外发同意独立 | candidate |
| commerce.wallet.get | response | /as_of | 钱包一致读快照时间 | 按同一权威快照计算各scope，不是请求到达时间；水位方案待核 | blocked |
| commerce.order.quote | request | /code | 商业兑换资格验证入口 | 不得保存明文或直接信折扣；用途、反滥用及锁定待核 | blocked |
| commerce.order.quote | response | /data/quote_id | order_quotes.id | 同主体、报价有效期及不可变SKU版本 | candidate |
| commerce.order.quote | response | /data/amount_minor | order_quotes.payable_minor | 整数最小币种单位；非原价、非实际到账 | candidate |
| commerce.order.quote | response | /data/currency | order_quotes.currency | 报价冻结币种，不能读最新SKU覆盖 | candidate |
| commerce.order.create | response | /data/order_id | purchase_orders.id | 同报价唯一订单；不等于支付成功 | candidate |
| commerce.order.get | path | /order_id | purchase_orders.id | 本人订单，不能用支付或履约子记录绕过 | candidate |
| commerce.order.get | response | /order/currency | purchase_orders.currency | 订单约定币种；渠道交易币种独立核对 | candidate |
| commerce.order.get | response | /order/fulfillment_state | order_fulfillments.state集合的规则投影 | 多benefit部分履约、未知、失败及全部完成聚合规则待核 | blocked |
| commerce.payment.start | response | /data/attempt_id | payment_attempts.id | 持久付款尝试，不等于已向渠道提交 | candidate |
| commerce.payment.check | path | /order_id | purchase_orders.id | 本人订单；权威交易查证，禁止盲重发 | candidate |
| commerce.refund.quote | request | /order_id | purchase_orders.id | 同原payment_transaction及账户 | candidate |
| commerce.refund.quote | request | /reason | 退款试算候选原因 | 不能在试算阶段伪造已提交refund_request；持久模型待核 | blocked |
| commerce.refund.quote | response | /data/refund_quote_hash | 91独立退款报价候选canonical_hash | 原交易、币种、金额、桶及源版本绑定 | blocked |
| commerce.refund.quote | response | /data/amount_minor | 91独立退款报价候选proposed_minor | 应退试算非原交易金额；累计已退和未决冻结核算 | blocked |
| commerce.refund.quote | response | /data/currency | 原payment_transactions.currency → 退款报价候选 | 必须同原交易，报价持久模型待核 | blocked |
| commerce.refund.confirm | request | /step_up_ticket | 用途绑定重新验证凭证候选 | 本人、原报价、期限、一次消费；F0阻断 | blocked |
| commerce.refund.confirm | response | /data/refund_id | refund_requests.id | 确认与冻结同事务后的请求ID；不等于退款到账 | candidate |
| social.room.create | response | /data/revision | rooms.revision | 房间版本不等于房主成员行版本 | candidate |
| social.room.join | path | /room_id | rooms.id | 按可见性、准入与封禁核验 | candidate |
| social.room.join | request | /invite_code | room_invites.digest的受控校验 | 明文不入日志；原子用途和次数核销 | candidate |
| social.room.join | request | /message | room_join_requests.reason候选 | 申请留言与拒绝原因可能冲突，需分开语义 | blocked |
| social.room.join | response | /data/request_id | room_join_requests.id | 待审核才返回实际申请，直接加入可为null | candidate |
| social.room.join_review | path | /room_id | rooms.id | 房主或协管权限；申请必须属于此房 | candidate |
| social.room.join_review | path | /request_id | room_join_requests.id | 同房申请，当前版本及准入重验 | candidate |
| social.room.join_review | request | /decision | 受控审批动作 → room_join_requests.state | 动作不是客户端任意写state；容量、身份、事件验证 | candidate |
| social.room.leave | path | /room_id | rooms.id | 本人成员；不结束个人计时 | candidate |
| social.position.enter | path | /room_id | rooms.id | 有效成员及独立在线容量 | candidate |
| social.position.enter | request | /device_id | devices.id | 绑定实际session主体及设备；不可自授主写权 | candidate |
| social.position.enter | request | /takeover_confirmation | 受控接管确认候选 | 锁旧位置与目标、当前epoch；确认凭证模型待核 | blocked |
| social.position.exit | path | /room_id | rooms.id | 本人当前position及epoch；不能退出他人 | candidate |
| social.room.members.list | path | /room_id | rooms.id | 当前访问许可，私密房不可枚举 | candidate |
| social.room.members.list | response | /items/*/account_id | room_memberships.account_id | 仅受权可见的有效成员，不以presence枚举 | candidate |
| social.room.members.list | response | /items/*/nickname | public_profiles昵称的viewer授权投影 | 不直接暴露登录身份；具体字段及匿名替代策略待核 | blocked |
| social.room.members.list | response | /items/*/learning_state | 当前成员授权下的focus_sessions及room_positions投影 | 隐私中/未知不伪造离线；不暴露私有任务 | blocked |
| social.share.create | request | /target_id | share_grants.target_ref经target_kind注册解析 | 同目标对象权威、版本及授权来源；M09待核 | blocked |
| social.share.create | request | /field_mask/* | share_grants.field_mask注册子集 | 服务端目标字段白名单；不能扩大原始权限 | blocked |
| social.share.create | response | /data/grant_id | share_grants.id | 实际授权记录，当前权限优先 | candidate |
| social.share.revoke | path | /grant_id | share_grants.id | 授权者或合法撤销角色，不撤无关独立授权 | candidate |
| social.share.revoke | response | /data/revoked | share_grants.revoked_at != null | 真实撤销完成，不能等异步投影才阻断 | candidate |
| social.share.revoke | response | /data/permission_epoch | principals.permission_epoch的相关撤权版本 | 受影响主体及多受众epoch算法未闭合；单grant版本不足 | blocked |
| social.message.send | response | /data/message_id | social_messages.id | 线程、发件人和client_message_key幂等 | candidate |
| operations.config.draft | request | /value/schema_key | config_definitions.config_key | 同路径definition_id及schema_version；注册闭合前拒绝 | blocked |
| operations.config.draft | response | /data/version_id | config_versions.id | 同definition与scope的实际草稿 | candidate |
| operations.config.draft | response | /data/hash | config_versions.value_hash | 规范化摘要待核，拒绝客户端自造摘要 | blocked |
| operations.release.create | request | /config_version_ids/* | config_versions.id | 环境、scope、领域版本及类型化依赖M13待核 | blocked |
| operations.release.create | request | /scope_key | active_release_pointers.scope_key候选作用范围 | 注册环境及受众分群，非任意scope字符串 | blocked |
| operations.release.validate | response | /data/issues/*/code | 领域validator注册错误键 | 结构化错误目录待核 | blocked |
| operations.release.validate | response | /data/issues/*/target_id | 注册依赖目标版本引用 | 按kind验证；不能暴露秘密对象 | blocked |
| operations.release.validate | response | /data/issues/*/detail | 脱敏校验摘要 | 不输出密钥、私人正文或内部栈；结构待核 | blocked |
| operations.release.approve | request | /step_up_ticket | 用途绑定重新验证凭证候选 | 同Owner、release及hash；独审未核 | blocked |
| operations.release.approve | request | /reason | 审批审计原因候选 | release_approvals无专门reason列；审计关联待核 | blocked |
| operations.release.publish | path | /release_id | release_bundles.id | 同环境、base、hash及真实审批；不是readiness ID | candidate |
| operations.release.rollback | request | /target_release_id | release_bundles.id | 同环境与兼容依赖；不得恢复旧授权或账本 | candidate |
| operations.release.rollback | request | /step_up_ticket | 用途绑定重新验证凭证候选 | 同Owner及回滚动作；F0阻断 | blocked |
| operations.release.rollback | request | /reason | 回滚审计原因候选 | 须关联新release及不可变回执，持久语义待核 | blocked |
| operations.release.rollback | response | /data/new_release_id | release_bundles.id | 新版本rollback_of关系；非旧目标ID | candidate |
| operations.studio.pages | response | /items/*/version | page_registry.version | 页面版本不是组件版本 | candidate |
| operations.studio.pages | response | /items/*/readiness | page_registry.readiness | 页面总体真实就绪另核依赖，不冒用单组件就绪 | candidate |
| operations.studio.pages | response | /items/*/protected_slots/* | page_registry.protected_slots注册集合 | 校园轮播及成员状态等硬保护，不允许任意隐藏 | blocked |
| operations.studio.draft | request | /instances/*/props/schema_key | component_registry.component_key及props_schema注册引用 | 精确组件版本，禁止任意代码 | blocked |
| operations.studio.draft | request | /instances/*/props/schema_version | component_registry.version候选关联 | 组件版本与props schema版本是否相同尚待核 | blocked |
| operations.studio.draft | response | /data/hash | studio_manifests.manifest_hash | 同一规范化布局和组件集合摘要 | candidate |
| operations.studio.preview | response | /data/preview_id | studio_preview_sessions.id | 同Owner及合成fixture，隔离真实副作用 | candidate |
