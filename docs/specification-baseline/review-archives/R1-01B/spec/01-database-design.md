# R1-01B 数据库增量设计
基于原A 22表246字段，以下不替代A合同，均为候选；不执行DDL。

## recovery_requests · B1
来源：spec70_existing_plus_candidate
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| requested_by | UUID | YES |
| method | TEXT | NO |
| status | TEXT | NO |
| risk_level | TEXT | NO |
| proof_ref | TEXT | YES |
| credential_id | UUID | YES |
| expires_at | TIMESTAMPTZ | YES |
| reviewed_at | TIMESTAMPTZ | YES |
| completed_at | TIMESTAMPTZ | YES |
| identity_id | UUID | NO |
| challenge_id | UUID | YES |
| bound_credential_revision | BIGINT | NO |

PK: id；唯一键：principal_id,id; challenge_id
外键：principal_id → principals(id); requested_by → principals(id); principal_id,credential_id → auth_credentials(principal_id,id); principal_id,identity_id → auth_identities(principal_id,id); challenge_id → verification_challenges(id)
索引：principal_id,status; status,created_at
- 真实主体存在才建行，identity_id/challenge_id为候选增补；首期仅已有有效邮箱及密码凭据，credential_id/challenge_id必有且同主体；锁后复核bound_credential_revision
- 状态requested/verified/credential_issued/completed/expired/revoked/rejected；needs_review/failed只保留未启用状态；投递独立
- 完成必须同事务有grant消费、密码替换、auth_epoch及旧session撤销；旧请求通过主体锁/状态拒绝

## recovery_grants · B1
来源：spec70_existing_plus_candidate
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| request_id | UUID | NO |
| grant_digest | BYTEA | NO |
| purpose | TEXT | NO |
| issued_at | TIMESTAMPTZ | NO |
| expires_at | TIMESTAMPTZ | NO |
| consumed_at | TIMESTAMPTZ | YES |
| revoked_at | TIMESTAMPTZ | YES |
| bound_auth_epoch | BIGINT | NO |

PK: id；唯一键：principal_id,id; grant_digest; request_id
外键：principal_id → principals(id); principal_id,request_id → recovery_requests(principal_id,id)
索引：request_id,expires_at
- 唯一恢复授权权威；每请求一份grant，重发新请求；proof通过后challenge.verify签发此grant，不在purpose_tickets复制
- 高熵摘要、TTL≤10min且不超过请求及证明链截止；bound_auth_epoch新增候选；当前身份/凭据版本及当前recovery用途active_challenge_id须核对，重发旧grant即失效
- 消费与密码替换同事务；不返回普通登录token

## recovery_public_attempts · B1
来源：new_candidate
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| target_digest | BYTEA | NO |
| channel_key | TEXT | NO |
| request_hash | BYTEA | NO |
| idempotency_key | TEXT | NO |
| recovery_request_id | UUID | YES |
| challenge_id | UUID | NO |
| issued_at | TIMESTAMPTZ | NO |
| expires_at | TIMESTAMPTZ | NO |

PK: id；唯一键：target_digest,channel_key,idempotency_key; challenge_id; recovery_request_id
外键：recovery_request_id → recovery_requests(id); challenge_id → verification_challenges(id)
索引：expires_at; target_digest,issued_at
- 公开返回统一UUID请求句柄；真实记录时id=recovery_request_id，未知目标无真实主体/请求，仅合成无效挑战；公开响应形状/状态/时间预算一致
- 同键同载荷不重复发送；不同hash拒绝；伪挑战绝不能签发grant；不在公开回执泄露是否存在
- 新增候选，不把无账号目标写成假principal；限流/保留期和清理仍须冻结

