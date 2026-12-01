# F3→F2 数据模型候选回查
源 68a8279803bf0ec964a56b7ce3ed35bf020d2706；不改295表字典、不生成DDL。以下是已识别缺口及可选补法，必须评审后才能落实。

| 编号 | 权威域/现有表 | 缺口与建议 | 关键约束与准入 |
|---|---|---|---|
| M01 | planning.obligation_parts / planning_drafts | 关系表只有obligation_id/task_id，未表达分配权重及剩余义务证据。建议稳定part_key、source_task_revision、allocation_criteria/version，权重是否需要待确认 | 原始承诺固定；同一证据不得贡献两次；子任务时长不复制；验收公式与拆分/取消/重开一致后才启用 |
| M02 | planning.series_versions | recurrence候选已结构化，task_template及DST/缺失月日策略待定 | 唯一(series_id,occurrence_key)，改排期不变键；禁止无限物化 |
| M03 | focus_candidates | evidence可注册，须绑定supersedes_fact_id、source_revision、intervals、reason、adjudication receipt；不直接增字段前先比较JSON注册与独立列 | 旧有效事实保持直到新版本被接受；来源不升级；同账户有效区间非重叠；裁决同事务 |
| M04 | exam（新增逻辑候选exam_answer_candidates） | id, account_id, attempt_id, item_id, device_id, client_op_id, claimed_writer_epoch, client_observed_at, server_received_at, response, evidence_refs, adjudication_state, related_answer_revision, revision, adjudicated_at, receipt_id | UNIQUE(attempt_id,device_id,client_op_id)；复合归属、同固定卷item；无FK指向正式submission答案；禁止晚到覆写封存；候选留存及删除另评审 |
| M05 | ai_context_grants / ai_memory_items | scope_schema需注册目的、受权引用版本和外发接收方；memory consent_version需关联真实同意证据 | 最小范围；Owner独立principal；任何权限撤销在流和读之前生效；不得默认外发 |
| M06 | ai_runs / ai_proposal_versions | score-suggestion需要run目的、attempt固定引用、证据/评分规则版本与实际输出绑定 | 只有真实允许的已交付run结果可建建议草稿；不发第二次付费调用；人工确认成绩另命令 |
| M07 | material_annotations / material_versions | locator结构、文本层/提取版本、共享材料独立本人注释的跨主体引用授权 | 固定version与页范围；原文不覆盖；撤权阻断新摘录；无文本层则unknown |
| M08 | data_requests / export_artifacts | sync_snapshot kind的device、stream、permission_epoch、一致watermark及快照hash持久绑定；现有GET不得新建下载授权 | 一致性视图与提交水位同源；快照过期保留离线队列；另授权下载；不以预分配seq替代提交水位 |
| M09 | share_grants / friendships / rooms | 关系依赖来源及room级立即撤权guard缺明确登记 | 仅撤关系/房间依赖授权，独立授权按实际来源处理；私有学习时长不变；不能仅依赖异步清投影 |
| M10 | order_quotes / subscriptions | 续费目的、target_subscription_id、base_term_id/revisions、锁定proposed_start/end、anchor及兼容政策；选择扩展quote或专用binding | 真实付款后才唯一履约；同级顺延、历史不缩水；报价过期及并发续费冲突重新报价；不得在quote发额度 |
| M11 | subscriptions | future auto mandate需独立授权/渠道ID/同意版本/取消状态；当前手动不伪造取消 | 真实渠道撤约证据后才取消终态；unknown查单；不截断已付期 |
| M12 | preference_values | reset的显式继承标记、revision与不存在行的CAS需确定；安全偏好注册 | 重置不复活旧离线值，敏感隐私/认证不普通reset；本人设备/档案作用域核验 |
| M13 | release_items / config_definitions | typed_ref、依赖digest及验证器登记仍待评审；diff不泄密 | 激活同版本依赖，当前权限和就绪证据；不重复存领域权威 |

M04是候选新增逻辑实体而非已批准数据库表。M01–M13均未关闭；现有身份、支付、计量、授权竞态、迁移、灾备阻断继续保持。
