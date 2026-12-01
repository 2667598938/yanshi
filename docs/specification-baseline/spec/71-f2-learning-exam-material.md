# F2 计划、专注、错题、考试及资料 · 字段字典
状态：Proposed（ENG-D01–06方向Approved）。66个候选逻辑表。所有字段默认NOT NULL，?为可空；公共字段及类型见69。字段逐项列明，物理列长度、枚举成员、保留期、约束实现及索引实测仍需冻结。无DDL。
## planning.plans
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| parent_id | UUID | YES | FK→plans.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| start_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| end_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,start_day;profile_id,status。约束：允许独立任务；同档案无循环；日期范围合法。

## planning.plan_milestones
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| plan_id | UUID | NO | FK→plans.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| criteria | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| target_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：plan_id,target_day。约束：与个人时间节点引用可选；不生成假日期。

## planning.plan_baselines
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| plan_id | UUID | NO | FK→plans.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| locked_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| scope_start | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| scope_end | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：plan_id,version。候选索引：plan_id,locked_at。约束：原承诺冻结，统计历史as_of。

## planning.tasks
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| plan_id | UUID | YES | FK→plans.id |
| parent_id | UUID | YES | FK→tasks.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| criteria | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| estimate_min | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| original_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| scheduled_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| due_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| priority | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| archived_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| completed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,scheduled_day,state;plan_id,state;account_id,due_at。约束：原定日/排期/截止/完成分离；不确定估时NULL；parent无环；不得用状态覆盖事件。

## planning.plan_obligations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| baseline_id | UUID | NO | FK→plan_baselines.id |
| task_id | UUID | NO | FK→tasks.id |
| obligation_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| original_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| deadline | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| criteria_snapshot | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| weight | NUMERIC（精度待核） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：baseline_id,obligation_key。候选索引：task_id。约束：基线义务不随取消延期消失，权重候选。

## planning.obligation_parts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| obligation_id | UUID | NO | FK→plan_obligations.id |
| task_id | UUID | NO | FK→tasks.id |

业务唯一键：obligation_id,task_id。候选索引：task_id。约束：拆分原义务一次计数；子项满足才完成。

## planning.task_events
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| task_id | UUID | NO | FK→tasks.id |
| command_id | UUID | NO | FK→command_receipts.id |
| event_type | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| prior_state | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| new_state | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| prior_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| new_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| recorded_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| event_ordinal | INTEGER | NO | 同一task revision内稳定事件序号 |

业务唯一键：task_id,revision,event_ordinal。候选索引：task_id,occurred_at;account_id,occurred_at。约束：追加事件；完成不等于专注。

## planning.schedule_blocks
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| task_id | UUID | YES | FK→tasks.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| start_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| end_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| locked | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,start_at;task_id。约束：半开区间，活动锁定冲突事务检查。

## planning.availability_rules
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| rule_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| valid_from | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| valid_to | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,valid_from。约束：已配置预算与实际阻塞独立。

## planning.recurring_series
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| active_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,state。约束：稳定系列与实例。

## planning.series_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| series_id | UUID | NO | FK→recurring_series.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| rule_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| task_template | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| effective_from | DATE | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：series_id,version。候选索引：series_id,effective_from。约束：不修改已开始历史。

## planning.series_occurrences
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| series_id | UUID | NO | FK→recurring_series.id |
| series_version_id | UUID | NO | FK→series_versions.id |
| occurrence_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| original_day | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| task_id | UUID | YES | FK→tasks.id |
| exception_kind | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：series_id,occurrence_key。候选索引：task_id;series_id,original_day。约束：改排期不换原实例键。

## planning.planning_drafts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| base_revision | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| payload | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| payload_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state,created_at。约束：预览无写事实，确认CAS。

## focus.focus_policies
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| mode | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| rule_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：mode,version。候选索引：mode,status。约束：番茄/正倒计时/微起步/模考/休息，参数待核。

