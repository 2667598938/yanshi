# R1-01A 数据库字段级交接规范
源：研时spec70、75及已批准R1-01A原包。以下仅候选物理设计，不是已建表或迁移脚本。
## 通用约束
UUID服务端生成、UTC、revision非负；JSONB需注册结构。所有FK默认RESTRICT，不随意级联删除。禁止明文秘密、真实数据、旧表迁移。部分唯一索引及跨行守卫需真实PG验收。

## principals（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| kind | TEXT | NO | source_70 |
| status | TEXT | NO | source_70 |
| auth_epoch | BIGINT | NO | source_70 |
| permission_epoch | BIGINT | NO | source_70 |
| disabled_at | TIMESTAMPTZ | YES | source_70 |

主键：id；唯一键：无额外普通唯一键
外键：无
索引：kind,status
- A仅创建user；owner/service不得由普通账户转换
- auth_epoch及permission_epoch非负；仅安全事实更新
- 状态候选 active/disabled；未来状态不自动放行

## accounts（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| public_handle | TEXT | NO | source_70 |
| status | TEXT | NO | source_70 |
| registered_at | TIMESTAMPTZ | NO | source_70 |
| deletion_state | TEXT | NO | source_70 |

主键：id；唯一键：principal_id；public_handle
外键：principal_id → principals(id)
索引：status,registered_at
- principal.kind=user由命令守卫验证；公开句柄不含邮箱
- A只允许active及未申请删除状态；不实现删除流程

## auth_identities（existing_with_candidate_extension）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| provider_key | TEXT | NO | source_70 |
| issuer | TEXT | NO | source_70 |
| app_namespace | TEXT | NO | source_70 |
| subject_digest | BYTEA | NO | source_70 |
| subject_cipher | BYTEA | YES | source_70 |
| status | TEXT | NO | source_70 |
| verified_at | TIMESTAMPTZ | YES | source_70 |
| unlinked_at | TIMESTAMPTZ | YES | source_70 |
| normalization_version | TEXT | NO | new_candidate |

主键：id；唯一键：principal_id,id；issuer,app_namespace,subject_digest
外键：principal_id → principals(id)
索引：principal_id,status；principal_id,provider_key
- 标识键采用同一邮箱issuer/namespace，邮箱密码与OTP不得创建两个身份
- 规范化版本固定；历史记录禁止自动转让
- subject_cipher仅在受控必要时使用；禁止明文；active需verified_at

## auth_credentials（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| identity_id | UUID | YES | source_70 |
| kind | TEXT | NO | source_70 |
| secret_digest | BYTEA | YES | source_70 |
| public_key | BYTEA | YES | source_70 |
| secret_ref | TEXT | YES | source_70 |
| status | TEXT | NO | source_70 |
| last_used_at | TIMESTAMPTZ | YES | source_70 |
| revoked_at | TIMESTAMPTZ | YES | source_70 |
| metadata | JSONB | NO | source_70 |

主键：id；唯一键：principal_id,id
外键：principal_id → principals(id)；principal_id,identity_id → auth_identities(principal_id,id)
索引：principal_id,kind,status
- 部分唯一索引：identity_id WHERE kind=password AND status=active；A密码必须绑定身份
- secret_digest保存Argon2id PHC UTF-8字节，public_key/secret_ref为NULL；metadata仅注册KDF版本，不含秘密
- 密码哈希在锁外，锁后重新校验credential revision/status

## devices（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| device_key | TEXT | NO | source_70 |
| label | TEXT | NO | source_70 |
| platform | TEXT | NO | source_70 |
| last_seen_at | TIMESTAMPTZ | YES | source_70 |
| revoked_at | TIMESTAMPTZ | YES | source_70 |

主键：id；唯一键：principal_id,id；principal_id,device_key
外键：principal_id → principals(id)
索引：principal_id,last_seen_at
- 服务端随机设备标识；非身份凭据；不得用隐蔽设备指纹
- A缺设备标签时使用明确默认值，不假造真实硬件信息

