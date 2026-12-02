# 143 62工具及7专用服务合同
继承全部62个独立DTO，原Schema不静默修改。为7个缺完整服务者定义内部应用服务候选；名字不是已上线operationId，也不开放新增HTTP。全部disabled，权限、预算及外发必须通过真实验收。工具调用只读或生成草稿，正式写必须用户确认及真实领域应用服务。Owner只统计使用量与成本，不扣用户钱包。
| tool | 候选服务 | 权威 | 守卫 | 最小结果语义 | 负例 |
| --- | --- | --- | --- | --- | --- |
| user.time.now | clock.read_current | 可信服务端UTC时钟及有效time_rule_versions.timezone | 时钟读无业务写；请求timezone必须是合法IANA名称，未知或无档案明确错误/受控系统时区策略；不接受模型自报当前时间 | server_now局部DTO、UTC与local_date一致，记录时区库版本及来源 | 非法时区、时钟异常不返回伪日期 |
| user.goals.get | profile.goal_candidates.query | study_profiles.id/account_id; goal_candidates.profile_id/account_id, offering_version_id | 只读本人档案，目标版本引用真实已采纳目录；自定义来源标记；禁止把profile.revision当目标版本 | 稳定目标ID+实际版本证据；version字段具体口径待冻结 | 跨账户档案拒绝；未知证据不填verified |
| user.mistake.edit.propose | review.mistake_edit.prepare_proposal | mistake_entries.revision/account_id; personal_tags.account_id; mistake_tags relation候选 | 只准备note/tag白名单；空修改拒绝；预览固定源revision及选中字段，确认后专门edit命令 | 不改原题、答案或历史复习；正式服务未实现 | 跨档案tag拒绝，过期hash/旧revision拒绝 |
| owner.provider.health | ai.owner.provider_health.query | ai_providers/ai_provider_versions; service_observations; ai_quality_results | 独立Owner受众及scope；以已记录的观察/能力证据查询，禁止此读隐式触发外部收费验证 | readiness与health分离、unknown及watermark；无endpoint/secret | 无权或无观察值不伪造healthy |
| owner.moderation.queue | operations.moderation_queue.query | work_items.source_kind/source_key; reports/appeals/publications | 按登记kind/state和委派范围查询；最小metadata，分页绑定当前权利；next_cursor应由runtime持有 | 只返回work_item_id/kind/state/risk；不返回举报正文/被举报者隐私 | 跨权限队列、旧游标撤权拒绝 |
| owner.campaign.propose | commerce.campaign.prepare_proposal | campaign_versions/segments/campaign_budgets/config_versions | 只引用已登记政策、受众、预算版本；草稿不可销售，缺预算或冲突拒绝；独立高危审批/MFA | 绑定价格、资格、预算、scope及依赖hash；确认不替代正式发布 | 草稿不冻结实际营销预算、不激活活动 |
| owner.moderation.propose | content.moderation.prepare_proposal | reports/appeals/moderation_decisions/work_items | 仅推荐审核、拒绝或移除；当前case权限与证据；不直接封禁、删除或公开发送 | 生成版本化草稿及理由摘要，实际决定由专门授权流程 | 跨对象举报拒绝，推荐remove不改变公开事实 |
## 新发现的具体问题
- `owner.moderation.queue`原结果DTO仍含next_cursor；运行时须持有并裁剪游标，待独立DTO修订评审，不直接外发。
- `user.goals.get.version`不可用档案revision替代目标版本，需核定目录/自定义目标不同来源的版本语义。
- `user.mistake.edit.propose.selected_fields`结构允许空对象，服务须拒绝空草稿，建议后续补minProperties或anyOf；note/tag权限与历史证据独立。
- 所有UUID/时间/枚举的结构验证都不是逐对象授权；模型不能自选principal/Owner受众或真实设备fence。
