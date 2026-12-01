# F3 P0接口绑定和原子边界（v2.7.2候选）
输入793d3e3799883389cc6dca06eff47f5e5827eb16。本轮修正真实存在的合同冲突，不改F2 295表基线，不执行DDL。以下均候选，参数/实际供应商/F0保持阻断。
| 缺口 | 原问题 | 修订 |
|---|---|---|
| G01/G03 | registration.intent响应无intent_ticket，confirm要求该凭证 | 响应增加短期用途凭证；不得日志/共享缓存；login互斥两种凭证方案，具体首发方式待核 |
| G03 | Owner WS路径缺票据 | 独立POST /owner/realtime/tickets，Owner bearer+scope；真实握手未验关闭 |
| G04 | AI quote仅有hash，无明确输入绑定列 | 设计持久化quote绑定，涉及F2字段待评审；相关操作显式blocked |
| G04 | refund confirm仅hash，无定位试算ID | 返回并接受refund_quote_id+hash；持久化模型待审，禁止真实冻结 |
| G08 | sync payload任意Registered | 四个明确命令oneOf；其余本地草稿，语义及并发未验仍关闭 |
| G11 | 补充事件信封缺aggregate_kind及关联字段 | 统一v1信封、命名过去时、合并76事件候选；消费者未验证 |
| G09 | 严格考试提交与迟到候选不足 | 下列补充设计，不把迟到答案写正式事实 |
## 候选持久化绑定（不是批准建表）
- 身份用途凭证：ticket_digest, purpose, challenge_id/intent_id, verified_identity_digest, principal_id(nullable), audience, issued_at, expires_at, consumed_at, revoked_at, policy_version, binding_hash。按用途/证明/主体匹配，锁挑战/意图与凭证后原子消费；消费后的网络重试只返回已授权的安全建号结果，不能重新发放原秘密。密码/OTP/第三方方式参数及OAuth供应商合同仍F0阻断。登录响应缺正式refresh传递安全方案，需在cookie/CSRF/轮换评审后冻结，不能凭API schema认定登录可用。
- WS ticket：digest, session_id, device_id, audience, topic_scope_hash, auth_epoch, permission_epoch, origin_policy_version, expires_at, consumed_at, revoked_at。短期单次，连接绑定成功后才认证帧；不记录URL/日志；消费事务重验session/epoch，撤权同步阻断，不依赖异步广播。TTL、Origin、存储选型未核。
- AI quote扩展候选：canonical_request_hash, branch_id, context_grant_id(nullable), auth_epoch, permission_epoch, purpose(initial/extension), parent_run_id(nullable), locked_meter_budget_hash。报价只计算已知策略，不隐藏收费模型；接受时服务端重算规范摘要，检查branch/principal/route/grant/版本/活动/预算，锁quote并一次消费；不同输入或追加不同run拒绝。F2 ai_quotes/ai_quote_budgets/ai_runs/reservation_authorizations组合候选；Owner quote不创建wallet reservation。实际分配、舍入和成本参数待核。
- refund quote候选：quote_id, account_id, order_id, payment_transaction_id, policy_version, currency, proposed_minor, eligible_bucket_breakdown, source_revisions, canonical_hash, expires_at, consumed_at, state。选择独立实体或受控版本化草稿仍待F2评审；quote不冻结，confirm锁原交易/订单/指定桶、重算累计已退+未决额度、校验hash/期限及政策，成功才生成refund_requests/freezes/attempts；未知渠道结果保留冻结并查单。不得因重复付款退款撤销另一笔正常履约。
- 考试候选：attempt_id,item_id,client_op_id,device_id,claimed_writer_epoch,client_observed_at,server_received_at,response,source_kind,evidence_ref,adjudication,related_answer_revision。独立于exam_answer_versions；旧epoch、晚到、设备冲突不能写正式答案；服务器deadline封存当前合法答案并唯一提交。若允许修订评分，仅经用户确认及新score_version，不改原提交；具体离线裁决与严格资格后续核。
## 权限线性化
应用服务先验证当前主体和权限，然后使用共享授权守卫锁/版本检查确定提交线性化点；撤销先更新权威epoch，业务写与撤销互斥或通过等效可证明CAS；锁图需F5验证。读取/流在每次输出前验证授权，已经合法发送的字节不可撤回；不得宣称客户端缓存可远程彻底擦除。附件下载需要可撤销受控代理或经审查短期限机制，不承诺普通永久签名URL即时失效。
## 新增候选验收
| ID | 场景 | 预期 | 状态 |
|---|---|---|---|
| F3-P0-T01 | 注册意图返回受控ticket；confirm不凭ID认证 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T02 | 登录两种凭证互斥，空请求拒绝 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T03 | 过期/消费ticket不能重发秘密 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T04 | Owner WS票据不能给普通用户 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T05 | AI quote改变prompt/branch/grant拒绝 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T06 | 追加预算绑定原run | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T07 | 退款试算不冻结，confirm核验原交易 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T08 | 重复付款退款不动正常桶 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T09 | 离线白名单之外命令拒绝 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T10 | 离线payload重复CAS字段拒绝 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T11 | 补充事件同统一信封，缺aggregate_kind拒绝 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T12 | SSE未知版本不静默拼接 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T13 | WS未认证不能订阅 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T14 | 截止后答卷保留候选、不覆封存 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T15 | 撤权与业务写入竞态线性化 | 按本合同拒绝或安全完成 | not_run |
| F3-P0-T16 | 快照过期保留未提交队列 | 按本合同拒绝或安全完成 | not_run |