## auth_sessions（existing_with_candidate_extension）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| device_id | UUID | NO | source_70 |
| audience | TEXT | NO | source_70 |
| identity_id | UUID | YES | source_70 |
| auth_epoch | BIGINT | NO | source_70 |
| permission_epoch | BIGINT | NO | source_70 |
| authenticated_at | TIMESTAMPTZ | NO | source_70 |
| expires_at | TIMESTAMPTZ | NO | source_70 |
| revoked_at | TIMESTAMPTZ | YES | source_70 |
| mfa_at | TIMESTAMPTZ | YES | source_70 |
| status | TEXT | NO | source_70 |
| last_activity_at | TIMESTAMPTZ | NO | new_candidate |
| csrf_digest | BYTEA | YES | new_candidate |

主键：id；唯一键：principal_id,id
外键：principal_id → principals(id)；principal_id,device_id → devices(principal_id,id)；principal_id,identity_id → auth_identities(principal_id,id)
索引：principal_id,status,expires_at；device_id,status
- expires_at固定authenticated_at+30d；last_activity_at不倒退且不晚于绝对截止
- 有效截止=min(absolute,last_activity+7d)；A audience=user，mfa_at=NULL
- CSRF绑定当前会话与当前刷新凭据，轮换时同事务更新摘要；撤销时清空；凭据非空仅active
- revision只随安全状态/CAS改变；活动时间刷新不增安全revision

## refresh_credentials（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| session_id | UUID | NO | source_70 |
| family_id | UUID | NO | source_70 |
| token_digest | BYTEA | NO | source_70 |
| parent_id | UUID | YES | source_70 |
| issued_at | TIMESTAMPTZ | NO | source_70 |
| expires_at | TIMESTAMPTZ | NO | source_70 |
| consumed_at | TIMESTAMPTZ | YES | source_70 |
| revoked_at | TIMESTAMPTZ | YES | source_70 |

主键：id；唯一键：principal_id,id；principal_id,session_id,family_id,id；token_digest；parent_id
外键：principal_id,session_id → auth_sessions(principal_id,id)；principal_id,session_id,family_id,parent_id → refresh_credentials(principal_id,session_id,family_id,id)
索引：family_id,issued_at；session_id,expires_at
- 每session只建一个family根：部分唯一session_id WHERE parent_id IS NULL；每family最多一未消耗未撤销记录：部分唯一family_id WHERE consumed_at IS NULL AND revoked_at IS NULL
- 消费旧记录后插新记录，同一事务；parent与child同主体/session/family
- expires_at不超过该次签发时session有效上界；校验时重新算当前截止；旧凭据重放撤销该会话而非其他设备

## access_credentials（new_candidate）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | new_candidate |
| created_at | TIMESTAMPTZ | NO | new_candidate |
| revision | BIGINT | NO | new_candidate |
| principal_id | UUID | NO | new_candidate |
| session_id | UUID | NO | new_candidate |
| token_digest | BYTEA | NO | new_candidate |
| issued_at | TIMESTAMPTZ | NO | new_candidate |
| expires_at | TIMESTAMPTZ | NO | new_candidate |
| auth_epoch | BIGINT | NO | new_candidate |
| permission_epoch | BIGINT | NO | new_candidate |
| audience | TEXT | NO | new_candidate |
| revoked_at | TIMESTAMPTZ | YES | new_candidate |

主键：id；唯一键：token_digest
外键：principal_id,session_id → auth_sessions(principal_id,id)
索引：session_id,expires_at；expires_at
- opaque 256bit随机秘密，仅存摘要；签发期限<=600s且不越session截止
- 每次请求重新核验当前会话/主体/epoch/audience；缓存不得作为最终授权事实

## auth_providers（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| provider_key | TEXT | NO | source_70 |
| protocol | TEXT | NO | source_70 |
| namespace | TEXT | NO | source_70 |
| status | TEXT | NO | source_70 |
| active_version | BIGINT | YES | source_70 |

主键：id；唯一键：provider_key,namespace
外键：id,active_version → auth_provider_versions(provider_id,version)
索引：status
- 13候选渠道仅两个合成能力test_ready；普通OTP登录独立关闭
- active_version必须对应自身版本；未知不开启

## auth_provider_versions（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| provider_id | UUID | NO | source_70 |
| version | BIGINT | NO | source_70 |
| config | JSONB | NO | source_70 |
| secret_ref | TEXT | YES | source_70 |
| readiness | TEXT | NO | source_70 |
| verified_at | TIMESTAMPTZ | YES | source_70 |

