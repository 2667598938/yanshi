# 32项独立操作合并准入复核

逐项读取v2.7.8独立OpenAPI及112原准入表。现行七卷不修改。所有条目仅补权威对象、事务和反例；尚无任何接口获得运行准入。

| operationId | 权威/CAS | 对象权限 | 事务 | 反例 |
|---|---|---|---|---|
| ai.owner.conversation.create | ai_conversations | Owner principal/current delegated scope | L05 | 初始branch同主体；无用户钱包 |
| ai.owner.messages.list | ai_messages / ai_branches | Owner branch and current role | read | 消息块最小投影、撤权后禁止旧页 |
| ai.owner.context.authorize | ai_context_grants / ai_consent_records | Owner scope and explicit egress consent | L05 | 拒绝用户私人字段、接收方不匹配 |
| ai.conversations.list | ai_conversations | current user principal | read | cursor不可跨主体复用 |
| ai.memory.save | ai_memory_items / ai_consent_records | memory_save consent, not egress | L05 | 保存同意不能代替外发授权 |
| planning.task.start | tasks.revision | account/profile/task | L01 | 拆分父任务拒绝；不启动专注 |
| planning.task.pause | tasks.revision | account/profile/task | L01 | 不暂停独立专注 |
| planning.task.archive | tasks.revision | account/profile/task | L01 | archive不等于取消原承诺 |
| planning.task.split.preview | tasks.revision | source task and effective leaves | L01 | 仅保存草稿，不退役叶 |
| planning.task.split.apply | planning_drafts.revision + bound source revision | draft, task and effective obligations | L01 | 旧hash/CAS拒绝；同draft一次 |
| planning.series.create | recurring_series / series_versions | profile ownership | L02 | 日期型原发生键；时间型阻断 |
| focus.fact.revise | focus_sessions.revision + focus_fact_versions.fact_version | session/current fact ownership | L03 | 只建候选，旧事实保持 |
| focus.fact.delete | focus_sessions.revision + focus_fact_versions.fact_version | current subject and confirmation | L03/L16 | 先撤权墓碑；不重复冲正 |
| review.cycle.pause | review_cycles.revision | target/cycle ownership | TX05 | 不删除原due/轮次 |
| review.cycle.resume | review_cycles.revision | target/cycle ownership | TX05 | 不自动增加正式轮次 |
| review.history.list | review_attempts / review_settlements | target and current owner | read | 候选、自由练习、正式证据分开 |
| review.plan.preview | planning_drafts / review_occurrences | profile and selected targets | L17 | 缺独立adopt，不可用任意plan apply代替 |
| exam.writer.takeover | exam_attempts.revision + write_epoch | device/session/attempt | L04 | 不改变deadline，旧epoch拒绝 |
| exam.answer.candidate.submit | exam_answer_candidates | device and fixed paper item | L04 | 申报epoch不是主写权；唯一op |
| exam.answer.candidate.resolve | exam_answer_candidates.revision | candidate/attempt current owner | L04 | 不写封存答案或strict score |
| exam.score.suggest | exam_attempts.revision + run purpose_hash | submission, rubric, delivered run | L07 | 只草稿、禁止本场答疑 |
| material.selection.get | material_versions / material_extraction_versions | current material and extraction authorization | read | 无文本unknown；读取不自动外发 |
| material.bookmark.create | material_annotations | annotation owner + source authorization | TX17 | 不可改原资料；locator固定版本 |
| sync.snapshot.get | sync_snapshot_bindings / export_artifacts | device/account/stream/epoch | read | GET不签发新下载grant |
| social.friend.remove | friendships.revision | either authorized participant | L12 | 独立分享不无条件撤销；拉黑优先 |
| social.room.dissolve | rooms.revision | room owner and confirmation | L12 | 终态后立即拒新加入，不停止个人计时 |
| incentive.challenge.withdraw | challenge_participants.revision | current participant and challenge version | TX14 | 不盲冲正其他奖励 |
| commerce.subscription.renew_quote | subscriptions.revision + subscription_terms.revision (server bound) | subscription owner, SKU eligibility | L11 | 仅报价，不能预先发额；order接受需重验 |
| commerce.subscription.cancel_renewal | subscriptions.revision / future mandate state | subscription owner | L09 | 手动无签约不伪造撤约；未来渠道独立门 |
| operations.release.diff | release_bundles / typed dependencies | Owner delegation and environment | read | 脱敏差异；ready不伪造 |
| operations.work_items.list | work_items | Owner purpose, role and scope | read | 禁止无条件私人正文 |
| profile.preference.reset | preference_values.revision or absent branch | account/profile/device scope and registered keys | L15 | 全组原子；旧离线版本拒绝 |

## 新缺口：复习计划采用
建议新增独立候选命令 review.plan.adopt；请求draft_id、expected_revision（草稿）、canonical_hash。草稿必须绑定profile、目标/周期/轮次版本集合、时间预算、源证据与拟创建任务，确认后锁这些对象、重验同归属及最新版本，再创建计划关联；稳定(draft_id, item_key)业务键，重放不重复创建。只安排计划，不推进正式复习轮次或伪造时长；若轮次已结算/暂停/失效则冲突。返回逐组安全回执。尚无批准路由、实体字段或事件名，本轮不增加正式HTTP。