## auth_step_up_tickets · B1/B2
来源：new_candidate
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| session_id | UUID | NO |
| identity_id | UUID | YES |
| credential_id | UUID | NO |
| purpose | TEXT | NO |
| audience | TEXT | NO |
| ticket_digest | BYTEA | NO |
| binding_hash | BYTEA | NO |
| auth_epoch | BIGINT | NO |
| permission_epoch | BIGINT | NO |
| credential_revision | BIGINT | NO |
| issued_at | TIMESTAMPTZ | NO |
| expires_at | TIMESTAMPTZ | NO |
| consumed_at | TIMESTAMPTZ | YES |
| revoked_at | TIMESTAMPTZ | YES |

PK: id；唯一键：ticket_digest
外键：principal_id → principals(id); principal_id,session_id → auth_sessions(principal_id,id); principal_id,identity_id → auth_identities(principal_id,id); principal_id,credential_id → auth_credentials(principal_id,id)
索引：principal_id,session_id,expires_at
- 与A的challenge必填purpose_tickets分开，单一step-up权威；普通用户证明当前有效可信方式，Owner需近期真实MFA
- 5分钟、绑定操作/对象/版本/新票据摘要，单次消费，session/audience/epoch/凭据版本重核
- 昂贵密码校验锁外；重新核对后发行，明文只一次返回；用户/Owner不得互用

## owner_accounts · B2
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| display_name | TEXT | NO |
| mfa_ready | BOOLEAN | NO |
| status | TEXT | NO |

PK: id；唯一键：principal_id
外键：principal_id → principals(id)
索引：status
- 只允许kind=owner；mfa_ready是有效凭据派生投影，绝非授权依据；无普通注册入口

## owner_webauthn_ceremonies · B2
来源：new_candidate
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| session_id | UUID | YES |
| password_credential_id | UUID | YES |
| password_revision | BIGINT | YES |
| purpose | TEXT | NO |
| rp_id | TEXT | NO |
| origin | TEXT | NO |
| challenge_digest | BYTEA | NO |
| proof_digest | BYTEA | NO |
| allowed_credential_id | UUID | YES |
| binding_hash | BYTEA | NO |
| auth_epoch | BIGINT | NO |
| permission_epoch | BIGINT | NO |
| issued_at | TIMESTAMPTZ | NO |
| expires_at | TIMESTAMPTZ | NO |
| consumed_at | TIMESTAMPTZ | YES |
| revoked_at | TIMESTAMPTZ | YES |

PK: id；唯一键：challenge_digest; proof_digest
外键：principal_id → principals(id); principal_id,session_id → auth_sessions(principal_id,id); principal_id,password_credential_id → auth_credentials(principal_id,id); principal_id,allowed_credential_id → auth_credentials(principal_id,id)
索引：principal_id,purpose,expires_at
- 候选密码+WebAuthn，校验challenge/origin/RP ID/hash/signature/UV/type及凭据归属；库不得手写密码学；签名计数异常按风险拒绝，不能假设所有设备计数递增
- 合成预置可信Owner与测试公钥；真实首次注册/丢失恢复不在B授权范围；无可用凭据拒绝
- 期限候选5分钟，绑定登录或明确高危操作；成功才产生Owner会话/step-up，重放拒绝

## recovery_reviews · deferred
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| request_id | UUID | NO |
| reviewer_id | UUID | NO |
| decision | TEXT | NO |
| evidence_ref | TEXT | YES |
| reason | TEXT | NO |
| reviewed_at | TIMESTAMPTZ | NO |

PK: id；唯一键：principal_id,id; request_id,reviewer_id
外键：principal_id → principals(id); principal_id,request_id → recovery_requests(principal_id,id); reviewer_id → principals(id)
索引：request_id,reviewed_at
- 独立人工高风险核验继续关闭；仅定义模型，不建伪第二管理员；独立审核资格与证据保留未冻结

## security_events · B1/B2
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| session_id | UUID | YES |
| event_type | TEXT | NO |
| result | TEXT | NO |
| device_class | TEXT | YES |
| coarse_region | TEXT | YES |
| occurred_at | TIMESTAMPTZ | NO |
| evidence_ref | TEXT | YES |