主键：id；唯一键：provider_id,version
外键：provider_id → auth_providers(id)
索引：provider_id,readiness
- 版本不可变；注册schema；secret_ref不是明文；真实外部密钥A禁用

## verification_challenges（existing_with_candidate_extension）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | YES | source_70 |
| purpose | TEXT | NO | source_70 |
| channel_key | TEXT | NO | source_70 |
| target_digest | BYTEA | NO | source_70 |
| challenge_digest | BYTEA | NO | source_70 |
| status | TEXT | NO | source_70 |
| attempts | INTEGER | NO | source_70 |
| policy_version | BIGINT | NO | source_70 |
| issued_at | TIMESTAMPTZ | NO | source_70 |
| expires_at | TIMESTAMPTZ | NO | source_70 |
| verified_at | TIMESTAMPTZ | YES | source_70 |
| consumed_at | TIMESTAMPTZ | YES | source_70 |
| normalized_target_cipher | BYTEA | YES | new_candidate |
| normalization_version | TEXT | NO | new_candidate |

主键：id；唯一键：无额外普通唯一键
外键：principal_id → principals(id)
索引：target_digest,purpose,issued_at；status,expires_at
- A预注册principal_id=NULL；purpose只注册，channel只已准合成邮箱；expires_at=issued_at+300s
- attempts 0..5；5错locked；低熵OTP使用独立HMAC密钥，绝非裸hash
- 旧挑战通过active指针失效；不反序锁旧行

## verification_deliveries（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| challenge_id | UUID | NO | source_70 |
| provider_version_id | UUID | NO | source_70 |
| attempt_no | INTEGER | NO | source_70 |
| external_id | TEXT | YES | source_70 |
| status | TEXT | NO | source_70 |
| requested_at | TIMESTAMPTZ | NO | source_70 |
| delivered_at | TIMESTAMPTZ | YES | source_70 |
| cost_minor | BIGINT | YES | source_70 |
| currency | TEXT | YES | source_70 |

主键：id；唯一键：challenge_id,attempt_no
外键：challenge_id → verification_challenges(id)；provider_version_id → auth_provider_versions(id)
索引：status,requested_at
- 投递意图先落库，锁外合成adapter；accepted不等于delivered
- unknown不盲重发；费用未知NULL；不存验证码或邮件正文

## registration_intents（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| challenge_id | UUID | NO | source_70 |
| verified_identity_digest | BYTEA | NO | source_70 |
| policy_version | BIGINT | NO | source_70 |
| status | TEXT | NO | source_70 |
| expires_at | TIMESTAMPTZ | NO | source_70 |
| confirmed_at | TIMESTAMPTZ | YES | source_70 |
| account_id | UUID | YES | source_70 |
| confirm_key | TEXT | YES | source_70 |
| confirm_hash | BYTEA | YES | source_70 |
| confirmation_receipt_id | UUID | YES | source_70 |

主键：id；唯一键：challenge_id
外键：challenge_id → verification_challenges(id)；account_id → accounts(id)；confirmation_receipt_id → command_receipts(id)
索引：status,expires_at；verified_identity_digest
- created必须有account_id/confirmed_at/receipt；其余不得有建号事实
- 确认载荷分域HMAC，不存明文；原证明链未到期且授权有效才返回安全回执

## purpose_tickets（new_candidate）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | new_candidate |
| created_at | TIMESTAMPTZ | NO | new_candidate |
| revision | BIGINT | NO | new_candidate |
| ticket_digest | BYTEA | NO | new_candidate |
| purpose | TEXT | NO | new_candidate |
| challenge_id | UUID | NO | new_candidate |
| intent_id | UUID | YES | new_candidate |
| verified_identity_digest | BYTEA | NO | new_candidate |
| principal_id | UUID | YES | new_candidate |
| audience | TEXT | NO | new_candidate |
| issued_at | TIMESTAMPTZ | NO | new_candidate |
| expires_at | TIMESTAMPTZ | NO | new_candidate |
| consumed_at | TIMESTAMPTZ | YES | new_candidate |
| revoked_at | TIMESTAMPTZ | YES | new_candidate |
| policy_version | BIGINT | NO | new_candidate |
| binding_hash | BYTEA | NO | new_candidate |