## focus.focus_sessions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| task_id | UUID | YES | FK→tasks.id |
| exam_attempt_id | UUID | YES | FK→exam_attempts.id |
| policy_id | UUID | NO | FK→focus_policies.id |
| time_rule_id | UUID | NO | FK→time_rule_versions.id |
| mode | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| phase | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| authority_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| review_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| planned_seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| ended_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| close_reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| current_fact_revision | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,started_at;account_id,phase;task_id;exam_attempt_id。约束：考试/任务关联非自动完成；状态维度分离。

## focus.focus_epochs
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| last_fence | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id。候选索引：account_id。约束：持久单调计数，不能因Redis清空回零。

## focus.focus_leases
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| session_id | UUID | NO | FK→focus_sessions.id |
| device_id | UUID | NO | FK→devices.id |
| auth_session_id | UUID | NO | FK→auth_sessions.id |
| fence | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| heartbeat_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| released_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,fence。候选索引：account_id,released_at,expires_at。约束：每账号最多一个未释放租约；过期接管需锁epoch和封存旧租约；device主体核验。

## focus.focus_segments
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| session_id | UUID | NO | FK→focus_sessions.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| segment_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| start_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| end_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| fence | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：session_id,ordinal。候选索引：session_id,start_at。约束：有效/暂停/不确定分离；区间不重叠。

## focus.focus_fact_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| session_id | UUID | NO | FK→focus_sessions.id |
| fact_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| review_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| accepted_seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| time_rule_id | UUID | NO | FK→time_rule_versions.id |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| recorded_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：session_id,fact_version。候选索引：account_id,recorded_at。约束：历史版本不可直接改；待裁决秒数不得混确认。

## focus.focus_accepted_intervals
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| fact_id | UUID | NO | FK→focus_fact_versions.id |
| session_id | UUID | NO | FK→focus_sessions.id |
| start_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| end_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| current_effective | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,start_at;fact_id。约束：当前有效区间禁止账号内重叠；历史版本保留但不纳入；候选排斥约束或锁验证。

## focus.focus_candidates
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| session_id | UUID | YES | FK→focus_sessions.id |
| client_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| device_id | UUID | YES | FK→devices.id |
| evidence | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| received_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,client_key。候选索引：account_id,status,received_at。约束：离线/手工/导入候选不能伪造在线。

## focus.focus_conflicts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| candidate_id | UUID | NO | FK→focus_candidates.id |
| conflicting_fact_id | UUID | YES | FK→focus_fact_versions.id |
| reason | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| resolved_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | YES | FK→command_receipts.id |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,status,created_at。约束：明确裁决不覆盖已确认事实。

## focus.focus_day_slices
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| fact_id | UUID | NO | FK→focus_fact_versions.id |
| time_rule_id | UUID | NO | FK→time_rule_versions.id |
| study_day | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| seconds | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| generation | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：fact_id,study_day,generation。候选索引：account_id,study_day,generation。约束：派生可重建；切片总秒与确认秒守恒。

## focus.legacy_duration_estimates
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| session_id | UUID | YES | FK→focus_sessions.id |
| original_day | DATE | YES | 按字段名及本表规则；JSON须注册schema |
| seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,original_day。约束：缺真实区间的旧数据独立，不造开始结束。

## review.problems
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| exam_item_id | UUID | YES | FK→paper_items.id |
| title | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| current_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,created_at。约束：私有原题身份；仅授权引用公共卷；exam_item_id通过试卷父级及公共批准或私有归属核验，撤权后的来源仅保留允许的事实。

## review.problem_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| problem_id | UUID | NO | FK→problems.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| stem | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| source_locator | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| source_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：problem_id,version。候选索引：problem_id,version。约束：原题文字或图至少其一，附件发布前验证。

## review.problem_images
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| problem_version_id | UUID | NO | FK→problem_versions.id |
| object_id | UUID | NO | FK→objects.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：problem_version_id,ordinal。候选索引：object_id。约束：多个图，按业务归属校验。

