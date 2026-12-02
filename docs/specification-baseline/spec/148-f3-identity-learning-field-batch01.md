# 148 首批同名字段语义收口

远程固定HEAD与core/learning索引逐位置核对170处，53项操作，原候选列指纹c04e1c61一致。以下为评审候选，不等于正式冻结。剩余679处按后续切片处理；历史660处仍保留已有阻断。

| 分类 | 数量 |
| --- | --- |
| retained-candidate | 131 |
| root-corrected | 33 |
| blocked | 3 |
| derived | 3 |

| 操作 | 位置 | 原候选 | 权威候选 | 处置 | 字段专门约束 |
| --- | --- | --- | --- | --- | --- |
| identity.providers.list | response:/items/*/provider_key | auth_providers.provider_key | auth_providers.provider_key | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| identity.providers.list | response:/items/*/readiness | auth_provider_versions.readiness | auth_provider_versions.readiness | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| identity.challenge.issue | request:/purpose | verification_challenges.purpose | verification_challenges.purpose | retained-candidate | 按登记命令校验；不直接写原始列 |
| identity.challenge.issue | response:/challenge_id | verification_deliveries.challenge_id | verification_challenges.id | root-corrected | 发送记录是子行；没有发送行也不能伪造挑战不存在。 |
| identity.challenge.issue | response:/expires_at | verification_challenges.expires_at | verification_challenges.expires_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| identity.challenge.verify | response:/expires_at | verification_challenges.expires_at | candidate purpose-ticket.expires_at | blocked | 当前挑战expires_at并非91号用途票据expires_at；必须独立持久化及确认响应语义。 |
| identity.login | response:/session_id | refresh_credentials.session_id | auth_sessions.id | root-corrected | 不能用刷新凭据外键作为会话权威。 |
| identity.session.refresh | response:/session_id | refresh_credentials.session_id | auth_sessions.id | root-corrected | 凭据轮换不重建session。 |
| identity.recovery.initiate | response:/request_id | recovery_grants.request_id | recovery_requests.id | root-corrected | 恢复请求可在发放grant之前存在。 |
| identity.recovery.complete | path:/request_id | recovery_grants.request_id | recovery_requests.id | root-corrected | 锁请求根及对应grant，禁止用grant外键代替授权。 |
| identity.sessions.list | response:/items/*/authenticated_at | auth_sessions.authenticated_at | auth_sessions.authenticated_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| identity.sessions.list | response:/items/*/expires_at | auth_sessions.expires_at | auth_sessions.expires_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| identity.sessions.list | response:/items/*/status | auth_sessions.status | auth_sessions.status | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| identity.session.revoke | path:/session_id | refresh_credentials.session_id | auth_sessions.id | root-corrected | 按会话根鉴权和撤销。 |
| identity.bindings.list | response:/items/*/provider_key | auth_identities.provider_key | auth_identities.provider_key | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| identity.binding.add | response:/data/identity_id | auth_credentials.identity_id | auth_identities.id | root-corrected | 第三方身份未必有本地密码凭据。 |
| profile.home.get | response:/timezone | metric_snapshots.timezone | time_rule_versions.timezone | root-corrected | 选择当前档案有效时间规则，非任一统计快照的历史时区。 |
| profile.home.get | response:/components/*/as_of | metric_snapshots.as_of | component-specific authorized projection watermark | derived | 各组件实际水位；缺失为unknown，不能假装同步。 |
| profile.home.get | response:/as_of | metric_snapshots.as_of | common committed snapshot watermark or unknown | blocked | 需要一致查询计划；不能取任意单指标as_of。 |
| profile.experience.get | response:/version | studio_manifests.version | studio_manifests.version | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| profile.experience.get | response:/components/*/version | studio_manifests.version | component_registry.version | root-corrected | 组件版本独立于studio_manifests.version；实例绑定component_id。 |
| profile.onboarding.get | response:/state | onboarding_sessions.state | onboarding_sessions.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| profile.onboarding.get | response:/revision | onboarding_sessions.revision | onboarding_sessions.revision | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| profile.onboarding.get | response:/current_step | onboarding_sessions.current_step | onboarding_sessions.current_step | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.onboarding.apply | request:/title | study_profiles.title | study_profiles.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.onboarding.apply | request:/admissions_year | study_profiles.admissions_year | study_profiles.admissions_year | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.profiles.list | response:/items/*/title | study_profiles.title | study_profiles.title | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.profiles.list | response:/items/*/admissions_year | study_profiles.admissions_year | study_profiles.admissions_year | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.profiles.list | response:/items/*/state | study_profiles.state | study_profiles.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| profile.profile.create | request:/title | study_profiles.title | study_profiles.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.profile.create | request:/timezone | time_rule_versions.timezone | time_rule_versions.timezone | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.profile.create | request:/admissions_year | study_profiles.admissions_year | study_profiles.admissions_year | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.profile.create | response:/data/profile_id | time_rule_versions.profile_id | study_profiles.id | root-corrected | 创建档案根，不从规则子行反查。 |
| profile.profile.activate | response:/data/state | study_profiles.state | study_profiles.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| profile.target.adopt | path:/profile_id | goal_candidates.profile_id | study_profiles.id | root-corrected | 新档案可能尚无目标。 |
| profile.target.adopt | request:/offering_version_id | goal_candidates.offering_version_id | goal_candidates.offering_version_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.target.adopt | request:/custom_name | goal_candidates.custom_name | goal_candidates.custom_name | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.target.adopt | request:/is_primary | goal_candidates.is_primary | goal_candidates.is_primary | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.target.adopt | request:/target_score | goal_candidates.target_score | goal_candidates.target_score | retained-candidate | 按登记命令校验；不直接写原始列；分数精度及上限待核，不冻结 |
| profile.subjects.list | path:/profile_id | study_subjects.profile_id | study_profiles.id | root-corrected | 零科目也须授权档案根。 |
| profile.subjects.list | response:/items/*/name | study_subjects.name | study_subjects.name | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.subject.create | path:/profile_id | study_subjects.profile_id | study_profiles.id | root-corrected | 先授权根再生成科目。 |
| profile.subject.create | request:/name | study_subjects.name | study_subjects.name | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.subject.create | request:/exam_unit_id | study_subjects.exam_unit_id | study_subjects.exam_unit_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.subject.create | response:/data/revision | study_subjects.revision | study_subjects.revision | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| profile.preferences.get | query:/scope_kind | preference_values.scope_kind | preference_values.scope_kind | retained-candidate | 定位候选根后核验归属；不是授权凭证 |
| profile.preferences.get | query:/scope_key | preference_values.scope_key | preference_values.scope_key | retained-candidate | 定位候选根后核验归属；不是授权凭证 |
| profile.preferences.get | response:/items/*/definition_id | preference_values.definition_id | preference_values.definition_id | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.preferences.get | response:/items/*/value/schema_version | preference_definitions.schema_version | preference_definitions.schema_version | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| profile.preference.update | path:/definition_id | preference_values.definition_id | preference_definitions.id | root-corrected | 首次配置无preference_values子行。 |
| profile.preference.update | request:/scope_kind | preference_values.scope_kind | preference_values.scope_kind | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.preference.update | request:/scope_key | preference_values.scope_key | preference_values.scope_key | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.preference.update | request:/value/schema_version | preference_definitions.schema_version | preference_definitions.schema_version | retained-candidate | 按登记命令校验；不直接写原始列；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| profile.me.get | response:/account_id | public_profiles.account_id | accounts.id | root-corrected | 账户权威不依赖是否有公开档案。 |
| profile.me.get | response:/profile/account_id | public_profiles.account_id | public_profiles.account_id | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.me.get | response:/profile/nickname | public_profiles.nickname | public_profiles.nickname | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.me.get | response:/profile/avatar_id | public_profiles.avatar_id | public_profiles.avatar_id | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.public.get | response:/profile/nickname | public_profiles.nickname | public_profiles.nickname | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.public.get | response:/profile/avatar_id | public_profiles.avatar_id | public_profiles.avatar_id | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.public.update | request:/nickname | public_profiles.nickname | public_profiles.nickname | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.public.update | request:/avatar_id | public_profiles.avatar_id | public_profiles.avatar_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.vision.list | response:/items/*/title | vision_boards.title | vision_boards.title | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.vision.list | response:/items/*/motto | vision_boards.motto | vision_boards.motto | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.vision.save | request:/board_id | vision_images.board_id | vision_boards.id | root-corrected | 空愿景板存在且可编辑。 |
| profile.vision.save | request:/profile_id | vision_boards.profile_id | vision_boards.profile_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.vision.save | request:/title | vision_boards.title | vision_boards.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.vision.save | request:/motto | vision_boards.motto | vision_boards.motto | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.vision.save | response:/data/board_id | vision_images.board_id | vision_boards.id | root-corrected | 不要求有图片才能返回板ID。 |
| profile.milestones.list | query:/profile_id | personal_milestones.profile_id | personal_milestones.profile_id | retained-candidate | 定位候选根后核验归属；不是授权凭证 |
| profile.milestones.list | response:/items/*/source_status | personal_milestones.source_status | personal_milestones.source_status | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| profile.milestone.save | request:/profile_id | personal_milestones.profile_id | personal_milestones.profile_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.milestone.save | request:/title | personal_milestones.title | personal_milestones.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.milestone.save | request:/day | personal_milestones.day | personal_milestones.day | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| profile.milestone.save | request:/instant | personal_milestones.instant | personal_milestones.instant | retained-candidate | 按登记命令校验；不直接写原始列；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| profile.milestone.save | request:/timezone | personal_milestones.timezone | personal_milestones.timezone | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.milestone.save | request:/precision | personal_milestones.precision | personal_milestones.precision | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.milestone.save | response:/data/revision | personal_milestones.revision | personal_milestones.revision | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| profile.goals.daily.set | request:/profile_id | goal_daily_versions.profile_id | goal_daily_versions.profile_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.goals.daily.set | request:/study_day | goal_daily_versions.study_day | goal_daily_versions.study_day | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| profile.goals.daily.set | request:/subject_id | goal_daily_versions.subject_id | goal_daily_versions.subject_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| profile.goals.daily.set | request:/target_seconds | goal_daily_versions.target_seconds | goal_daily_versions.target_seconds | retained-candidate | 按登记命令校验；不直接写原始列；秒为单位，未知不填零，目标/计划/事实不互换 |
| profile.goals.daily.set | response:/data/revision | goal_daily_versions.revision | goal_daily_versions.revision | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| identity.deletion.request | response:/data/state | data_requests.state | data_requests.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| planning.plans.list | query:/profile_id | plans.profile_id | plans.profile_id | retained-candidate | 定位候选根后核验归属；不是授权凭证 |
| planning.plans.list | response:/items/*/kind | plans.kind | plans.kind | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| planning.plans.list | response:/items/*/start_day | plans.start_day | plans.start_day | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.plans.list | response:/items/*/end_day | plans.end_day | plans.end_day | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.plans.list | response:/items/*/state | plan_milestones.state | plans.status | root-corrected | 计划与里程碑不同状态机；若wire state保留需显式映射。 |
| planning.plan.create | request:/profile_id | plans.profile_id | plans.profile_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.plan.create | request:/title | plans.title | plans.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.plan.create | request:/kind | plans.kind | plans.kind | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.plan.create | request:/parent_id | plans.parent_id | plans.parent_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.plan.create | request:/start_day | plans.start_day | plans.start_day | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.plan.create | request:/end_day | plans.end_day | plans.end_day | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.plan.create | response:/data/revision | plans.revision | plans.revision | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| planning.baseline.lock | request:/scope_start | plan_baselines.scope_start | plan_baselines.scope_start | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.baseline.lock | request:/scope_end | plan_baselines.scope_end | plan_baselines.scope_end | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.baseline.lock | response:/data/baseline_id | plan_obligations.baseline_id | plan_baselines.id | root-corrected | 主键而非义务外键。 |
| planning.tasks.list | query:/profile_id | tasks.profile_id | tasks.profile_id | retained-candidate | 定位候选根后核验归属；不是授权凭证 |
| planning.tasks.list | query:/scheduled_day | tasks.scheduled_day | tasks.scheduled_day | retained-candidate | 定位候选根后核验归属；不是授权凭证；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.tasks.list | response:/items/*/title | tasks.title | tasks.title | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| planning.tasks.list | response:/items/*/subject_id | tasks.subject_id | tasks.subject_id | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| planning.tasks.list | response:/items/*/original_day | tasks.original_day | tasks.original_day | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.tasks.list | response:/items/*/scheduled_day | tasks.scheduled_day | tasks.scheduled_day | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.tasks.list | response:/items/*/due_at | tasks.due_at | tasks.due_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| planning.tasks.list | response:/items/*/completed_at | tasks.completed_at | tasks.completed_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| planning.tasks.list | response:/items/*/estimate_min | tasks.estimate_min | tasks.estimate_min | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；整数分钟预估，不作实际时长或义务权重 |
| planning.tasks.list | response:/items/*/state | tasks.state | tasks.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| planning.task.create | request:/profile_id | tasks.profile_id | tasks.profile_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.create | request:/title | tasks.title | tasks.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.create | request:/plan_id | tasks.plan_id | tasks.plan_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.create | request:/subject_id | tasks.subject_id | tasks.subject_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.create | request:/estimate_min | tasks.estimate_min | tasks.estimate_min | retained-candidate | 按登记命令校验；不直接写原始列；整数分钟预估，不作实际时长或义务权重 |
| planning.task.create | request:/scheduled_day | tasks.scheduled_day | tasks.scheduled_day | retained-candidate | 按登记命令校验；不直接写原始列；公历日期按对应时间规则，不能替代UTC瞬时 |
| planning.task.create | request:/due_at | tasks.due_at | tasks.due_at | retained-candidate | 按登记命令校验；不直接写原始列；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| planning.task.create | response:/data/task_id | task_events.task_id | tasks.id | root-corrected | 正式任务根，事件非唯一来源。 |
| planning.task.edit | path:/task_id | task_events.task_id | tasks.id | root-corrected | 任务根授权，不依赖历史事件。 |
| planning.task.edit | request:/title | tasks.title | tasks.title | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.edit | request:/criteria | tasks.criteria | tasks.criteria | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.edit | request:/estimate_min | tasks.estimate_min | tasks.estimate_min | retained-candidate | 按登记命令校验；不直接写原始列；整数分钟预估，不作实际时长或义务权重 |
| planning.task.reschedule | request:/due_at | tasks.due_at | tasks.due_at | retained-candidate | 按登记命令校验；不直接写原始列；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| planning.task.complete | path:/task_id | task_events.task_id | tasks.id | root-corrected | 任务根授权，不依赖历史事件。 |
| planning.task.complete | response:/data/state | tasks.state | tasks.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| planning.task.reopen | path:/task_id | task_events.task_id | tasks.id | root-corrected | 任务根授权，不依赖历史事件。 |
| planning.task.reopen | request:/reason | task_events.reason | task_events.reason | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.reopen | response:/data/state | tasks.state | tasks.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| planning.task.cancel | path:/task_id | task_events.task_id | tasks.id | root-corrected | 任务根授权，不依赖历史事件。 |
| planning.task.cancel | request:/reason | task_events.reason | task_events.reason | retained-candidate | 按登记命令校验；不直接写原始列 |
| planning.task.cancel | response:/data/state | tasks.state | tasks.state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.session.prepare | request:/policy_id | focus_sessions.policy_id | focus_sessions.policy_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.session.prepare | request:/subject_id | focus_sessions.subject_id | focus_sessions.subject_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.session.prepare | request:/task_id | focus_sessions.task_id | focus_sessions.task_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.session.prepare | request:/exam_attempt_id | focus_sessions.exam_attempt_id | focus_sessions.exam_attempt_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.session.prepare | request:/planned_seconds | focus_sessions.planned_seconds | focus_sessions.planned_seconds | retained-candidate | 按登记命令校验；不直接写原始列；秒为单位，未知不填零，目标/计划/事实不互换 |
| focus.lease.acquire | path:/session_id | focus_leases.session_id | focus_sessions.id | root-corrected | 首次获取租约时还没有lease。 |
| focus.lease.acquire | response:/data/expires_at | focus_leases.expires_at | focus_leases.expires_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.session.start | response:/data/started_at | focus_sessions.started_at | focus_sessions.started_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.lease.heartbeat | path:/session_id | focus_leases.session_id | focus_sessions.id | root-corrected | 锁session根及真实租约。 |
| focus.lease.heartbeat | request:/fence | focus_leases.fence | focus_leases.fence | retained-candidate | 按登记命令校验；不直接写原始列；精确整数线字符串，禁止浮点；不同版本语义不互换 |
| focus.lease.heartbeat | request:/device_id | focus_leases.device_id | focus_leases.device_id | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.lease.heartbeat | response:/data/expires_at | focus_leases.expires_at | focus_leases.expires_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.session.pause | path:/session_id | focus_segments.session_id | focus_sessions.id | root-corrected | 不依赖segments是否存在。 |
| focus.session.pause | request:/fence | focus_segments.fence | focus_leases.fence | root-corrected | 请求有效授权fence非历史区间nullable fence；确认非空约束。 |
| focus.session.pause | response:/data/phase | focus_sessions.phase | focus_sessions.phase | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.session.resume | path:/session_id | focus_segments.session_id | focus_sessions.id | root-corrected | 同上。 |
| focus.session.resume | request:/fence | focus_segments.fence | focus_leases.fence | root-corrected | 请求有效授权fence非历史区间。 |
| focus.session.resume | response:/data/phase | focus_sessions.phase | focus_sessions.phase | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.session.finish | request:/close_reason | focus_sessions.close_reason | focus_sessions.close_reason | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.session.finish | response:/data/fact_id | focus_accepted_intervals.fact_id | focus_fact_versions.id | root-corrected | 接受事实根，零区间/未知须明确状态。 |
| focus.current.get | response:/session/mode | focus_sessions.mode | focus_sessions.mode | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| focus.current.get | response:/session/phase | focus_sessions.phase | focus_sessions.phase | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.current.get | response:/session/authority_state | focus_sessions.authority_state | focus_sessions.authority_state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.current.get | response:/session/review_state | focus_sessions.review_state | focus_sessions.review_state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.current.get | response:/session/source_kind | focus_sessions.source_kind | focus_sessions.source_kind | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| focus.current.get | response:/session/started_at | focus_sessions.started_at | focus_sessions.started_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.current.get | response:/session/ended_at | focus_sessions.ended_at | focus_sessions.ended_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.history.list | query:/profile_id | focus_sessions.profile_id | focus_sessions.profile_id | retained-candidate | 定位候选根后核验归属；不是授权凭证 |
| focus.history.list | response:/items/*/mode | focus_sessions.mode | focus_sessions.mode | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM |
| focus.history.list | response:/items/*/phase | focus_sessions.phase | focus_sessions.phase | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.history.list | response:/items/*/authority_state | focus_sessions.authority_state | focus_sessions.authority_state | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；按该聚合专属状态机和当前条件解析，不接受任意状态字符串 |
| focus.history.list | response:/items/*/accepted_seconds | focus_fact_versions.accepted_seconds | focus_fact_versions.accepted_seconds | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；秒为单位，未知不填零，目标/计划/事实不互换 |
| focus.history.list | response:/items/*/started_at | focus_sessions.started_at | focus_sessions.started_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.history.list | response:/items/*/ended_at | focus_sessions.ended_at | focus_sessions.ended_at | retained-candidate | 按当前授权从指定聚合投影；不直接序列化ORM；UTC瞬时，未知保留null；服务端事实不接受客户端覆盖 |
| focus.candidate.submit | request:/client_key | focus_candidates.client_key | focus_candidates.client_key | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.candidate.submit | request:/source_kind | focus_candidates.source_kind | focus_candidates.source_kind | retained-candidate | 按登记命令校验；不直接写原始列 |
| focus.candidate.submit | request:/original_day | legacy_duration_estimates.original_day | focus_candidates.evidence.original_day (registered candidate schema) | blocked | legacy_duration_estimates只适用明确旧时长估计分支，不能作为所有候选日期。 |
| focus.candidate.submit | response:/data/candidate_id | focus_conflicts.candidate_id | focus_candidates.id | root-corrected | 无冲突的候选同样有ID。 |
| focus.conflict.resolve | request:/intervals/*/start_at | focus_accepted_intervals.start_at | candidate adjudication proposal.start_at → focus_accepted_intervals.start_at only after acceptance | derived | 请求不得直接写正式区间。 |
| focus.conflict.resolve | request:/intervals/*/end_at | focus_accepted_intervals.end_at | candidate adjudication proposal.end_at → focus_accepted_intervals.end_at only after acceptance | derived | 半开区间及重叠裁决，未通过不写。 |
| focus.conflict.resolve | response:/data/fact_id | focus_accepted_intervals.fact_id | focus_fact_versions.id | root-corrected | 事实根；不依赖子区间。 |

## 逐操作归属及守卫
| 操作 | 权威根 | 守卫 |
| --- | --- | --- |
| identity.providers.list | auth_providers/auth_provider_versions | 只返回当前受众可用供应商及真实就绪证据，未验渠道不可用，禁止密钥及内部端点。 |
| identity.challenge.issue | verification_challenges | 用途注册及限流、渠道归一化、摘要保存、真实发送；challenge建成不等于送达，失效策略未核。 |
| identity.challenge.verify | verification_challenges | 核验后只返回本用途证明的有效期；挑战期限不得被冒充为票据期限，消费与核验区分。 |
| identity.login | auth_sessions | 已核验证明与audience、device、principal绑定；不自动注册；刷新传输F0阻断。 |
| identity.session.refresh | auth_sessions | 锁真实会话及凭据族，校验epoch与撤销；旧凭据重放不签新会话，具体策略F0。 |
| identity.recovery.initiate | recovery_requests | 真实主体仅本人可信方式证明；公开响应防枚举；无可信渠道保持关闭。 |
| identity.recovery.complete | recovery_requests | 锁真实请求与一次性证明，重验主体、用途和当前安全策略；设密及撤权原子完成。 |
| identity.sessions.list | auth_sessions | 仅本人当前audience；状态从撤销/过期权威派生，不因清理任务滞后显示有效。 |
| identity.session.revoke | auth_sessions | 会话ID是权威根；本人权限、当前epoch；撤销同步生效，不能依赖异步推送。 |
| identity.bindings.list | auth_identities | 仅本人、最小渠道描述，禁止泄露subject_digest/cipher或验证凭据。 |
| identity.binding.add | auth_identities | 双证明及当前可信方式重验；唯一provider namespace subject，不按相同邮箱自动合并；高风险F0。 |
| profile.home.get | time_rule_versions/metric_snapshots | 当前学习档案时间规则决定查询时区；分组件水位，未证实时不拼成新鲜统一数据；轮播保护。 |
| profile.experience.get | studio_manifests/component_registry | 当前环境、受众、发布generation及注册组件版本分别核验；无授权组件不可见，核心保护槽不得移除。 |
| profile.onboarding.get | onboarding_sessions | 本人可恢复流程，不要求必须填写未知目标；current_step可空表示无当前步骤，不是假完成。 |
| profile.onboarding.apply | study_profiles | 本人确认采纳版本，允许未定年；不重复建档/奖励；默认值非强制。 |
| profile.profiles.list | study_profiles | 仅本人档案，历史归档可读；当前档案唯一，招生年未知保持null。 |
| profile.profile.create | study_profiles/time_rule_versions | 主体服务端注入，创建档案与首个时间规则原子；IANA时区校验，日期不作为瞬时值。 |
| profile.profile.activate | study_profiles | 锁账户当前档案集合；切换原子，历史档案保留；不改运行中专注/考试规则。 |
| profile.target.adopt | study_profiles/goal_candidates | 档案本人；官方版本引用与自定义候选按注册互斥规则，分数精度未批；唯一当前主目标且可多备选。 |
| profile.subjects.list | study_profiles/study_subjects | 先授权档案根，再读科目；无子项仍返回空集合，不以子项外键作为档案存在证明。 |
| profile.subject.create | study_profiles/study_subjects | 同档案归属、可用考试单元及去重；自定义科目不冒充官方单元。 |
| profile.preferences.get | preference_definitions/preference_values | 账号/档案/设备归属及注册scope；返回显式/继承来源，不把默认值写成个人偏好。 |
| profile.preference.update | preference_definitions/preference_values | 注册键+schema版本+逐对象CAS；缺失与继承区分，敏感配置在线；Registered仍阻断。 |
| profile.me.get | accounts/public_profiles | 本人账号ID来自真实账户，私人工作台与公开档案分离；头像引用当前权限。 |
| profile.public.get | public_profiles | 根据查看者、拉黑、隐私字段及公开许可裁剪；未授权字段不返回，不泄露账号内部ID。 |
| profile.public.update | public_profiles | 本人权限、头像授权及当前CAS；不允许通过公开资料修改认证标识。 |
| profile.vision.list | vision_boards | 本人私人愿景；素材授权与私人图像独立，motto可空。 |
| profile.vision.save | vision_boards | 先锁本人板根，再处理子图像，空板同样可保存；禁止越权挂图。 |
| profile.milestones.list | personal_milestones | 本人档案，官方、估计、自定义、未知分别显示；不默认考试日期。 |
| profile.milestone.save | personal_milestones | 日期/瞬时按precision互斥，未知不填假日期；官方来源不可由客户端伪造；时区版本保留。 |
| profile.goals.daily.set | goal_daily_versions | 本人档案及科目归属；版本追加，null未知不等于0目标；目标秒与实际时长分开。 |
| identity.deletion.request | data_requests | 本人step-up、scope和撤权；请求状态非完成；法定留存与删除分离，未核策略不得启用。 |
| planning.plans.list | plans | 仅本人档案，计划状态来自plans.status；不以里程碑状态代替计划。 |
| planning.plan.create | plans | 父子同档案且无环，日期区间有效；可无父级，创建不改旧承诺。 |
| planning.baseline.lock | plan_baselines | 确认hash绑定任务集合和当前版本；锁档案、计划、任务；新基线根即使无义务不靠子行返回ID；空基线策略待核。 |
| planning.tasks.list | tasks | 本人档案；排期过滤按有效时间规则；原承诺、当前排期、截止、完成和预估各自独立。 |
| planning.task.create | tasks | 主体、档案、计划及科目复合归属；服务端产生task_id与初始事件；不产生学习时长。 |
| planning.task.edit | tasks | 本人任务根及CAS；只改白名单标题/criteria/预估；不得直接改原承诺或已记录有效时长。 |
| planning.task.reschedule | tasks | 排期和截止独立，显式取消截止允许null，缺省不改；原定日/锁定基线不变。 |
| planning.task.complete | tasks | 合法状态+CAS、唯一执行组；服务端完成时刻；完成任务不产生有效专注事实。 |
| planning.task.reopen | tasks/task_events | 合法重开，保留原完成事件；原因记录在事件，统计按定义重算，不擦历史。 |
| planning.task.cancel | tasks/task_events | 合法取消，保留原承诺和历史，不通过删除提升兑现率；理由与事件绑定。 |
| focus.session.prepare | focus_sessions | 当前档案、任务、科目、考试归属；模式和policy就绪；计划秒不是实际秒；考试模式独立规则。 |
| focus.lease.acquire | focus_sessions/focus_leases | 锁账号epoch、租约、会话；设备和当前session匹配；接管明确确认；expires_at来自新租约。 |
| focus.session.start | focus_sessions | 当前主写权和状态；服务端时刻；重复同命令不创建重复区间，未启动不返回成功时间。 |
| focus.lease.heartbeat | focus_sessions/focus_leases | 当前auth session、device、fence及未过期租约；旧fence拒绝；续租不计学习秒。 |
| focus.session.pause | focus_sessions/focus_segments | 当前会话及有效租约，不把可空历史fence当有效输入；关闭活跃区间，不造秒。 |
| focus.session.resume | focus_sessions/focus_segments | 同pause，合法暂停后恢复，开启唯一新区间；不得回填断线时段。 |
| focus.session.finish | focus_sessions/focus_fact_versions | 当前租约和唯一结算；已接受区间派生时长，零区间也有明确事实或待裁决，不从子区间反查ID。 |
| focus.current.get | focus_sessions | 本人当前会话，phase/authority/review三状态独立；开始结束可空，不把镜像当主写权。 |
| focus.history.list | focus_sessions/focus_fact_versions | 历史事实版本按session当前fact指针；未知accepted_seconds保留null；来源与竞争资格分开。 |
| focus.candidate.submit | focus_candidates | 设备及幂等client_key、证据和原申报日期；候选不自动成为正式区间或激励，拒绝伪造来源。 |
| focus.conflict.resolve | focus_conflicts/focus_fact_versions | 本人受权裁决草稿及版本；输入区间仅候选，验证重叠和来源后原子替换旧事实；不信客户端合计。 |