主键：id；唯一键：ticket_digest；challenge_id,purpose
外键：challenge_id → verification_challenges(id)；intent_id → registration_intents(id)；principal_id → principals(id)
索引：challenge_id,purpose；expires_at
- A仅registration_verify/registration_confirm；后者必须有intent，前者不得有intent；主体预注册可NULL
- expires_at<=原challenge截止且自身TTL不超过批准值；消费与转换同事务；不重新发秘密
- intent和challenge归属一致；verified_identity_digest、策略、audience同权威复核

## auth_target_guards（new_candidate）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | new_candidate |
| created_at | TIMESTAMPTZ | NO | new_candidate |
| revision | BIGINT | NO | new_candidate |
| target_digest | BYTEA | NO | new_candidate |
| purpose | TEXT | NO | new_candidate |
| active_challenge_id | UUID | YES | new_candidate |
| normalization_version | TEXT | NO | new_candidate |

主键：id；唯一键：target_digest,purpose
外键：active_challenge_id → verification_challenges(id)
索引：按主键/唯一键
- 每target稳定全局守卫purpose=__all__，禁止该行active指针；先全局后用途；每purpose唯一active指针
- 不得把__all__当实际业务用途；创建缺行用唯一键冲突后锁并重读

## auth_rate_attempts（new_candidate）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | new_candidate |
| created_at | TIMESTAMPTZ | NO | new_candidate |
| revision | BIGINT | NO | new_candidate |
| target_digest | BYTEA | NO | new_candidate |
| purpose | TEXT | NO | new_candidate |
| challenge_id | UUID | YES | new_candidate |
| kind | TEXT | NO | new_candidate |
| occurred_at | TIMESTAMPTZ | NO | new_candidate |
| request_fingerprint | BYTEA | YES | new_candidate |

主键：id；唯一键：无额外普通唯一键
外键：challenge_id → verification_challenges(id)
索引：target_digest,kind,occurred_at；target_digest,purpose,kind,occurred_at
- 发送预算只按issue首次接受登记，错误计数在业务拒绝前提交
- 滚动窗口(now-window,now]；不因新challenge重置；密码失败预算参数尚待实测，A须合成有界配置
- 不能把重复验证码猜测当幂等重试而免计数；verify每实际提交计数

## auth_registration_policy_guard（new_candidate）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | new_candidate |
| created_at | TIMESTAMPTZ | NO | new_candidate |
| revision | BIGINT | NO | new_candidate |
| current_policy_version | BIGINT | NO | new_candidate |
| active_legal_set_version | BIGINT | NO | new_candidate |
| active_legal_ids | JSONB | NO | new_candidate |
| registration_open | BOOLEAN | NO | new_candidate |

主键：id；唯一键：无额外普通唯一键
外键：无
索引：按主键/唯一键
- 候选单例守卫id固定且部署夹具只允许一行；active_legal_ids为UUID集合，服务层核对当前完整已发布版本
- 只合成开放策略；未实现邀请/审核拒绝；策略和协议发布共享守卫；A不实现后台编辑

## preauth_issue_receipts（new_candidate）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | new_candidate |
| created_at | TIMESTAMPTZ | NO | new_candidate |
| revision | BIGINT | NO | new_candidate |
| target_digest | BYTEA | NO | new_candidate |
| purpose | TEXT | NO | new_candidate |
| idempotency_key | TEXT | NO | new_candidate |
| request_hash | BYTEA | NO | new_candidate |
| challenge_id | UUID | NO | new_candidate |
| expires_at | TIMESTAMPTZ | NO | new_candidate |

主键：id；唯一键：target_digest,purpose,idempotency_key
外键：challenge_id → verification_challenges(id)
索引：expires_at
- 新增候选：预认证无actor不得造principal；与challenge和预算同事务
- 只返回challenge_id/state/expires_at安全投影，无秘密；不同hash拒绝；保留时间未冻结，不得允许过期键导致重复发送