## review.answer_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| problem_version_id | UUID | NO | FK→problem_versions.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| answer | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| explanation | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| verification_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：problem_version_id,version。候选索引：problem_version_id。约束：AI解释标识；答案解析独立于真实作答。

## review.mistake_entries
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| problem_id | UUID | NO | FK→problems.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| answer_version_id | UUID | YES | FK→answer_versions.id |
| actual_response | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| reason_note | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| difficulty | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_level | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,state;subject_id,state。约束：私人错题条目，实际作答非参考答案。

## review.mistake_tags
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| entry_id | UUID | NO | FK→mistake_entries.id |
| tag_id | UUID | NO | FK→personal_tags.id |

业务唯一键：entry_id,tag_id。候选索引：tag_id。约束：错因及私人标签，多个引用不重复计数。

## review.mistake_books
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,state。约束：同条目可加入多本。

## review.mistake_book_items
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| book_id | UUID | NO | FK→mistake_books.id |
| entry_id | UUID | NO | FK→mistake_entries.id |

业务唯一键：book_id,entry_id。候选索引：entry_id。约束：成员关系不复制原题。

## review.review_policy_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| policy_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| algorithm | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| rule_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：policy_key,version。候选索引：policy_key,status。约束：固定/分级/自定义参数版本，适应策略另门。

## review.review_targets
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| mistake_id | UUID | YES | FK→mistake_entries.id |
| card_id | UUID | YES | FK→cloze_cards.id |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：mistake_id;card_id。约束：恰好一个目标；分别对非空列条件唯一；共用调度。

## review.review_cycles
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| target_id | UUID | NO | FK→review_targets.id |
| policy_id | UUID | YES | FK→review_policy_versions.id |
| custom_policy | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| ended_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：target_id,state。约束：每目标至多一个active/paused周期，重新加入新周期。

## review.review_occurrences
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| cycle_id | UUID | NO | FK→review_cycles.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| original_due_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| due_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：cycle_id,ordinal。候选索引：account_id,state,due_at;cycle_id,due_at。约束：同轮唯一；到期状态可派生；延期留事件。

## review.review_attempts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| target_id | UUID | NO | FK→review_targets.id |
| occurrence_id | UUID | YES | FK→review_occurrences.id |
| problem_version_id | UUID | YES | FK→problem_versions.id |
| card_version_id | UUID | YES | FK→cloze_versions.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| response | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| evidence | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| assistance | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| actual_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| received_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| focus_id | UUID | YES | FK→focus_sessions.id |
| adjudication | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：target_id,actual_at;occurrence_id,adjudication。约束：题/卡版本恰一；自由练习不推进正式轮。

## review.review_settlements
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| occurrence_id | UUID | NO | FK→review_occurrences.id |
| attempt_id | UUID | NO | FK→review_attempts.id |
| outcome | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| settled_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | NO | FK→command_receipts.id |

业务唯一键：occurrence_id;attempt_id。候选索引：account_id,settled_at。约束：正式接受结果唯一；修订另走补偿。

## review.review_schedule_events
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| cycle_id | UUID | NO | FK→review_cycles.id |
| occurrence_id | UUID | YES | FK→review_occurrences.id |
| event_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| prior_due | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| new_due | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：cycle_id,occurred_at。约束：延期/暂停/恢复/冲正可追溯。

## exam.papers
作用域：全局或跨主体受控。PK=id；私有卷按owner_account_id授权，公共卷按content批准版本授权。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| owner_account_id | UUID | YES | FK→accounts.id |
| profile_id | UUID | YES | FK→study_profiles.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| scope_kind | TEXT | NO | private/public；公共根可无普通用户owner |
| source_document_id | UUID | YES | FK→source_documents.id |
| exam_unit_version_id | UUID | YES | FK→exam_unit_versions.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| paper_year | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：owner_account_id,paper_year;subject_id;scope_kind,state;exam_unit_version_id。约束：单一试卷权威；private必须有owner_account_id；public不继承私人profile/subject，正式公共版本须有独立批准及合法来源；用户从公共卷创建个人尝试只引用固定paper_version_id，不复制成另一份公共真题权威；自建副本须显式私有来源，不全科教学库。

