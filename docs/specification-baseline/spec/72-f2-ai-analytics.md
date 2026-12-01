# F2 AI运行、上下文、统计及报告 · 字段字典
状态：Proposed（ENG-D01–06方向Approved）。34个候选逻辑表。所有字段默认NOT NULL，?为可空；公共字段及类型见69。字段逐项列明，物理列长度、枚举成员、保留期、约束实现及索引实测仍需冻结。无DDL。
## ai.ai_providers
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| provider_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| protocol | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：provider_key。候选索引：state。约束：Owner统一接入。

## ai.ai_provider_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| provider_id | UUID | NO | FK→ai_providers.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| endpoint_ref | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| secret_ref | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| config_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：provider_id,version。候选索引：provider_id,readiness。约束：密钥引用，SSRF边界及真实验证。

## ai.ai_models
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| provider_id | UUID | YES | FK→ai_providers.id |
| model_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| route_class | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：provider_id,model_key;route_class,state。约束：本地模型provider可空；命名空间非空唯一需F2细化。

## ai.ai_model_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| model_id | UUID | NO | FK→ai_models.id |
| provider_version_id | UUID | YES | FK→ai_provider_versions.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| capabilities | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| limits | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：model_id,version。候选索引：model_id,readiness。约束：可验证能力，禁静默升档。

## ai.ai_tool_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| tool_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| request_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| result_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| allowed_audiences | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：tool_key,version。候选索引：tool_key,state。约束：只注册工具，权限由业务域校验。

## ai.ai_prompt_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| prompt_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| template | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| test_set_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：prompt_key,version。候选索引：prompt_key,state。约束：提示词非授权机制。

## ai.ai_route_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| route_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| routing_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：route_key,version。候选索引：route_key,state。约束：本地/指定/自动路由策略。

## ai.ai_conversations
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| title | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| audience | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| active_branch_id | UUID | YES | FK→ai_branches.id |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,created_at。约束：用户/Owner会话隔离，循环引用后续延迟校验。

## ai.ai_branches
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| conversation_id | UUID | NO | FK→ai_conversations.id |
| parent_branch_id | UUID | YES | FK→ai_branches.id |
| fork_message_id | UUID | YES | FK→ai_messages.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：conversation_id,created_at。约束：分支快照，不混迟到事件。

## ai.ai_messages
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| branch_id | UUID | NO | FK→ai_branches.id |
| parent_message_id | UUID | YES | FK→ai_messages.id |
| role | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| sequence | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| body_blocks | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：branch_id,sequence。候选索引：branch_id,created_at。约束：UTF-8结构块；终态独立。

## ai.ai_memory_items
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| body | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_message_id | UUID | YES | FK→ai_messages.id |
| consent_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,state。约束：长期记忆显式可控删除，不默认外发。

## ai.ai_context_grants
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| conversation_id | UUID | YES | FK→ai_conversations.id |
| scope_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| external_allowed | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,expires_at。约束：最小上下文及外发授权。

## ai.ai_runs
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| branch_id | UUID | NO | FK→ai_branches.id |
| request_message_id | UUID | YES | FK→ai_messages.id |
| output_message_id | UUID | YES | FK→ai_messages.id |
| quote_id | UUID | YES | FK→ai_quotes.id |
| context_grant_id | UUID | YES | FK→ai_context_grants.id |
| route_version_id | UUID | NO | FK→ai_route_versions.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| billing_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| worker_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| last_seq | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| terminal_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| cancellation_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：branch_id,state;principal_id,created_at;state,created_at。约束：同分支一个活跃run；Owner无用户钱包；EOF非成功。

## ai.ai_run_attempts
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| model_version_id | UUID | NO | FK→ai_model_versions.id |
| attempt_no | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| request_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| provider_request_id | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| dispatch_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| error_class | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id,attempt_no;request_key。候选索引：state,dispatch_at;run_id。约束：未知上游先核对，外部请求不持锁。

## ai.ai_run_events
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| seq | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| event_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| payload | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id,seq。候选索引：run_id,occurred_at。约束：语义事件持久化后发送；私密正文按权限及删除处理。

## ai.ai_tool_invocations
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| tool_version_id | UUID | NO | FK→ai_tool_versions.id |
| call_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| input_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| result_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | YES | FK→command_receipts.id |

业务唯一键：run_id,call_key。候选索引：run_id,state。约束：工具参数完整后校验；读/草稿/确认分开。

## ai.ai_proposals
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| current_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,state,expires_at。约束：正式写需确认最终版本。

