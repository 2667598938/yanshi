# 129 原39项AI工具最小输出候选

实际读取原39项工具注册及24项读取工具的原结果Schema叶路径。以下为模型可见字段上界，不是直接返回HTTP DTO，也不是最终最小DTO类型定义；默认仅内部使用，当前授权与外发同意可继续缩小。数组分页游标由工具运行时管理，不给模型直接使用；字段裁剪后必须保留未知状态，不把缺失值变成0。对他人房间状态默认去标识或聚合，无法保持语义时拒绝而非伪造。严格模考门、隐私撤销和Owner独立身份在所有工具入口执行。

| 工具 | 应用服务 | 类型 | 可见字段上界 | 守卫 |
| --- | --- | --- | --- | --- |
| user.catalog.search | catalog.institutions.list | read | /items/*/id,/items/*/canonical_name,/items/*/kind,/items/*/status,/release_id | 仅已发布证据，不外推招生概率 |
| user.catalog.compare | catalog.compare | read | /items/*/id,/items/*/major_code,/items/*/major_name,/items/*/direction_name,/items/*/evidence_state | 保留未知证据态 |
| user.profile.get | profile.profiles.list | read | /items/*/id,/items/*/title,/items/*/admissions_year,/items/*/state | 本人档案；最小必要标题外发需同意 |
| user.profile.subjects | profile.subjects.list | read | /items/*/id,/items/*/name,/items/*/status | 本人科目 |
| user.plans.list | planning.plans.list | read | /items/*/id,/items/*/title,/items/*/kind,/items/*/start_day,/items/*/end_day,/items/*/state | 计划标题外发需授权；不把估计当实际 |
| user.tasks.list | planning.tasks.list | read | /items/*/id,/items/*/title,/items/*/scheduled_day,/items/*/due_at,/items/*/estimate_min,/items/*/state | 不外发任务正文；估时未知保留null |
| user.focus.current | focus.current.get | read | /session/id,/session/mode,/session/phase,/session/accepted_seconds,/server_now | 无主写凭据；有效秒数与会话状态不同 |
| user.focus.history | focus.history.list | read | /items/*/id,/items/*/source_kind,/items/*/accepted_seconds,/items/*/started_at,/items/*/ended_at | 历史来源及事实版本语义仍阻断 |
| user.mistakes.list | review.mistakes.list | read | /items/*/id,/items/*/subject_id,/items/*/state,/items/*/evidence_level | 不自动外发错题正文、答案、图片 |
| user.review.queue | review.queue.get | read | /items/*/occurrence_id,/items/*/target_id,/items/*/due_at,/items/*/state | 不泄露答案或替代正式复习 |
| user.exam.papers | exam.papers.list | read | /items/*/paper_id,/items/*/version_id,/items/*/title,/items/*/scope_kind,/items/*/max_score,/items/*/duration_seconds,/items/*/evidence_state | 当前严格考试门优先 |
| user.exam.attempt | exam.attempt.get | read | /attempt/id,/attempt/kind,/attempt/state,/attempt/deadline_at,/attempt/total_score | 严格考试不提供本场答案，未知分数null |
| user.material.list | material.library.list | read | /items/*/id,/items/*/version_id,/items/*/title,/items/*/kind,/items/*/state | 不返回物理路径、文件字节或链接签名 |
| user.analytics.query | analytics.query | read | /items/*/metric_key,/items/*/version,/items/*/snapshot_id,/items/*/data_state,/items/*/value,/items/*/unit,/items/*/as_of,/watermark | 保留水位及未知；不虚构分母 |
| user.analytics.evidence | analytics.drilldown | read | /items/*/domain,/items/*/id,/items/*/revision,/items/*/contribution | 证据对象重新鉴权，不返回原文 |
| user.rooms.list | social.rooms.list | read | /items/*/id,/items/*/title,/items/*/room_kind,/items/*/state | 私密房不可枚举；标题需受权 |
| user.room.members | social.room.members.list | read | /items/*/online_state,/items/*/role | 默认仅聚合或受权去标识状态；不外发账号ID和昵称；成员级可识别输出另审 |
| user.wallet.summary | commerce.wallet.get | read | /scopes/*/scope_key,/scopes/*/available,/scopes/*/reserved,/as_of | 仅本人用途范围；不合并不可替代额度 |
| user.order.get | commerce.order.get | read | /order/id,/order/state,/order/payable_minor,/order/currency,/order/fulfillment_state | 不返回支付渠道原报文或订单号；履约投影待核 |
| user.preferences.get | profile.preferences.get | read | /items/*/value/schema_key,/items/*/effective_source | 默认不返回任意Registered.value，具体安全偏好白名单另核 |
| owner.metrics.query | operations.analytics.summary | read | /items/*/metric_key,/items/*/version,/items/*/data_state,/items/*/value,/items/*/unit,/items/*/as_of,/watermark | 脱敏聚合；小样本及下钻另授权 |
| owner.capabilities.list | operations.capabilities.list | read | /items/*/capability_key,/items/*/domain_key,/items/*/readiness,/items/*/risk_level | 不暴露秘密配置 |
| owner.config.list | operations.config.list | read | /items/*/config_key,/items/*/schema_version,/items/*/domain_key,/items/*/readiness | 不输出value、密钥引用及后台内部ID |
| owner.jobs.list | operations.jobs.list | read | /items/*/job_kind,/items/*/state,/items/*/attempts,/items/*/run_after | 默认不输出job_id或业务载荷；定位具体作业须独立授权 |
| user.profile.target.propose | profile.target.adopt | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.task.create.propose | planning.task.create | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.task.edit.propose | planning.task.edit | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.task.reschedule.propose | planning.task.reschedule | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.task.complete.propose | planning.task.complete | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.task.cancel.propose | planning.task.cancel | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.mistake.capture.propose | review.entry.capture | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.exam.prepare.propose | exam.paper.create | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.material.annotation.propose | material.annotation.create | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.cloze.create.propose | material.card.publish | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.report.create.propose | analytics.report.create | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| user.post.propose | content.publication.create | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| owner.policy.propose | operations.config.draft | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| owner.release.prepare.propose | operations.release.create | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |
| owner.studio.propose | operations.studio.draft | proposal | /proposal_id,/version_id,/canonical_hash,/state,/expires_at | 仅草稿；模型不可确认最终hash、发起支付或绕过Owner高风险专门审批；正式域命令由受权确认服务执行 |

39原工具仍禁用；新增23项保持v2.7.8独立合同及7项未闭合服务阻断。输出白名单不代替注册输入schema、字段级授权、真实运行或外发验证。
