# F2 身份、档案及招生目录 · 字段字典
状态：Proposed（ENG-D01–06方向Approved）。55个候选逻辑表。所有字段默认NOT NULL，?为可空；公共字段及类型见69。字段逐项列明，物理列长度、枚举成员、保留期、约束实现及索引实测仍需冻结。无DDL。
## identity.principals
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| auth_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| disabled_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：kind,status。约束：kind=user/owner/service；用户与Owner独立主体，不从普通角色推导后台权限。

## identity.accounts
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| public_handle | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| registered_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| deletion_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：principal_id;public_handle。候选索引：status,registered_at。约束：仅user主体；删除后标识复用策略待核。

## identity.owner_accounts
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| display_name | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| mfa_ready | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：principal_id。候选索引：status。约束：仅owner主体；mfa_ready由有效凭据派生核验，不可手填绕过。

## identity.auth_identities
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| provider_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| issuer | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| app_namespace | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| subject_digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| subject_cipher | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| unlinked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：issuer,app_namespace,subject_digest。候选索引：principal_id,status;principal_id,provider_key。约束：同一外部身份不得同时属于多个主体；历史释放高风险门未核定；不自动按邮箱合并。

## identity.auth_credentials
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| identity_id | UUID | YES | FK→auth_identities.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| secret_digest | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| public_key | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| secret_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| last_used_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| metadata | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,kind,status。约束：按kind约束密码哈希/Passkey公钥/secret_ref互斥；禁止明文及Owner直接代设密码。

## identity.devices
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| device_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| label | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| platform | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| last_seen_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：principal_id,device_key。候选索引：principal_id,last_seen_at。约束：不是隐蔽指纹；设备被撤销不得恢复授权。

## identity.auth_sessions
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| device_id | UUID | NO | FK→devices.id |
| audience | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| identity_id | UUID | YES | FK→auth_identities.id |
| auth_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| authenticated_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| mfa_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,status,expires_at;device_id,status。约束：身份/设备同principal；audience与主体kind相容；未知身份来源明确。

## identity.refresh_credentials
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| session_id | UUID | NO | FK→auth_sessions.id |
| family_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| token_digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| parent_id | UUID | YES | FK→refresh_credentials.id |
| issued_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| consumed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：token_digest。候选索引：family_id,issued_at;session_id,expires_at。约束：轮换与重放撤销同事务；不保存明文。

## identity.auth_providers
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| provider_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| protocol | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| namespace | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| active_version | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：provider_key,namespace。候选索引：status。约束：计划13渠道与真实就绪分离。

## identity.auth_provider_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| provider_id | UUID | NO | FK→auth_providers.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| config | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| secret_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：provider_id,version。候选索引：provider_id,readiness。约束：受控配置及实际验证，未验证不可用；secret_ref非明文。

## identity.verification_challenges
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | YES | FK→principals.id |
| purpose | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| channel_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| challenge_digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| attempts | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| issued_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| consumed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：target_digest,purpose,issued_at;status,expires_at。约束：未注册可无主体；核验不等于注册；限流/TTL待核；敏感摘要隔离。

## identity.verification_deliveries
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| challenge_id | UUID | NO | FK→verification_challenges.id |
| provider_version_id | UUID | NO | FK→auth_provider_versions.id |
| attempt_no | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| external_id | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| requested_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| delivered_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| cost_minor | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：challenge_id,attempt_no。候选索引：status,requested_at。约束：发送/送达/核验分开；实际费用未知不填0。

## identity.legal_documents
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| document_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| content_ref | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| content_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| published_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：document_key,version。候选索引：document_key,status。约束：版本不可变；协议同意引用精确版本。

## identity.registration_intents
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| challenge_id | UUID | NO | FK→verification_challenges.id |
| verified_identity_digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| confirmed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| account_id | UUID | YES | FK→accounts.id |
| confirm_key | TEXT | YES | 仅验证后的意图可用；意图内幂等键 |
| confirm_hash | BYTEA | YES | 最终注册确认载荷hash |
| confirmation_receipt_id | UUID | YES | FK→command_receipts.id |

业务唯一键：challenge_id。候选索引：status,expires_at;verified_identity_digest。约束：本人确认前不建号；created时account_id必有；同一challenge唯一注册意图；确认事务锁intent/challenge/身份唯一键；已消费证明仅允许同一受控意图授权查询回执，不返回原刷新令牌或凭据；创建主体后将回执关联该主体，禁止用未认证客户端伪造actor。

## identity.legal_acceptances
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| document_id | UUID | NO | FK→legal_documents.id |
| accepted_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| method | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| intent_id | UUID | YES | FK→registration_intents.id |

业务唯一键：principal_id,document_id。候选索引：principal_id,accepted_at。约束：同意证据不可任意改写。

## identity.auth_admission_grants
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| code_digest | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| scope | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| max_uses | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| used_count | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：code_digest。候选索引：kind,status,expires_at。约束：注册资格独立于房间码/商业券；部分唯一仅非空摘要。

