# R1-01B 八项接口与事务合同
源接口不改；所有修订先批准。B1普通用户安全，B2 Owner独立安全，B2协助仍阻断。

## identity.recovery.initiate
POST /auth/recovery · public
前置：A验收, G-B01
事务：全局目标/用途守卫→已知主体→回执；统一响应真实/未知/无密码/不可用目标；已验证邮箱才产生真实挑战及投递；A预算累计；锁外发送；未完成不改密码或撤销会话。
异常：未知/无资格不暴露身份；same-key replay不再发送；超限统一安全反馈；投递unknown非已送达。
候选修订：新增challenge_id和expires_at，用既有challenge.verify衔接；request_id公开句柄语义需确认。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| header | `/Idempotency-Key` | preauth scope, not identity |
| request | `/channel` | verification_challenges.channel_key |
| request | `/target` | normalized target digest, never echo raw |
| response | `/request_id` | recovery_public_attempts.id, real equals recovery_requests.id |
| response | `/state` | uniform accepted projection |

## identity.recovery.complete
POST /auth/recovery/{request_id}/complete · recovery grant only
前置：G-B01, A验收
事务：锁前KDF，锁后重核grant/request/身份/当前凭据版本、当前recovery用途active指针及epoch；主体守卫；核销、密码替换、全局auth_epoch+1、撤销全部旧session/family/access及其他恢复grant逻辑失效、回执/outbox同事务。
异常：同grant并发仅一次效果；凭证重放/过期/撤销拒绝；丢响应回登录或再申请，不重放秘密；无密码第三方不植入密码。
候选修订：new_credential明确为用户密码，不自动登录；恢复回执不暴露账户。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| path | `/request_id` | recovery_public_attempts.id → recovery_requests.id |
| header | `/Idempotency-Key` | request-scoped, not bearer |
| request | `/recovery_ticket` | recovery_grants.grant_digest |
| request | `/new_credential` | auth_credentials.secret_digest after Argon2id |
| response | `/completed` | committed password reset fact |
| response | `/login_required` | true, never token |

## identity.bindings.list
GET /me/identities · UserBearer
前置：A验收
事务：从会话确定主体；重核权限及有效方式；身份与凭据状态分开，不跨账号返回历史信息。
异常：失权拒绝；掩码不可生成时显示不可用，不返回明文。
候选修订：revision用于CAS，usable为真实可用方式派生，不等同active。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| response | `/items/*/id` | auth_identities.id |
| response | `/items/*/provider_key` | auth_identities.provider_key |
| response | `/items/*/masked_identifier` | authorized masked projection |
| response | `/items/*/status` | auth_identities.status |

## identity.binding.add
POST /me/identities · UserBearer
前置：A验收, G-B02, G-B03
事务：保留已有可信方式step-up+新邮箱证明；规范标识唯一守卫→主体→有效集合；原子创建身份及独立密码、双票据核销及回执。
异常：同键同hash仅安全回执且重新鉴权；过期/重放/跨主体/错误purpose或binding拒绝；历史标识不自动释放；失败旧方式不变。
候选修订：新邮箱建立独立密码凭据，原密码hash不得复制。；仅email候选；不承诺SMS/OAuth；如果当前会话被撤销则要求重新登录。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| header | `/Idempotency-Key` | authenticated command scope |
| request | `/verification_ticket` | purpose_tickets.ticket_digest; binding_new |
| request | `/step_up_ticket` | auth_step_up_tickets.ticket_digest |
| response | `/receipt/receipt_id` | command_receipts.id |
| response | `/receipt/result_state` | command_receipts.result_state |
| response | `/receipt/new_revision` | command_receipts.new_revision |
| response | `/receipt/event_ids/*` | domain_outbox.event_id |
| response | `/data/identity_id` | auth_identities.id |
| response | `/data/state` | identity committed state |

## identity.binding.replace
POST /me/identities/{identity_id}/replace · UserBearer
前置：A验收, G-B02, G-B03
事务：旧/新标识稳定排序；CAS、原身份本人证明+新邮箱proof；原子建立新身份/密码并撤销旧身份凭据和关联会话；至少一个有效方式。单一方式换绑须专门批准。
异常：同键同hash仅安全回执且重新鉴权；过期/重放/跨主体/错误purpose或binding拒绝；历史标识不自动释放；失败旧方式不变。
候选修订：新邮箱建立独立密码凭据，原密码hash不得复制。；仅email候选；不承诺SMS/OAuth；如果当前会话被撤销则要求重新登录。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| path | `/identity_id` | auth_identities.id |
| header | `/Idempotency-Key` | authenticated command scope |
| request | `/expected_revision` | auth_identities.revision |
| request | `/verification_ticket` | purpose_tickets.ticket_digest; binding_new |
| request | `/step_up_ticket` | auth_step_up_tickets.ticket_digest |
| response | `/receipt/receipt_id` | command_receipts.id |
| response | `/receipt/result_state` | command_receipts.result_state |
| response | `/receipt/new_revision` | command_receipts.new_revision |
| response | `/receipt/event_ids/*` | domain_outbox.event_id |
| response | `/data/identity_id` | auth_identities.id |
| response | `/data/state` | identity committed state |

