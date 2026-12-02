# 142 13模型组及32候选操作准入深化
继承v2.7.11完整字段列表，补充逐模型锁序、具体负例和证明需求；不新增生产DDL、不批准字段。所有32接口仍独立候选，暂不合并现行七卷。`none`仅表示无指定13组缺口，不表示接口可用。
| 模型 | 锁序候选 | 关键负例 | 必要证明 |
| --- | --- | --- | --- |
| M01 | 同义务锁+活动叶集合+源task；先锁根再按稳定ID锁叶及任务 | 同一draft两次应用只一次；活动叶不允许父子同时计入；根二值兑现 | part_key/parent约束及跨叶无环、保留证据关联的实际证明 |
| M02 | 锁series及active_version；按稳定原发生键唯一插入 | 改规则后旧日期不重建；DST跨日不生成双实例；生成窗口有界 | 原发生键编码、日期型规则边界、时区库版本仍待核 |
| M03 | 锁account有效区间守卫→session→当前fact及冲突候选；CAS替换当前指针 | 旧事实有效直到裁决；同revision并发仅一个成功；修订不升级竞争来源 | 区间排他、拆分秒守恒、稳定奖励资格重算证明 |
| M04 | 锁attempt→当前writer epoch→候选/answer；服务器deadline及封存不可变 | 旧设备和迟到只候选；不能把candidate_id写入submission_answers；评分仅新版本 | 复合归属与唯一attempt/device/client_op_id；截止竞态测试 |
| M05 | 锁principal权限epoch→consent/grant→memory/egress intent；外发前再核 | memory_save同意不授external_send；撤权后不能新外发；已发字节不可追回 | 外发对象、接收方版本及purpose注册；撤权线性化和保留期 |
| M06 | 锁quote/run用途摘要→attempt/submission/rubric；外部调用在事务外 | 本场进行中拒绝评分；报价变更目的拒绝；同run不重复收费或正式评分 | 用途schema及固定提交/评分版本关联、真实计量证据 |
| M07 | 锁资料版本及提取版本引用，授权读取；批注写同actor及固定source | 文本偏移不跨提取版本；未扫描/撤权拒绝；OCR不隐式收费 | 三定位分支及文本归一化、派生对象授权/留存 |
| M08 | 锁account/stream提交可见水位、权限epoch和device绑定；一致快照 | 旧cursor过期取新快照，未提交队列保留；不能恢复旧权限或墓碑 | snapshot绑定、manifest摘要、提交顺序、真实并发快照证明 |
| M09 | 锁关系/成员及grant来源→当前permission_epoch；撤权先于异步投影 | 移除好友只撤派生授权，独立授权按实际范围保留；房间解散不停止个人计时 | 多依赖场景不首发；对象级撤权竞态及媒体独立 |
| M10 | 锁subscription/current term→quote→order→实际交易与履约 | 报价绑定旧期限和anchor；已付合同不缩水；跨月31日保持原锚点 | 续费报价绑定字段、交易幂等、期限重叠及真实支付证明 |
| M11 | 锁mandate/renewal_mode→当前签约intent；外部取消unknown先查 | 无实际签约不得自动扣费；取消意图不等于外部撤约成功 | 供应商签约、同意、通知及取消合同尚未验，首期只手动 |
| M12 | 锁(account,definition,scope_kind,scope_key)行，CAS更新explicit/value；不物理删除reset标记 | explicit=true JSON null仅在定义允许；explicit=false SQL NULL表示继承；旧离线版本拒绝 | SQL NULL与JSON null区别、无行初始化竞态、作用域优先级 |
| M13 | 锁环境/作用域active pointer→bundle/base/hash→全部依赖ready；计划与事件同事务 | release_items及release_domain_dependencies跨表dependency_key不得重复；建议统一键登记表或单事务受控锁；旧事件不能覆盖新generation | 类型化引用、真实validator、不可变分发计划、跨表唯一约束方案待批准 |
| operationId | 模型缺口 | 权威来源 | 对象权限 | 锁 | 负例 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| ai.owner.conversation.create | F0 | ai_conversations | Owner principal/current delegated scope | L05 | 初始branch同主体；无用户钱包 | blocked-not-merged |
| ai.owner.messages.list | M05 | ai_messages / ai_branches | Owner branch and current role | read | 消息块最小投影、撤权后禁止旧页 | blocked-not-merged |
| ai.owner.context.authorize | M05 | ai_context_grants / ai_consent_records | Owner scope and explicit egress consent | L05 | 拒绝用户私人字段、接收方不匹配 | blocked-not-merged |
| ai.conversations.list | none | ai_conversations | current user principal | read | cursor不可跨主体复用 | blocked-not-merged |
| ai.memory.save | M05 | ai_memory_items / ai_consent_records | memory_save consent, not egress | L05 | 保存同意不能代替外发授权 | blocked-not-merged |
| planning.task.start | none | tasks.revision | account/profile/task | L01 | 拆分父任务拒绝；不启动专注 | blocked-not-merged |
| planning.task.pause | none | tasks.revision | account/profile/task | L01 | 不暂停独立专注 | blocked-not-merged |
| planning.task.archive | M01 | tasks.revision | account/profile/task | L01 | archive不等于取消原承诺 | blocked-not-merged |
| planning.task.split.preview | M01 | tasks.revision | source task and effective leaves | L01 | 仅保存草稿，不退役叶 | blocked-not-merged |
| planning.task.split.apply | M01 | planning_drafts.revision + bound source revision | draft, task and effective obligations | L01 | 旧hash/CAS拒绝；同draft一次 | blocked-not-merged |
| planning.series.create | M02 | recurring_series / series_versions | profile ownership | L02 | 日期型原发生键；时间型阻断 | blocked-not-merged |
| focus.fact.revise | M03 | focus_sessions.revision + focus_fact_versions.fact_version | session/current fact ownership | L03 | 只建候选，旧事实保持 | blocked-not-merged |
| focus.fact.delete | M03 | focus_sessions.revision + focus_fact_versions.fact_version | current subject and confirmation | L03/L16 | 先撤权墓碑；不重复冲正 | blocked-not-merged |
| review.cycle.pause | none | review_cycles.revision | target/cycle ownership | TX05 | 不删除原due/轮次 | blocked-not-merged |
| review.cycle.resume | none | review_cycles.revision | target/cycle ownership | TX05 | 不自动增加正式轮次 | blocked-not-merged |
| review.history.list | none | review_attempts / review_settlements | target and current owner | read | 候选、自由练习、正式证据分开 | blocked-not-merged |
| review.plan.preview | review-adopt-gap | planning_drafts / review_occurrences | profile and selected targets | L17 | 缺独立adopt，不可用任意plan apply代替 | blocked-not-merged |
| exam.writer.takeover | M04 | exam_attempts.revision + write_epoch | device/session/attempt | L04 | 不改变deadline，旧epoch拒绝 | blocked-not-merged |
| exam.answer.candidate.submit | M04 | exam_answer_candidates | device and fixed paper item | L04 | 申报epoch不是主写权；唯一op | blocked-not-merged |
| exam.answer.candidate.resolve | M04 | exam_answer_candidates.revision | candidate/attempt current owner | L04 | 不写封存答案或strict score | blocked-not-merged |
| exam.score.suggest | M06,M05 | exam_attempts.revision + run purpose_hash | submission, rubric, delivered run | L07 | 只草稿、禁止本场答疑 | blocked-not-merged |
| material.selection.get | M07,M05 | material_versions / material_extraction_versions | current material and extraction authorization | read | 无文本unknown；读取不自动外发 | blocked-not-merged |
| material.bookmark.create | M07 | material_annotations | annotation owner + source authorization | TX17 | 不可改原资料；locator固定版本 | blocked-not-merged |
| sync.snapshot.get | M08 | sync_snapshot_bindings / export_artifacts | device/account/stream/epoch | read | GET不签发新下载grant | blocked-not-merged |
| social.friend.remove | M09 | friendships.revision | either authorized participant | L12 | 独立分享不无条件撤销；拉黑优先 | blocked-not-merged |
| social.room.dissolve | M09 | rooms.revision | room owner and confirmation | L12 | 终态后立即拒新加入，不停止个人计时 | blocked-not-merged |
| incentive.challenge.withdraw | none | challenge_participants.revision | current participant and challenge version | TX14 | 不盲冲正其他奖励 | blocked-not-merged |
| commerce.subscription.renew_quote | M10 | subscriptions.revision + subscription_terms.revision (server bound) | subscription owner, SKU eligibility | L11 | 仅报价，不能预先发额；order接受需重验 | blocked-not-merged |
| commerce.subscription.cancel_renewal | M11 | subscriptions.revision / future mandate state | subscription owner | L09 | 手动无签约不伪造撤约；未来渠道独立门 | blocked-not-merged |
| operations.release.diff | M13 | release_bundles / typed dependencies | Owner delegation and environment | read | 脱敏差异；ready不伪造 | blocked-not-merged |
| operations.work_items.list | none | work_items | Owner purpose, role and scope | read | 禁止无条件私人正文 | blocked-not-merged |
| profile.preference.reset | M12 | preference_values.revision or absent branch | account/profile/device scope and registered keys | L15 | 全组原子；旧离线版本拒绝 | blocked-not-merged |
重点M13：两个不同依赖表各自unique不足以证明全集合无重复；可选统一登记表或在bundle级别互斥锁与事务验证，待评审。M04独立候选答卷绝不进入正式封存答案引用。M12采用显式继承标记，不能通过物理删除让旧离线写复活。