## legal_documents（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| document_key | TEXT | NO | source_70 |
| version | BIGINT | NO | source_70 |
| content_ref | TEXT | NO | source_70 |
| content_hash | BYTEA | NO | source_70 |
| published_at | TIMESTAMPTZ | YES | source_70 |
| status | TEXT | NO | source_70 |

主键：id；唯一键：document_key,version
外键：无
索引：document_key,status
- 版本内容不可变；适用集合由策略守卫确定；content_ref经受控公开读取，不裸存储路径

## legal_acceptances（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_70 |
| created_at | TIMESTAMPTZ | NO | source_70 |
| revision | BIGINT | NO | source_70 |
| principal_id | UUID | NO | source_70 |
| document_id | UUID | NO | source_70 |
| accepted_at | TIMESTAMPTZ | NO | source_70 |
| method | TEXT | NO | source_70 |
| intent_id | UUID | YES | source_70 |

主键：id；唯一键：principal_id,id；principal_id,document_id
外键：principal_id → principals(id)；document_id → legal_documents(id)；intent_id → registration_intents(id)
索引：principal_id,accepted_at
- 同意不可任意改写；A与注册意图及真实新主体同事务

## command_receipts（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_75 |
| created_at | TIMESTAMPTZ | NO | source_75 |
| revision | BIGINT | NO | source_75 |
| actor_id | UUID | NO | source_75 |
| command_key | TEXT | NO | source_75 |
| idempotency_key | TEXT | NO | source_75 |
| request_hash | BYTEA | NO | source_75 |
| result_state | TEXT | NO | source_75 |
| aggregate_ref | UUID | YES | source_75 |
| new_revision | BIGINT | YES | source_75 |
| receipt_payload | JSONB | YES | source_75 |
| completed_at | TIMESTAMPTZ | YES | source_75 |

主键：id；唯一键：actor_id,command_key,idempotency_key
外键：actor_id → principals(id)
索引：actor_id,created_at
- 只真实actor；注册建号后关联主体；重查当前授权；安全投影，不返回秘密

## domain_outbox（source_existing）
| 字段 | PostgreSQL类型 | 可空 | 来源 |
|---|---|---|---|
| id | UUID | NO | source_75 |
| created_at | TIMESTAMPTZ | NO | source_75 |
| revision | BIGINT | NO | source_75 |
| event_id | UUID | NO | source_75 |
| producer_domain | TEXT | NO | source_75 |
| event_type | TEXT | NO | source_75 |
| schema_version | INTEGER | NO | source_75 |
| aggregate_kind | TEXT | NO | source_75 |
| aggregate_id | UUID | NO | source_75 |
| aggregate_revision | BIGINT | NO | source_75 |
| owner_scope_ref | UUID | YES | source_75 |
| correlation_id | UUID | YES | source_75 |
| causation_id | UUID | YES | source_75 |
| receipt_id | UUID | YES | source_75 |
| payload | JSONB | NO | source_75 |
| occurred_at | TIMESTAMPTZ | NO | source_75 |
| effective_at | TIMESTAMPTZ | YES | source_75 |
| publish_state | TEXT | NO | source_75 |
| published_at | TIMESTAMPTZ | YES | source_75 |

主键：id；唯一键：event_id
外键：receipt_id → command_receipts(id)
索引：publish_state,created_at；producer_domain,aggregate_id,aggregate_revision
- 仅AccountCreated和SessionRevoked适用已登记信封；事实/回执/outbox原子提交
- 不得发送OTP/password/token，A不发放礼包、不启用商业消费者；同会话重复撤销不再产生事件

## 新增工程选择（需豆包实施前对照审阅，不隐式冻结）
- DB-A01：auth_target_guards使用__all__全局哨兵与用途行；目标守卫可先建再锁。
- DB-A02：新增preauth_issue_receipts，避免无真实actor时污染command_receipts；确认回执另走registration_intents。
- DB-A03：CSRF摘要存session；每次refresh轮换时同事务更新；同源跨标签协调。
- DB-A04：auth_identities新增normalization_version；同邮箱两认证方式共用issuer/namespace与身份根。
- DB-A05：生产保留期限、密钥轮换、密码登录限流实际值、KDF容量、JSONB策略/事件完整注册schema仍待实测或独立批准。
