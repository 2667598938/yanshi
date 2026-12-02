# F2增量候选字段字典 v2.7.9

基线 f19df568d04da287dcc69a6975970c342a8dfb3d；原v2.7.8保持原样，八项意见已记录但未授权推送。字段类型、唯一键及FK为逻辑合同，不是DDL。所有新增记录的id、created_at、revision使用F2惯例；所有权需逐对象核验；DIGEST算法/编码与REGISTERED具体结构未核者不得开放。

## M01 任务拆分及义务承接（TX03）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| planning.task_split_records | new | id | UUID | 否 |
| planning.task_split_records | new | created_at | UTC | 否 |
| planning.task_split_records | new | revision | BIGINT | 否 |
| planning.task_split_records | new | account_id | UUID | 否 |
| planning.task_split_records | new | profile_id | UUID | 否 |
| planning.task_split_records | new | source_task_id | UUID | 否 |
| planning.task_split_records | new | draft_id | UUID | 否 |
| planning.task_split_records | new | receipt_id | UUID | 否 |
| planning.task_split_records | new | source_task_revision | BIGINT | 否 |
| planning.task_split_records | new | canonical_hash | DIGEST | 否 |
| planning.task_split_records | new | split_at | UTC | 否 |
| planning.obligation_parts | extend | part_key | TEXT | 否 |
| planning.obligation_parts | extend | parent_part_id | UUID | 是 |
| planning.obligation_parts | extend | split_record_id | UUID | 是 |
| planning.obligation_parts | extend | criteria_snapshot | TEXT | 是 |
| planning.obligation_parts | extend | retired_at | UTC | 是 |
| planning.planning_drafts | registered_payload | payload | REGISTERED | 否 |

**约束**：planning.task_split_records：draft_id、receipt_id分别唯一；source_task与profile同账户；一个草稿只应用一次；稳定记录不可改写；planning.obligation_parts：保留原(obligation_id,task_id)唯一；新增(obligation_id,part_key)唯一；parent同义务、无环；历史叶退役不删除；禁止复用已退役task承接不同叶；planning.planning_drafts：kind=task_split；绑定源任务/叶/证据/源版本/子项；hash由服务端生成

**不变量**：原义务分母固定；全部必要叶满足才兑现；未知标准不兑现；父任务被拆分后不可再次独立结算；实际专注证据不复制；取消不等于完成。

**转换**：preview→确认→锁原义务及叶→退役旧叶并建立承接→回执；重开重算当前投影。

**事件边界**：TaskSplitApplied仅正式拆分完成后；草稿无领域任务完成事件。

**阻断**：证据到叶的独立承接模型尚缺精确定义；旧数据part_key回填策略及有效叶检查待评审。

## M02 重复系列（TX03/TX17）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| planning.series_versions | extend | rule_schema_version | BIGINT | 否 |
| planning.series_occurrences | reuse | occurrence_key | TEXT | 否 |
| planning.series_occurrences | reuse | original_day | DATE | 否 |

**约束**：planning.series_versions：规则及模板不可变；保留(series_id,version)唯一；planning.series_occurrences：先复用原occurrence_key，以系列ID+原当地日期稳定编码；不新增同义original_local_key；唯一(series_id,occurrence_key)

**不变量**：只开放日期型候选；月末缺日显式跳过候选，不悄悄改日；已有实例改排期不换原键；有界物化，重复worker不生成两次。

**转换**：注册规则→预览→创建系列版本→有限物化；变更只作用合法未来实例。

**事件边界**：SeriesCreated仅持久化后；实例事件每稳定发生键唯一。

**阻断**：具体窗口/次数限制、日期时区版本及DST时间型策略未批准。

## M03 专注修订（TX04/TX16）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| focus.focus_candidates | extend | supersedes_fact_id | UUID | 是 |
| focus.focus_candidates | extend | source_session_revision | BIGINT | 是 |
| focus.focus_candidates | extend | source_fact_version | BIGINT | 是 |
| focus.focus_candidates | extend | evidence_schema_version | BIGINT | 否 |
| focus.focus_candidates | extend | request_hash | DIGEST | 否 |
| focus.focus_candidates | extend | adjudicated_at | UTC | 是 |
| focus.focus_candidates | extend | adjudication_receipt_id | UUID | 是 |