## exam.paper_versions
作用域：全局或跨主体受控。PK=id；权限通过所属papers及固定版本判定。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| paper_id | UUID | NO | FK→papers.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| max_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| duration_seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| scoring_policy | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| evidence_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：paper_id,version。候选索引：paper_id,state。约束：仅录分可未知满分；结构化考试必须正满分及合法规则；通过父级试卷校验归属/版本/授权；严格考试只返回允许的题面，答案/细则不随普通题目投影输出。

## exam.paper_sections
作用域：全局或跨主体受控。PK=id；权限通过所属papers及固定版本判定。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| paper_version_id | UUID | NO | FK→paper_versions.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| selection_rule | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：paper_version_id,ordinal。候选索引：paper_version_id。约束：选做约束明确；通过父级试卷校验归属/版本/授权；严格考试只返回允许的题面，答案/细则不随普通题目投影输出。

## exam.paper_items
作用域：全局或跨主体受控。PK=id；权限通过所属papers及固定版本判定。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| paper_version_id | UUID | NO | FK→paper_versions.id |
| section_id | UUID | YES | FK→paper_sections.id |
| parent_id | UUID | YES | FK→paper_items.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| prompt | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| max_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| answer_schema | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| scoring_rubric | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：paper_version_id,ordinal。候选索引：section_id;parent_id。约束：同版本父子题；公开答案不向严格考试泄露；通过父级试卷校验归属/版本/授权；严格考试只返回允许的题面，答案/细则不随普通题目投影输出。

## exam.paper_item_images
作用域：全局或跨主体受控。PK=id；权限通过所属papers及固定版本判定。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| item_id | UUID | NO | FK→paper_items.id |
| object_id | UUID | NO | FK→objects.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：item_id,ordinal。候选索引：object_id。约束：题图隔离与权限；通过父级试卷校验归属/版本/授权；严格考试只返回允许的题面，答案/细则不随普通题目投影输出。

## exam.exam_attempts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| paper_version_id | UUID | NO | FK→paper_versions.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| retry_index | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| deadline_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| started_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| submitted_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| timing_rule_version | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| write_epoch | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| writer_device_id | UUID | YES | FK→devices.id |
| current_score_version | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,started_at;paper_version_id,retry_index;account_id,state。约束：独立尝试，无两次上限；严格模式deadline必有；并发分配retry序号待核；paper_version_id可以引用已批准公共卷或本人的私人卷；开始时核验发布权限，历史尝试不自动获得后续下载/外发授权。

## exam.exam_answer_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| attempt_id | UUID | NO | FK→exam_attempts.id |
| item_id | UUID | NO | FK→paper_items.id |
| answer_revision | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| response | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| writer_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| received_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| client_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：attempt_id,item_id,answer_revision。候选索引：attempt_id,received_at。约束：题目属于固定卷；严格deadline前接受；item_id必须属于attempt固定paper_version；不能靠客户端传入另卷item。

## exam.exam_submissions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| attempt_id | UUID | NO | FK→exam_attempts.id |
| answer_manifest_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| submitted_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | NO | FK→command_receipts.id |

业务唯一键：attempt_id。候选索引：account_id,submitted_at。约束：交卷唯一，固定答案快照。

## exam.submission_answers
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| submission_id | UUID | NO | FK→exam_submissions.id |
| answer_id | UUID | NO | FK→exam_answer_versions.id |
| item_id | UUID | NO | FK→paper_items.id |

业务唯一键：submission_id,item_id。候选索引：answer_id。约束：明确封存答案版本，不读最新答案；answer_id必须属于该submission的attempt及同一item，封存精确版本。

