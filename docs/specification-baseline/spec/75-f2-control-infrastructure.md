# F2 Owner控制面、附件、通知、同步及审计 · 字段字典
状态：Proposed（ENG-D01–06方向Approved）。47个候选逻辑表。所有字段默认NOT NULL，?为可空；公共字段及类型见69。字段逐项列明，物理列长度、枚举成员、保留期、约束实现及索引实测仍需冻结。无DDL。
## operations.capability_registry
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| capability_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| command_key | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| required_permission | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：capability_key。候选索引：domain_key,readiness。约束：真实注册能力，未实现不宣称可用。

## operations.config_definitions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| config_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| value_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| allowed_scopes | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| merge_rule | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| effective_mode | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| default_value | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：config_key,schema_version。候选索引：domain_key,readiness。约束：安全不变量不可关闭；secret仅引用。

## operations.config_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| definition_id | UUID | NO | FK→config_definitions.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| scope_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| value | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| value_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| author_id | UUID | NO | FK→principals.id |

业务唯一键：definition_id,scope_key,version。候选索引：definition_id,scope_key。约束：唯一权威键，发布后不可变。

## operations.release_bundles
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| environment | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| release_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| base_release_id | UUID | YES | FK→release_bundles.id |
| manifest_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scheduled_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| activated_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| rollback_of | UUID | YES | FK→release_bundles.id |

业务唯一键：environment,release_key。候选索引：environment,state,scheduled_at。约束：版本激活而非直接覆盖。

## operations.release_items
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| release_id | UUID | NO | FK→release_bundles.id |
| config_version_id | UUID | NO | FK→config_versions.id |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| dependency_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：release_id,config_version_id。候选索引：domain_key,dependency_key。约束：跨域依赖集合。

## operations.release_readiness
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| release_id | UUID | NO | FK→release_bundles.id |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| prepared_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| checked_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：release_id,domain_key。候选索引：state,checked_at。约束：实际就绪，不伪造跨服务原子。

## operations.release_approvals
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| release_id | UUID | NO | FK→release_bundles.id |
| actor_id | UUID | NO | FK→principals.id |
| approved_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| approved_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：release_id,actor_id,approved_hash。候选索引：release_id,expires_at。约束：hash/基线/权限/MFA重验。

## operations.active_release_pointers
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| environment | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scope_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| release_id | UUID | NO | FK→release_bundles.id |
| generation | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：environment,scope_key。候选索引：release_id。约束：原子切换兼容manifest；关键动作服务端核验。

## operations.segments
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| segment_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| rule_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：segment_key,version。候选索引：state。约束：合法分群、无敏感画像滥用。

## operations.rollout_assignments
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| segment_id | UUID | NO | FK→segments.id |
| experiment_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| bucket_no | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| assigned_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：principal_id,segment_id,experiment_key。候选索引：segment_id,bucket_no。约束：稳定分流，不任意换组。

## operations.page_registry
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| page_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| route_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| protected_slots | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| layout_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：page_key,version。候选索引：route_key,readiness。约束：必达入口及校园轮播/在线状态保护。

## operations.component_registry
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| component_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| props_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| allowed_actions | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| required_capabilities | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| states_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：component_key,version。候选索引：component_key,readiness。约束：不执行任意代码。

## operations.studio_manifests
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| page_id | UUID | NO | FK→page_registry.id |
| release_id | UUID | YES | FK→release_bundles.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| layout_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| manifest_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：page_id,version。候选索引：release_id,state。约束：同渲染器，仅已部署组件。

## operations.studio_component_instances
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| manifest_id | UUID | NO | FK→studio_manifests.id |
| component_id | UUID | NO | FK→component_registry.id |
| instance_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| slot_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| props | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| visibility_rule | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：manifest_id,instance_key。候选索引：manifest_id,slot_key,ordinal。约束：合法slot及安全属性。

## operations.studio_preview_sessions
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| manifest_id | UUID | NO | FK→studio_manifests.id |
| scenario_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| fixture_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,expires_at。约束：合成数据隔离，无真实付款/AI/通知。