## identity.admission_redemptions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| grant_id | UUID | NO | FK→auth_admission_grants.id |
| intent_id | UUID | NO | FK→registration_intents.id |
| account_id | UUID | NO | FK→accounts.id |
| used_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：grant_id,intent_id。候选索引：account_id,used_at。约束：核销与建号原子；重复重放不消耗次数。

## identity.recovery_requests
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| requested_by | UUID | YES | FK→principals.id |
| method | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| proof_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| credential_id | UUID | YES | FK→auth_credentials.id |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| reviewed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,status;status,created_at。约束：无可信渠道及跨账户身份释放未核定保持关闭。

## identity.recovery_grants
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| request_id | UUID | NO | FK→recovery_requests.id |
| grant_digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| purpose | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| issued_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| consumed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：grant_digest。候选索引：request_id,expires_at。约束：一次性；凭证不进入日志/AI。

## identity.recovery_reviews
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| request_id | UUID | NO | FK→recovery_requests.id |
| reviewer_id | UUID | NO | FK→principals.id |
| decision | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reviewed_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：request_id,reviewer_id。候选索引：request_id,reviewed_at。约束：独审资格待核；不伪造第二人。

## identity.security_events
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| session_id | UUID | YES | FK→auth_sessions.id |
| event_type | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| result | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| device_class | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| coarse_region | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,occurred_at;event_type,occurred_at。约束：脱敏与留存待核；非隐蔽设备指纹。

## identity.roles
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| role_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| audience | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：role_key,audience。候选索引：status。约束：Owner与用户角色空间隔离。

## identity.permissions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| permission_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| resource_type | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| action_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：permission_key。候选索引：resource_type,action_key。约束：只注册可执行动作。

## identity.role_permissions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| role_id | UUID | NO | FK→roles.id |
| permission_id | UUID | NO | FK→permissions.id |

业务唯一键：role_id,permission_id。候选索引：permission_id。约束：角色许可非对象授权替代。

## identity.role_grants
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| role_id | UUID | NO | FK→roles.id |
| granted_by | UUID | NO | FK→principals.id |
| scope | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| valid_from | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,role_id,expires_at。约束：权限epoch随撤销更新；不自提权。

## profile.public_profiles
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| nickname | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| avatar_id | UUID | YES | FK→objects.id |
| signature | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| public_field_mask | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| visibility | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id。候选索引：visibility。约束：默认最小公开；昵称不唯一。

## profile.study_profiles
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| admissions_year | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| exam_stage | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| active_from | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| archived_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state。约束：同账号至多一个active，条件唯一。

## profile.time_rule_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| day_boundary_min | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| tzdb_version | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| effective_from | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：profile_id,version。候选索引：account_id,profile_id,effective_from。约束：IANA时区、边界及历史版本，默认值未核。

## profile.goal_candidates
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| offering_version_id | UUID | YES | FK→offering_versions.id |
| custom_name | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| priority | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| is_primary | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| target_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| adopted_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,priority。约束：每档案至多一个有效主目标；官方及自定义显式区分。

## profile.study_subjects
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| exam_unit_id | UUID | YES | FK→exam_units.id |
| name | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| color | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| sort_order | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,status,sort_order。约束：未分类不伪造科目；归档留历史。

## profile.personal_tags
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | YES | FK→study_profiles.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| name | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| normalized_name | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,kind,normalized_name。候选索引：account_id,kind,status。约束：私人标签不写公共分类。

## profile.onboarding_sessions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| flow_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| current_step | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| profile_id | UUID | YES | FK→study_profiles.id |
| draft_payload | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| applied_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state,created_at。约束：引导与档案就绪分离；完成幂等。

## profile.preference_definitions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| pref_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| value_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| allowed_scopes | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| merge_rule | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| safety_class | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：pref_key,schema_version。候选索引：pref_key。约束：只允许已注册偏好；权限、价格非普通偏好。

## profile.preference_values
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| definition_id | UUID | NO | FK→preference_definitions.id |
| scope_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scope_key | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| value | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| explicit | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,definition_id,scope_kind,scope_key。候选索引：account_id,scope_kind,scope_key。约束：account/profile/device作用域FK由专门命令核验；scope_key非空避免NULL唯一漏洞；scope_kind=account时scope_key=account_id；profile/device分别校验真实档案归属或account.principal_id对应设备；禁止通过scope切换覆盖隐私/计费。

## profile.vision_boards
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| motto | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| background_id | UUID | YES | FK→objects.id |
| visibility | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,created_at。约束：私人愿景非公共目录。

## profile.vision_images
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| board_id | UUID | NO | FK→vision_boards.id |
| object_id | UUID | NO | FK→objects.id |
| caption | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| sort_order | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：board_id,object_id。候选索引：board_id,sort_order。约束：素材授权；图片引用和对象权限分离。