PK: id；唯一键：principal_id,id
外键：principal_id → principals(id); principal_id,session_id → auth_sessions(principal_id,id)
索引：principal_id,occurred_at; event_type,occurred_at
- 仅已知真实主体，匿名失败走安全聚合而非造principal；脱敏、无凭据/邮件/隐蔽指纹；主体安全审计不代替Owner跨主体操作审计

## roles · B2
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| role_key | TEXT | NO |
| audience | TEXT | NO |
| status | TEXT | NO |

PK: id；唯一键：role_key,audience
外键：无
索引：status
- Owner与User空间隔离；合成角色只给明确注册的动作

## permissions · B2
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| permission_key | TEXT | NO |
| resource_type | TEXT | NO |
| action_key | TEXT | NO |
| risk_level | TEXT | NO |

PK: id；唯一键：permission_key
外键：无
索引：resource_type,action_key
- 角色许可不代替对象授权

## role_permissions · B2
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| role_id | UUID | NO |
| permission_id | UUID | NO |

PK: id；唯一键：role_id,permission_id
外键：role_id → roles(id); permission_id → permissions(id)
索引：permission_id
- 仅配置已注册、相同audience适用动作；安全拒绝优先

## role_grants · B2
来源：spec70_existing
| 字段 | 类型 | 可空 |
|---|---|---|
| id | UUID | NO |
| created_at | TIMESTAMPTZ | NO |
| revision | BIGINT | NO |
| principal_id | UUID | NO |
| role_id | UUID | NO |
| granted_by | UUID | NO |
| scope | JSONB | NO |
| valid_from | TIMESTAMPTZ | NO |
| expires_at | TIMESTAMPTZ | YES |
| revoked_at | TIMESTAMPTZ | YES |

PK: id；唯一键：principal_id,id
外键：principal_id → principals(id); role_id → roles(id); granted_by → principals(id)
索引：principal_id,role_id,expires_at
- 对象scope注册Schema；起止半开；撤销同步permission_epoch；不自提权；合成预置需真实授权来源，不假造主体

## A表增量（待独立审阅）
- verification_challenges：扩展purpose到binding_new/recovery；绑定当前主体、用途、目标；recovery统一公开挑战形状，未知目标的挑战不可核验；recovery_dummy_challenge默认false，只有无资格的恢复挑战为true，true时principal_id须NULL；旧active指针失效，不锁反序旧行；新增字段：recovery_dummy_challenge
- purpose_tickets：新增binding_new；保留challenge FK及唯一键；必须绑定真实principal/audience=user，A注册用途规则不变；step-up和恢复grant不在此表存储；新增字段：无
- auth_credentials：B1新邮箱身份须用户设独立密码，不复制旧hash；旧凭据在换绑/解绑同事务撤销；B2 WebAuthn公钥COSE和注册metadata有独立schema，原始WebAuthn credential ID为非秘密二进制、只在受权验证流程使用；部分唯一索引webauthn_credential_id WHERE kind=webauthn AND webauthn_credential_id IS NOT NULL候选；新增字段：webauthn_credential_id
- auth_sessions：B2 Owner独立audience与设备；候选短时不发refresh，独立撤销支持接口；B1仅撤销目标身份关联会话，来源未知按保守策略；密码恢复全端撤销；新增字段：无
- auth_rate_attempts：共享A发码预算；新增recovery、binding、step_up失败类型，密码限流数值待实测；匿名不造主体；新增字段：无
- auth_identities：新增email第二身份候选、同账户历史原标识重验证路径未批准前关闭；全局唯一键保留，不删除历史行；不允许他人重绑历史标识；新增字段：无
## 尚未纳入完整字段合同
- work_items：Owner协助工单的正式权威；待对象范围、用户发起/创建、读撤销接口及审计合同核定，禁止B2实现假工单
- audit_events：跨主体Owner操作的独立审计；字段及访问留存需专门评审