## exam.exam_score_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| attempt_id | UUID | NO | FK→exam_attempts.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| total_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| max_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| scoring_source | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| comparability_key | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| confirmed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：attempt_id,version。候选索引：attempt_id,state。约束：完整/部分/待评不同；修订不写答案；未知非0。

## exam.exam_item_scores
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| score_version_id | UUID | NO | FK→exam_score_versions.id |
| item_id | UUID | NO | FK→paper_items.id |
| awarded_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| ai_suggested_score | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：score_version_id,item_id。候选索引：item_id。约束：客观规则/人工确认；AI建议非正式成绩；item_id必须属于评分版本对应attempt固定paper_version；跨卷分值拒绝。

## exam.exam_combinations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,state。约束：组合引用各尝试不重复成绩。

## exam.exam_combination_items
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| combination_id | UUID | NO | FK→exam_combinations.id |
| attempt_id | UUID | NO | FK→exam_attempts.id |

业务唯一键：combination_id,attempt_id。候选索引：attempt_id。约束：同尝试不重复。

## exam.admission_scenarios
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| rule_version_id | UUID | YES | FK→admission_rule_versions.id |
| custom_rule | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| inputs | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| result | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| result_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,created_at。约束：官方规则/自定义模拟显式；不等于录取。

## exam.transfer_watchlist
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| offering_version_id | UUID | YES | FK→offering_versions.id |
| custom_target | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| checked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| notes | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,state。约束：个人记录，不冒充官方申请状态。

## material.material_folders
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| parent_id | UUID | YES | FK→material_folders.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,parent_id。约束：同账号无环。

## material.materials
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | YES | FK→study_profiles.id |
| folder_id | UUID | YES | FK→material_folders.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| current_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,folder_id,state;subject_id。约束：私人默认；文件/链接/笔记。

## material.material_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| material_id | UUID | NO | FK→materials.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| object_id | UUID | YES | FK→objects.id |
| external_uri | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| text_body | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| source_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| content_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：material_id,version。候选索引：object_id。约束：按kind约束有效载荷；公开另走content。

## material.material_annotations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| version_id | UUID | NO | FK→material_versions.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| locator | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| body | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| color | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：version_id,created_at。约束：批注/书签锚定版本。

## material.reading_positions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| material_id | UUID | NO | FK→materials.id |
| version_id | UUID | NO | FK→material_versions.id |
| locator | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| updated_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,material_id。候选索引：account_id,updated_at。约束：阅读位置非学习时长。

## material.material_favorites
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| material_id | UUID | NO | FK→materials.id |

业务唯一键：account_id,material_id。候选索引：account_id,created_at。约束：私人收藏。

## material.cloze_cards
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | YES | FK→study_profiles.id |
| subject_id | UUID | YES | FK→study_subjects.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| current_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state。约束：卡组多个引用不复制复习。

## material.cloze_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| card_id | UUID | NO | FK→cloze_cards.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| material_version_id | UUID | YES | FK→material_versions.id |
| source_locator | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| prompt | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| match_rule | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：card_id,version。候选索引：material_version_id。约束：原文位置及版本，AI草稿确认后才建。

## material.cloze_blanks
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| card_version_id | UUID | NO | FK→cloze_versions.id |
| blank_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| answers | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| hint | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：card_version_id,blank_key;card_version_id,ordinal。候选索引：card_version_id。约束：多空稳定ID，候选答案结构化。

## material.card_decks
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state。约束：私人卡组。

## material.card_deck_items
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| deck_id | UUID | NO | FK→card_decks.id |
| card_id | UUID | NO | FK→cloze_cards.id |

业务唯一键：deck_id,card_id。候选索引：card_id。约束：多组引用不重复。

## material.cloze_attempt_parts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| attempt_id | UUID | NO | FK→review_attempts.id |
| blank_id | UUID | NO | FK→cloze_blanks.id |
| response | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| outcome | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| assistance | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：attempt_id,blank_id。候选索引：blank_id。约束：整卡正式结算归review。