**约束**：focus.focus_candidates：修订时前三项必填且同session/account；保留(account_id,client_key)唯一；同键异hash冲突；终态裁决证据必有

**不变量**：旧有效事实在候选期间仍有效；有效区间半开且账号内不重叠；候选不能伪造在线资格；删除先权威门及墓碑，星光冲正按独立资格。

**转换**：提交候选→裁决（接受或拒绝）→接受才原子关闭旧有效区间并激活新事实。

**事件边界**：FocusFactRevised在真实当前事实变化后产生；删除须核定独立事件或change_kind，不自动发新未注册事件。

**阻断**：F2已有focus_sessions.current_fact_revision；须确认其指向同session的fact_version（非通用行revision），零秒事实及删除终态选择规则、留存、确认及真实并发未验。

## M04 严格模考离线候选（TX06）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| exam.exam_answer_candidates | new | id | UUID | 否 |
| exam.exam_answer_candidates | new | created_at | UTC | 否 |
| exam.exam_answer_candidates | new | revision | BIGINT | 否 |
| exam.exam_answer_candidates | new | account_id | UUID | 否 |
| exam.exam_answer_candidates | new | attempt_id | UUID | 否 |
| exam.exam_answer_candidates | new | item_id | UUID | 否 |
| exam.exam_answer_candidates | new | device_id | UUID | 否 |
| exam.exam_answer_candidates | new | client_op_id | TEXT | 否 |
| exam.exam_answer_candidates | new | request_hash | DIGEST | 否 |
| exam.exam_answer_candidates | new | claimed_writer_epoch | BIGINT | 否 |
| exam.exam_answer_candidates | new | client_observed_at | UTC | 否 |
| exam.exam_answer_candidates | new | server_received_at | UTC | 否 |
| exam.exam_answer_candidates | new | response | REGISTERED | 否 |
| exam.exam_answer_candidates | new | evidence_refs | REGISTERED | 否 |
| exam.exam_answer_candidates | new | related_answer_revision | BIGINT | 是 |
| exam.exam_answer_candidates | new | adjudication_state | TEXT | 否 |
| exam.exam_answer_candidates | new | adjudicated_at | UTC | 是 |
| exam.exam_answer_candidates | new | receipt_id | UUID | 是 |

**约束**：exam.exam_answer_candidates：UNIQUE(attempt_id,device_id,client_op_id)；receipt_id非空时唯一；attempt/account、device/account及item固定卷关系校验；禁止候选成为submission_answers来源

**不变量**：客户端申报时间不等于可信接收时间；终态仅rejected/retained_non_strict；已封存答卷及严格成绩不被候选改写；接管不延长截止。

**转换**：candidate.pending→rejected或retained_non_strict；正式考试独立。

**事件边界**：ExamAnswerCandidateRecorded/ExamAnswerCandidateResolved仅候选事实，不能触发正式评分。

**阻断**：固定卷题型schema、凭证、候选留存及截止竞争实测。

## M05 AI同意与外发（TX07/TX09/TX16）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| ai.ai_consent_records | new | id | UUID | 否 |
| ai.ai_consent_records | new | created_at | UTC | 否 |
| ai.ai_consent_records | new | revision | BIGINT | 否 |
| ai.ai_consent_records | new | principal_id | UUID | 否 |
| ai.ai_consent_records | new | audience | TEXT | 否 |
| ai.ai_consent_records | new | purpose | TEXT | 否 |
| ai.ai_consent_records | new | policy_version | BIGINT | 否 |
| ai.ai_consent_records | new | scope_hash | DIGEST | 否 |
| ai.ai_consent_records | new | receiver_version_id | UUID | 是 |
| ai.ai_consent_records | new | source_grant_id | UUID | 是 |
| ai.ai_consent_records | new | accepted_at | UTC | 否 |
| ai.ai_consent_records | new | revoked_at | UTC | 是 |
| ai.ai_consent_records | new | expires_at | UTC | 是 |
| ai.ai_consent_records | new | confirmation_receipt_id | UUID | 否 |
| ai.ai_context_grants | extend | scope_hash | DIGEST | 否 |
| ai.ai_context_grants | extend | consent_ref | UUID | 是 |
| ai.ai_memory_items | extend | consent_ref | UUID | 否 |