## operations.template_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| template_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| payload_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：template_key,version。候选索引：kind,state。约束：计划/时间节点/习惯/引导/报告模板，领域校验。

## operations.work_items
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| subject_account_id | UUID | YES | FK→accounts.id |
| assignee_id | UUID | YES | FK→principals.id |
| priority | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| deadline_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| domain_receipt_id | UUID | YES | FK→command_receipts.id |

业务唯一键：source_kind,source_key。候选索引：assignee_id,state,deadline_at;state,created_at。约束：关闭工单不改变领域事实。

## operations.support_access_grants
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| work_item_id | UUID | NO | FK→work_items.id |
| actor_id | UUID | NO | FK→principals.id |
| target_account_id | UUID | NO | FK→accounts.id |
| field_scope | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：actor_id,expires_at;work_item_id。约束：最小目的/期限，非永久管理员权限。

## operations.audit_events
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| actor_id | UUID | YES | FK→principals.id |
| action_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| scope_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| before_digest | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| after_digest | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| risk_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| result | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| trace_id | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：actor_id,occurred_at;target_kind,target_ref,occurred_at。约束：追加脱敏，不含凭据及正文；留存待核。

## operations.background_jobs
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| job_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| dedupe_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| lease_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| run_after | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| lease_expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| attempts | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| payload_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：job_kind,dedupe_key。候选索引：state,run_after;state,lease_expires_at。约束：旧worker拒绝；未知先查。

## operations.job_attempts
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| job_id | UUID | NO | FK→background_jobs.id |
| attempt_no | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| lease_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| ended_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| error_class | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：job_id,attempt_no。候选索引：job_id,state。约束：失败回执及可重试性。

## operations.service_observations
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| service_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| observed_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| metric_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| watermarked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：service_key,observed_at。约束：未知不是健康。

## operations.incident_records
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| incident_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| severity | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| mitigated_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| resolved_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：incident_key。候选索引：state,started_at。约束：ack非恢复，真实证据。

## operations.emergency_switches
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| capability_id | UUID | NO | FK→capability_registry.id |
| scope_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| activated_by | UUID | NO | FK→principals.id |
| effective_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：capability_id,scope_key。候选索引：state,effective_at。约束：阻断新动作，保留已付查单退款及数据权利。

## operations.data_requests
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scope_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| manifest_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,kind,state。约束：导出、删除、导入分流程；本人权利免费。

## operations.data_request_items
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| request_id | UUID | NO | FK→data_requests.id |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| item_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| receipt_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| legal_hold_reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：request_id,domain_key,item_key。候选索引：state,created_at。约束：逐域真实回执，合法保留依据待核。

## operations.import_previews
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| request_id | UUID | NO | FK→data_requests.id |
| input_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| owner_binding_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| diff_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：request_id,state。约束：dry-run无事实写入；旧无归属明确确认。

## operations.export_artifacts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| request_id | UUID | NO | FK→data_requests.id |
| object_id | UUID | NO | FK→objects.id |
| manifest_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：request_id;account_id,expires_at。约束：下载再次鉴权；无凭据。

## operations.deletion_tombstones
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| object_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| deletion_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| deleted_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| reason_class | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_ref,domain_key,object_ref。候选索引：deleted_at。约束：最小不可逆标记；留存与匿名化政策待核；不保留私人正文。

## operations.backup_manifests
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| backup_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_watermark | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| manifest_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| taken_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：backup_key。候选索引：state,taken_at。约束：平台灾备非个人备份。

## operations.restore_drills
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| backup_id | UUID | NO | FK→backup_manifests.id |
| environment | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reconciliation_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：backup_id,state。约束：隔离恢复、账本及墓碑核验，差异阻断。

## attachment.objects
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| owner_principal_id | UUID | YES | FK→principals.id |
| storage_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| content_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| bytes_count | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| detected_mime | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| encrypted | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| scan_version | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| retired_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：storage_key。候选索引：owner_principal_id,state;state,created_at。约束：上传隔离，物理对象不直接授予访问；跨账号去重不泄露存在。