## ai.ai_proposal_versions
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| proposal_id | UUID | NO | FK→ai_proposals.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| canonical_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| payload | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| impact_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：proposal_id,version。候选索引：proposal_id,version。约束：编辑勾选生成新hash，不能重用旧确认。

## ai.ai_proposal_items
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| version_id | UUID | NO | FK→ai_proposal_versions.id |
| item_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| group_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| command_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| target_revision | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| selected | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| payload | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：version_id,item_key。候选索引：version_id,group_key。约束：类型化目标，禁止任意SQL。

## ai.ai_confirmations
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| version_id | UUID | NO | FK→ai_proposal_versions.id |
| confirmation_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| confirmed_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | YES | FK→command_receipts.id |

业务唯一键：version_id。候选索引：principal_id,confirmed_at。约束：绑定最终集合与主体，MFA另校验。

## ai.ai_execution_receipts
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| confirmation_id | UUID | NO | FK→ai_confirmations.id |
| group_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| domain_receipt_id | UUID | YES | FK→command_receipts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：confirmation_id,group_key。候选索引：confirmation_id,state。约束：部分成功不重跑成功组。

## ai.ai_usage_observations
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| attempt_id | UUID | YES | FK→ai_run_attempts.id |
| invocation_id | UUID | YES | FK→ai_tool_invocations.id |
| observation_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| meter_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| quantity | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| certainty | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| observed_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id,observation_key。候选索引：run_id,meter_key。约束：上游累计usage只取可靠终值，未知不等于0。

## ai.ai_quality_cases
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| case_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| scenario | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| fixture_ref | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expected_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：case_key,version。候选索引：scenario,state。约束：独立验收集，非用户私密原文。

## ai.ai_quality_results
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| case_id | UUID | NO | FK→ai_quality_cases.id |
| model_version_id | UUID | YES | FK→ai_model_versions.id |
| prompt_version_id | UUID | YES | FK→ai_prompt_versions.id |
| result_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| measured_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：case_id,measured_at。约束：not_run与通过分开。

## analytics.metric_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| metric_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| unit | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| grain | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| formula_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| inclusion_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| null_semantics | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：metric_key,version。候选索引：metric_key,state。约束：唯一指标字典。

## analytics.projection_generations
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| projection_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| generation | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| input_watermark | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| validated_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| activated_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：projection_key,generation。候选索引：projection_key,state。约束：每投影单active；不得拼接代际。

## analytics.projection_cursors
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| generation_id | UUID | NO | FK→projection_generations.id |
| consumer_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_partition | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| watermark | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：generation_id,consumer_key,source_partition。候选索引：status。约束：已连续提交水位，缺口不跳过。

## analytics.metric_snapshots
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | YES | FK→study_profiles.id |
| generation_id | UUID | NO | FK→projection_generations.id |
| metric_id | UUID | NO | FK→metric_versions.id |
| scope_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| period_start | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| period_end | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| as_of | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| data_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| value | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| numerator | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| denominator | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,metric_id,period_start;generation_id。约束：未知/待同步与0分开；分母0不报比例。

## analytics.metric_fact_links
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| snapshot_id | UUID | NO | FK→metric_snapshots.id |
| source_domain | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| source_revision | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| contribution | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：snapshot_id,source_domain,source_ref,source_revision。候选索引：source_domain,source_ref。约束：类型化来源、授权下钻；删除传播。

## analytics.report_snapshots
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | YES | FK→study_profiles.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| period_start | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| period_end | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| as_of | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| scope_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| generation_id | UUID | NO | FK→projection_generations.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,kind,period_start。约束：报告默认私有，不能用历史绕过删除。

## analytics.report_metrics
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| report_id | UUID | NO | FK→report_snapshots.id |
| metric_snapshot_id | UUID | NO | FK→metric_snapshots.id |

业务唯一键：report_id,metric_snapshot_id。候选索引：metric_snapshot_id。约束：同账号同快照证据。

## analytics.reflections
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| report_id | UUID | YES | FK→report_snapshots.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| body | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| recorded_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,recorded_at。约束：手写反思与事实独立。

## analytics.goal_daily_versions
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

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,study_day,version。约束：逐日目标版本；科目NULL需分支唯一或规范key。

## analytics.diagnostic_observations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| report_id | UUID | YES | FK→report_snapshots.id |
| metric_snapshot_id | UUID | YES | FK→metric_snapshots.id |
| ai_run_id | UUID | YES | FK→ai_runs.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| hypothesis | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| suggestion | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| dismissed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,created_at。约束：事实、假设、建议分离；不造录取概率。