**约束**：ai.ai_consent_records：确认回执唯一；外发用途receiver必填；记忆保存不允许把receiver当隐式外发；source_grant只作可空历史引用，不能形成必填环；ai.ai_context_grants：本地授权可无外发同意；外发同意必须同主体/受众/用途/接收方及scope；ai.ai_memory_items：同principal及memory_save用途；旧数据无证据不能自动补同意

**不变量**：读取、记忆保存、外发三门独立；当前授权撤销阻断后续读取和外发；Owner不得凭后台身份读取任意私人数据；已发送数据不可承诺召回。

**转换**：单独同意→按用途授权→当前权限核验→外发；撤销门先于投影清理。

**事件边界**：同意记录与授权事件不得携带原文或秘密。

**阻断**：同意证据留存、接收方合同、旧记忆无同意迁移策略和授权线性化待核。

## M06 AI评分目的绑定（TX07/TX09/TX06）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| ai.ai_runs | extend | run_purpose | TEXT | 否 |
| ai.ai_runs | extend | purpose_schema_version | BIGINT | 否 |
| ai.ai_runs | extend | purpose_ref | REGISTERED | 否 |
| ai.ai_runs | extend | purpose_hash | DIGEST | 否 |
| ai.ai_quotes | extend | purpose_hash | DIGEST | 否 |

**约束**：ai.ai_runs：首期候选选择直接扩展run，不另建同义表；目的不可变；评分绑定已结束attempt、固定paper、submission、rubric及证据；ai.ai_quotes：报价与接受的run目的摘要一致；一般聊天目的另注册，旧报价不自动填充

**不变量**：真实已交付同目的Run才可形成评分草稿；保存建议不二次调用模型；正式评分通过原score.revise并重验；不得在严格考试期间返回本场答案。

**转换**：确定性报价→真实运行及交付→评分草稿→确认→独立考试评分修订。

**事件边界**：AI建议与ExamScoreRevised分离。

**阻断**：rubric权威版本、评分边界、quote与F0/计量缺口待核。

## M07 资料选区（TX17）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| material.material_extraction_versions | new | id | UUID | 否 |
| material.material_extraction_versions | new | created_at | UTC | 否 |
| material.material_extraction_versions | new | revision | BIGINT | 否 |
| material.material_extraction_versions | new | material_version_id | UUID | 否 |
| material.material_extraction_versions | new | extractor_key | TEXT | 否 |
| material.material_extraction_versions | new | extractor_version | TEXT | 否 |
| material.material_extraction_versions | new | source_content_hash | DIGEST | 否 |
| material.material_extraction_versions | new | normalization_version | BIGINT | 否 |
| material.material_extraction_versions | new | page_count | INTEGER | 是 |
| material.material_extraction_versions | new | state | TEXT | 否 |
| material.material_extraction_versions | new | extraction_digest | DIGEST | 是 |
| material.material_extraction_versions | new | object_ref | UUID | 是 |
| material.material_annotations | registered_payload | locator | REGISTERED | 否 |

**约束**：material.material_extraction_versions：同源版本、提取器版本及归一化版本唯一候选；ready须真实摘要与可授权派生对象；unknown不填伪内容；material.material_annotations：Page/Rect/TextRange三种；TextRange绑定extraction_version；作者与原资料拥有者可不同，必须当前授权

**不变量**：版本固定；码点半开区间；矩形范围合法；撤权阻断原文和外发。

**转换**：提取候选→真实提取/失败→受权选区；书签仅写本人注释。

**事件边界**：提取就绪不等于授权；书签事件不公开正文。

**阻断**：提取器、PDF页数、正文授权及跨主体归属策略。