## attachment.upload_intents
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| object_id | UUID | NO | FK→objects.id |
| purpose | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| declared_bytes | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,state,expires_at。约束：尺寸/类型/哈希实际核验。

## attachment.object_references
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| object_id | UUID | NO | FK→objects.id |
| domain_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| owner_account_id | UUID | YES | FK→accounts.id |
| purpose | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：object_id,domain_key,target_kind,target_ref,purpose。候选索引：target_kind,target_ref;object_id,state。约束：类型化目标及归属验证；引用不是授权。

## attachment.download_grants
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| object_id | UUID | NO | FK→objects.id |
| reference_id | UUID | NO | FK→object_references.id |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：object_id,expires_at;principal_id,expires_at。约束：严格撤权用受控下载；签名直链不能保证立即撤销，限制用途/TTL待核。

## notification.notifications
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| dedupe_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| body_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| read_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,dedupe_key。候选索引：account_id,state,occurred_at。约束：站内消息非外部送达；锁屏隐私。

## notification.notification_deliveries
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| notification_id | UUID | NO | FK→notifications.id |
| channel_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| attempt_no | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| external_id | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| requested_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| sent_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：notification_id,channel_key,attempt_no。候选索引：state,requested_at。约束：尊重偏好及真实渠道状态；失败不回滚业务。

## notification.reminder_jobs
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| occurrence_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scheduled_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,source_kind,source_ref,occurrence_key。候选索引：state,scheduled_at。约束：日期变更取消旧提醒，去重。

## operations.command_receipts
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| actor_id | UUID | NO | FK→principals.id |
| command_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| idempotency_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| request_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| result_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| new_revision | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| receipt_payload | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：actor_id,command_key,idempotency_key。候选索引：actor_id,created_at。约束：同键同hash重放；回执重新鉴权，敏感正文外置。

## operations.domain_outbox
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| event_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| producer_domain | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| event_type | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_revision | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| owner_scope_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| correlation_id | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| causation_id | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | YES | FK→command_receipts.id |
| payload | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| effective_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| publish_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| published_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：event_id。候选索引：publish_state,created_at;producer_domain,aggregate_id,aggregate_revision。约束：与业务事实原子；至少一次交付；不可含秘密。

## operations.consumer_inbox
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| consumer_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| event_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| result_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| processed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：consumer_key,event_id。候选索引：consumer_key,result_state。约束：消费者效果与inbox原子；外部副作用需独立intent。

## operations.sync_stream_heads
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| stream_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| next_cursor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,stream_key。候选索引：account_id。约束：候选提交顺序锁；不可用预分配序列冒充提交水位。

## operations.sync_changes
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| stream_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| cursor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| aggregate_revision | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| change_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| event_id | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| recorded_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,stream_key,cursor。候选索引：account_id,stream_key,recorded_at。约束：删除墓碑/撤权；只授权增量，不存完整私密副本。

## operations.sync_devices
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| device_id | UUID | NO | FK→devices.id |
| stream_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| ack_cursor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| last_seen_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,device_id,stream_key。候选索引：account_id,last_seen_at。约束：设备授权核验，过旧游标回快照。

## operations.legacy_id_maps
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| source_system | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_table | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_owner_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_pk | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| target_subkey | TEXT | NO | 同源拆多个同类型目标的稳定子键；单一映射使用明确固定值 |

业务唯一键：source_system,source_table,source_owner_key,source_pk,target_kind,target_subkey。候选索引：target_kind,target_id。约束：迁移映射含原owner及稳定子键，不能按名字合并；同源多目标重跑使用同子键，多个源合并同一事实仅经明确对账与映射证据。

## operations.migration_runs
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| snapshot_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| mapping_version | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| manifest_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：snapshot_key,mapping_version;state。约束：两次dry-run需可复算，非实际执行。

## operations.migration_exceptions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| run_id | UUID | NO | FK→migration_runs.id |
| source_table | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_owner_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_pk | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| issue_code | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id,source_table,source_owner_key,source_pk,issue_code。候选索引：run_id,state。约束：缺证据隔离，不伪造数据。