## profile.personal_milestones
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| catalog_event_id | UUID | YES | FK→catalog_events.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| instant | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| precision | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_version | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| reminder_policy | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,day;profile_id,instant。约束：官方/估计/自定义/未知；日与瞬时精度互斥，不虚构日期。

## profile.milestone_template_adoptions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| template_version_id | UUID | NO | FK→template_versions.id |
| template_item_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| milestone_id | UUID | NO | FK→personal_milestones.id |

业务唯一键：profile_id,template_version_id,template_item_key。候选索引：milestone_id。约束：重复应用不重复创建。

## catalog.sources
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| source_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| uri | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| publisher | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| license_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：source_key。候选索引：status。约束：来源与使用授权独立。

## catalog.source_documents
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| source_id | UUID | NO | FK→sources.id |
| content_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| published_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| storage_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：source_id,content_hash。候选索引：source_id,published_at。约束：留证据定位，未知不造值。

## catalog.institutions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| stable_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| canonical_name | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：stable_key。候选索引：canonical_name,status。约束：不按名称唯一，代码命名空间另存。

## catalog.institution_identifiers
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| institution_id | UUID | NO | FK→institutions.id |
| namespace | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| external_code | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| valid_from | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| valid_to | DATE | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：namespace,external_code;institution_id。约束：同一有效命名空间代码不冲突；历史前导0保留。

## catalog.departments
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| institution_id | UUID | NO | FK→institutions.id |
| stable_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| name | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：institution_id,stable_key。候选索引：institution_id,status。约束：院系名称历史用版本证据。

## catalog.offerings
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| institution_id | UUID | NO | FK→institutions.id |
| department_id | UUID | YES | FK→departments.id |
| stable_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| admissions_year | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：stable_key。候选索引：institution_id,admissions_year。约束：单位/院系/年度等维度需校验；名称相同不可自动合并。

## catalog.catalog_releases
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| release_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| base_release_id | UUID | YES | FK→catalog_releases.id |
| manifest_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| published_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：release_key,version。候选索引：state,published_at。约束：可见指针单一；历史版本留存。

## catalog.offering_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| offering_id | UUID | NO | FK→offerings.id |
| release_id | UUID | NO | FK→catalog_releases.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| major_code | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| major_name | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| direction_code | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| direction_name | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| study_mode | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| exam_mode | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| category | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：offering_id,version。候选索引：release_id;offering_id。约束：未知字段为空并标证据状态；发布不改私人目标。

## catalog.exam_units
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| stable_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| code | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| namespace | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：stable_key。候选索引：namespace,code。约束：统考/自命题/版本不能按名字合并。

## catalog.exam_unit_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| unit_id | UUID | NO | FK→exam_units.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| year | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| syllabus_title | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| syllabus_uri | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| max_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| release_id | UUID | NO | FK→catalog_releases.id |

业务唯一键：unit_id,version。候选索引：release_id,unit_id。约束：仅大纲索引，不建教学库。

## catalog.offering_exam_units
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| offering_version_id | UUID | NO | FK→offering_versions.id |
| unit_version_id | UUID | NO | FK→exam_unit_versions.id |
| position | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| choice_group | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| required | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：offering_version_id,position,unit_version_id。候选索引：unit_version_id。约束：选考规则显式，不虚构固定科目数。

## catalog.classification_nodes
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| unit_version_id | UUID | NO | FK→exam_unit_versions.id |
| parent_id | UUID | YES | FK→classification_nodes.id |
| stable_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| sort_order | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：unit_version_id,stable_key。候选索引：unit_version_id,parent_id,sort_order。约束：同版本无环，仅分类索引。

## catalog.catalog_events
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| release_id | UUID | NO | FK→catalog_releases.id |
| institution_id | UUID | YES | FK→institutions.id |
| admissions_year | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| instant | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| precision | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：admissions_year,kind,day。约束：已核验来源/估计/未知分开。

## catalog.admission_rule_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| offering_version_id | UUID | NO | FK→offering_versions.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| formula_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| input_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| veto_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| rounding_rule | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：offering_version_id,version。候选索引：offering_version_id。约束：真实证据公式或个人模拟分开；未知不默认5:5。

## catalog.catalog_claims
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| release_id | UUID | NO | FK→catalog_releases.id |
| document_id | UUID | NO | FK→source_documents.id |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| field_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| value | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| locator | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| checked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：release_id,target_kind,target_ref,field_key。约束：类型化目标注册及证据定位；关键字段需人工核验。

## catalog.catalog_import_jobs
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| source_id | UUID | NO | FK→sources.id |
| input_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| dry_run | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| report_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| release_id | UUID | YES | FK→catalog_releases.id |

业务唯一键：source_id,input_hash,dry_run。候选索引：state,created_at。约束：只暂存，核对后发布；不得直接污染线上。

## profile.goal_daily_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| study_day | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| target_seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,study_day,version。约束：profile拥有原始目标版本，analytics仅引用与投影；科目NULL需分支唯一或规范key；已确认历史目标不随默认值更新。