## M08 同步快照（TX16/TX17）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| operations.sync_snapshot_bindings | new | id | UUID | 否 |
| operations.sync_snapshot_bindings | new | created_at | UTC | 否 |
| operations.sync_snapshot_bindings | new | revision | BIGINT | 否 |
| operations.sync_snapshot_bindings | new | request_id | UUID | 否 |
| operations.sync_snapshot_bindings | new | account_id | UUID | 否 |
| operations.sync_snapshot_bindings | new | device_id | UUID | 否 |
| operations.sync_snapshot_bindings | new | stream_key | TEXT | 否 |
| operations.sync_snapshot_bindings | new | permission_epoch | BIGINT | 否 |
| operations.sync_snapshot_bindings | new | committed_watermark | BIGINT | 否 |
| operations.sync_snapshot_bindings | new | scope_hash | DIGEST | 否 |
| operations.sync_snapshot_bindings | new | manifest_hash | DIGEST | 是 |
| operations.sync_snapshot_bindings | new | artifact_id | UUID | 是 |
| operations.sync_snapshot_bindings | new | expires_at | UTC | 是 |

**约束**：operations.sync_snapshot_bindings：request_id唯一；artifact归同request/account；ready必须有摘要与artifact；一个新快照生成新request

**不变量**：水位和内容同一一致性视图；GET不得产生下载授权；旧epoch拒绝；保留未提交队列并重新核验。

**转换**：request→固定一致视图→持久成品→当前鉴权读取。

**事件边界**：快照ready必须确有一致成品，不以请求受理代替。

**阻断**：数据库隔离/MVCC、提交水位和对象存储实际证明。

## M09 关系派生授权（TX13/TX16）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| social.share_grants | extend | provenance_kind | TEXT | 否 |
| social.share_grants | extend | provenance_ref | UUID | 是 |
| social.share_grants | extend | provenance_revision | BIGINT | 是 |

**约束**：social.share_grants：independent时ref/revision空；friendship/room_membership时非空且类型及受众对应；多依赖后续单独建模，不接受任意JSON授权

**不变量**：解除关系不必删除独立授权；拉黑优先于其他分享策略；房间解散立即拒绝新读/加入；不停止私人计时或删除个人事实。

**转换**：关系终态→同步权限门→幂等批次清理；当前授权逐次验证。

**事件边界**：关系终态事件只触发清理，不能代替实时撤权。

**阻断**：多主体锁图、独立授权受拉黑规则、连接撤权竞态。

## M10 续费报价（TX10/TX11/TX12）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| commerce.order_quotes | extend | purchase_purpose | TEXT | 否 |
| commerce.order_quotes | extend | target_subscription_id | UUID | 是 |
| commerce.order_quotes | extend | base_term_id | UUID | 是 |
| commerce.order_quotes | extend | base_subscription_revision | BIGINT | 是 |
| commerce.order_quotes | extend | base_term_revision | BIGINT | 是 |
| commerce.order_quotes | extend | proposed_start_at | UTC | 是 |
| commerce.order_quotes | extend | proposed_end_at | UTC | 是 |
| commerce.order_quotes | extend | anchor_snapshot | REGISTERED | 是 |
| commerce.order_quotes | extend | compatibility_policy_version | BIGINT | 是 |

**约束**：commerce.order_quotes：renew时订阅/term/revisions/起止/锚点/策略均非空；new/token_pack禁止伪续费引用；quote_hash覆盖目的及条款；原SKU唯一价格权威

**不变量**：报价不发额；服务期限不重叠；保护原公历锚点；迟到真付款不能吞款。

**转换**：报价→接受→真实付款→唯一履约→对应月发额。

**事件边界**：报价或付款受理不等于履约。

**阻断**：并发预约选择、已过期续费策略、差额、退款及真实渠道。