## identity.binding.unlink
POST /me/identities/{identity_id}/unlink · UserBearer
前置：A验收, G-B02, G-B03
事务：独立保留方式step-up（不能用拟解绑方式作唯一证明）；同一主体守卫内重算有效方式集合、CAS、撤销身份及关联凭据/会话；最后方式不可移除。
异常：同键同hash仅安全回执且重新鉴权；过期/重放/跨主体/错误purpose或binding拒绝；历史标识不自动释放；失败旧方式不变。
候选修订：仅email候选；不承诺SMS/OAuth；如果当前会话被撤销则要求重新登录。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| path | `/identity_id` | auth_identities.id |
| header | `/Idempotency-Key` | authenticated command scope |
| request | `/expected_revision` | auth_identities.revision |
| request | `/step_up_ticket` | auth_step_up_tickets.ticket_digest |
| response | `/receipt/receipt_id` | command_receipts.id |
| response | `/receipt/result_state` | command_receipts.result_state |
| response | `/receipt/new_revision` | command_receipts.new_revision |
| response | `/receipt/event_ids/*` | domain_outbox.event_id |
| response | `/data/state` | identity committed state |

## identity.owner.login
POST /owner/auth/login · Owner password proof + WebAuthn
前置：G-B04, G-B05, A验收
事务：独立Owner主体、服务端audience；先密码核验及ceremony，完整WebAuthn验证，锁后复核密码/公钥版本及epoch，一次核销并签发短期session/access；User凭据不得通过。
异常：无MFA、origin/RP不符、UV缺失、重放及旧epoch拒绝；真实Owner初始化/恢复未批准不开；不得手填mfa_ready。
候选修订：proof含义、mfa_proof结构、有效期需批准；Owner退出/撤销和首次配置支持合同未闭合。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| request | `/identifier` | owner identity normalization |
| request | `/proof` | one-use owner ceremony proof |
| request | `/mfa_proof` | WebAuthn assertion, original string candidate object revision |
| response | `/session_id` | auth_sessions.id |
| response | `/access_token` | access_credentials opaque secret returned once |
| response | `/expires_at` | access_credentials.expires_at, not session absolute expiry |

## identity.owner.recovery_assist
POST /owner/recovery-requests/{request_id}/assist · OwnerBearer+recent MFA step-up
前置：G-B04, G-B05, G-B06
事务：必须有可信目标既有渠道、真实用户请求证据、对象权限及Owner MFA；只推进已存在工单，不代设密或获得用户会话；先持久化意图再锁外发送；工单/恢复状态独立。
异常：没有目标来源/独立复核资格/可用通道/工单合同则关闭；不返回秘密；发送失败不改密码。
候选修订：原接口仅assist已有request；Owner创建、查询、撤销、重发另行合同，不以assistance伪造。
| 位置 | 字段 | 权威/语义 |
|---|---|---|
| path | `/request_id` | recovery_requests.id |
| header | `/Idempotency-Key` | Owner command scope |
| request | `/expected_revision` | recovery_requests.revision |
| request | `/reason` | controlled audit reason, no secret |
| request | `/step_up_ticket` | owner purpose and object bound |
| response | `/receipt/receipt_id` | command_receipts.id |
| response | `/receipt/result_state` | command_receipts.result_state |
| response | `/receipt/new_revision` | command_receipts.new_revision |
| response | `/receipt/event_ids/*` | domain_outbox.event_id |
| response | `/data/state` | work_items state projection, not recovery success |

## 支持能力阻断
- G-B01 恢复衔接：既有 challenge.verify 按 recovery purpose 发行 recovery_grants，返回verification_ticket作为单一恢复秘密；initiate返回一致challenge_id；真实与dummy统一响应；无账户/不满足条件绝无grant。
- G-B02 step-up签发：新增 POST /me/auth/step-up 候选，UserBearer+当前密码+identity_id+操作/对象/版本及新proof摘要绑定；返回一次票据、expires_at；5min，复用限流；无真实授权不开。
- G-B03 绑定挑战及新凭据：扩展现有challenge.issue/verify，以UserBearer+binding_new purpose、当前主体和新邮箱证明签票；新增new_password/revision/usable；首次绑定新邮箱独立密码，限制与历史重新绑定单独批准。
- G-B04 Owner MFA准备：候选 POST /owner/auth/mfa-challenges（密码核验→短期一次ceremony及WebAuthn options）；Owner bootstrap仅合成夹具；实际RP/origin、注册、恢复、密钥丢失、独立角色授予未冻结。
- G-B05 Owner会话与高危step-up：候选Owner专属会话撤销/退出及WebAuthn step-up开始/完成；建议合成阶段只发短时access、不发refresh；退出必须服务端撤销，普通用户路径不能通用。
- G-B06 Owner协助生命周期：spec18候选创建/读取/撤销/重发工单、目标来源/已有验证渠道/权限/审计；未核独审关闭；work_items/audit_events字段级合同及回执映射待核。