## M11 未来自动续费（TX10/TX11/TX12）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| commerce.auto_renew_mandates | new | id | UUID | 否 |
| commerce.auto_renew_mandates | new | created_at | UTC | 否 |
| commerce.auto_renew_mandates | new | revision | BIGINT | 否 |
| commerce.auto_renew_mandates | new | account_id | UUID | 否 |
| commerce.auto_renew_mandates | new | subscription_id | UUID | 否 |
| commerce.auto_renew_mandates | new | channel_id | UUID | 否 |
| commerce.auto_renew_mandates | new | provider_mandate_ref | TEXT | 否 |
| commerce.auto_renew_mandates | new | consent_version | BIGINT | 否 |
| commerce.auto_renew_mandates | new | terms_hash | DIGEST | 否 |
| commerce.auto_renew_mandates | new | price_snapshot_minor | BIGINT | 否 |
| commerce.auto_renew_mandates | new | currency | TEXT | 否 |
| commerce.auto_renew_mandates | new | sku_version_id | UUID | 否 |
| commerce.auto_renew_mandates | new | consented_at | UTC | 否 |
| commerce.auto_renew_mandates | new | state | TEXT | 否 |
| commerce.auto_renew_mandates | new | cancel_requested_at | UTC | 是 |
| commerce.auto_renew_mandates | new | provider_confirmed_canceled_at | UTC | 是 |

**约束**：commerce.auto_renew_mandates：渠道+外部签约引用唯一且保密；已确认取消需实际证据；价格快照非新价格权威

**不变量**：首期手动续费无真实mandate；取消请求不是已撤约；不截断已付期；不得迁移旧签约。

**转换**：首期manual/no_mandate；未来签约、撤约、未知查询独立。

**事件边界**：实际渠道确认才发取消成功。

**阻断**：独立渠道与法律证据，后续能力门，首期保持关闭。

## M12 偏好继承及CAS（TX17）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| profile.preference_values | alter-nullability | value | REGISTERED | 是 |

**约束**：profile.preference_values：explicit=true要求合法注册值（是否允许显式JSON null由注册键决定）；explicit=false使用SQL NULL作为继承标记；保留唯一(account_id,definition_id,scope_kind,scope_key)

**不变量**：缺行不等于revision=0；重置推进版本；旧离线值不能覆盖继承标记；显式false与继承不同。

**转换**：批量校验全部目标→按稳定键锁→原子重置→返回effective source。

**事件边界**：PreferenceReset仅真实生效，名称待字典核定。

**阻断**：SQL NULL与JSON null编码、CAS缺行守卫、具体白名单与锁范围。

## M13 类型化发布依赖（TX15）
| 实体 | 动作 | 字段 | 类型 | 可空 |
|---|---|---|---|---|
| operations.config_definitions | extend | validator_key | TEXT | 否 |
| operations.config_definitions | extend | validator_version | BIGINT | 否 |
| operations.config_definitions | extend | unit | TEXT | 是 |
| operations.config_definitions | extend | bounds_ref | UUID | 是 |
| operations.config_definitions | extend | dependency_schema_version | BIGINT | 否 |
| operations.release_domain_dependencies | new | id | UUID | 否 |
| operations.release_domain_dependencies | new | created_at | UTC | 否 |
| operations.release_domain_dependencies | new | revision | BIGINT | 否 |
| operations.release_domain_dependencies | new | release_id | UUID | 否 |
| operations.release_domain_dependencies | new | dependency_key | TEXT | 否 |
| operations.release_domain_dependencies | new | domain_key | TEXT | 否 |
| operations.release_domain_dependencies | new | ref_kind | TEXT | 否 |
| operations.release_domain_dependencies | new | ref_id | UUID | 否 |
| operations.release_domain_dependencies | new | ref_version | BIGINT | 否 |
| operations.release_domain_dependencies | new | ref_digest | DIGEST | 否 |
| operations.release_domain_dependencies | new | required_capability_ref | UUID | 是 |

**约束**：operations.config_definitions：注册验证器版本不可任意执行；依赖schema真实注册；实际默认值及数值未批准；operations.release_domain_dependencies：UNIQUE(release_id,dependency_key)；与release_items的依赖键全集合不重复；typed ref必须是注册域权威版本

**不变量**：发布指针是唯一入口；manifest覆盖config与领域依赖；真实ready证据不可缺；回滚新版本而不是回滚业务事实。

**转换**：draft→验证依赖和差异→批准hash→重验→CAS激活→监测。

**事件边界**：ReleaseActivated仅权威指针真实切换后。

**阻断**：跨域prepared proof/版本不可变、撤权及发布锁图未验。

