# F3-F AI工具缺口与最小授权投影
基线40及93：39工具候选均禁用；本轮补齐以下候选合同设计，尚未加入现行工具注册JSON，避免工具指向不存在的operationId。R为只读，P为草稿；权限、运行时、计量均复用原合同。不得开发业务代码。输入中actor/session/device可信身份由应用服务注入，模型只给业务目标；工具不是HTTP代理。

| tool_key | 类型 | 参数候选 | 结果及权限 | 依赖 |
|---|---|---|---|---|
| user.time.now | R | timezone? | UTC、当前档案时区和日期、来源；无私人全文 | 确定性时间服务 |
| user.goals.get | R | profile_id | 本人目标固定版本及证据状态 | 目标列表合同待补 |
| user.calendar.free_slots | R | profile_id,from,to,budget? | 可用时间区间及unknown，隐藏私人日程内容 | planning确定性调度query |
| user.plan.adjust.propose | P | profile_id,task_ids,constraints | hash/diff，原承诺不变 | planning.schedule.preview/apply；限制schema待核 |
| user.focus.start.propose | P | mode,subject_id?,task_id?,planned_seconds? | 草稿；本人确认及设备可信租约；不得自发开始 | focus.session.prepare/start；组合命令待定 |
| user.focus.pause.propose | P | session_id,expected_revision | 草稿；确认时当前设备fence，由应用服务注入 | focus.session.pause |
| user.focus.end.propose | P | session_id,expected_revision,reason | 草稿；实际时长服务端计算，模型不填写 | focus.session.finish |
| user.review.history | R | target_id,cursor? | 正式/自由证据摘要，不默认给答案全文 | review.history.list候选 |
| user.mistake.edit.propose | P | entry_id,expected_revision,selected_fields | 原题/答案/解析分离，新版本草稿 | 错题编辑专用合同缺口 |
| user.review.plan.propose | P | profile_id,budget,subject_ids? | 确定性队列依据与草稿hash | review.plan.preview候选 |
| user.exam.score.suggest | P | attempt_id,item_refs,criteria_version | 考试结束后建议及证据；不宣称官方，不改答卷 | exam.score.suggest候选 |
| user.exam.redo.plan.propose | P | attempt_id,subject_id?,budget? | 复刷计划草稿，不创建已完成尝试 | planning.schedule.preview |
| user.material.read_selection | R | version_id,locator | 当前授权选区、页码/版本、字符预算 | material.selection.get候选 |
| user.notes.save.propose | P | version_id?,locator?,title,body | 私人笔记草稿，保留来源 | material.create/annotation；具体绑定待核 |
| user.cloze.list | R | deck_id?,cursor? | 卡片标题、状态、可用权限；复习/考试守卫，不默认返回答案 | material.cards.list |
| user.social.my_status | R | room_id? | 本人位置及当前授权状态，stale/unknown | social.room.members.list/focus.current.get |
| user.share.propose | P | target_kind,target_id,grantee,field_mask,history_range | 仅草稿；受众及范围本人显式确认；不得代发 | social.share.create |
| user.preferences.change.propose | P | definition_id,scope,value | 仅普通注册偏好；不允许认证/隐私/付费规则 | profile.preference.update；schema闭合后 |
| owner.provider.health | R | provider_ref? | 真实健康及质量水位，脱敏，无密钥/任意URL | 运营健康专用query待补 |
| owner.policy.diff | R | release_id | 基线、变更、影响、依赖；脱敏 | operations.release.diff候选 |
| owner.moderation.queue | R | kind,state,cursor? | 受委派审核对象最小证据；禁止读取无关私密正文 | 内容审核列表缺口 |
| owner.campaign.propose | P | policy_ref,segment_ref,budget_ref | 草稿、预算与费率影响；无实际发布 | 活动专用草稿缺口 |
| owner.moderation.propose | P | report_id,action,reason | 建议草稿；正式处置另高风险确认 | 处置专用合同待补 |

23项候选，全部proposed-disabled；不将新增工具数量当成已实现能力。对于严格模考，任一模型、记忆、历史工具、资料选区以及公开题目路径均须检查当前attempt及本场题目关联，若无法可靠确认则拒绝受保护内容。用户主动AI（即使本地确定性工具）按BILL-D01计量；直接普通业务query免费；草稿确认不二次扣费。Owner只记量及成本预算。

## 既有39个工具输出裁剪建议
模型的结果结构应与HTTP DTO分开注册；内部完整结果先通过服务端投影，再按本次grant和egress检查。ID、昵称、私密字段也不是天然可外发。
- user.room.members：默认只返回按授权的状态汇总及必要匿名/不透明引用，不给全量account_id/nickname；授权逐成员；未知不得伪造离线。确需指名时逐字段授权。
- user.wallet.summary：仅用户要求的范围余额及as_of，隐藏其他财务详情；外发须明确目的与授权。
- owner.config.list：返回config_key、风险、就绪及版本，不返回秘密、隐私分群明细、provider endpoint。owner.policy.propose使用注册值schema，不能沿用Registered任意value。
- 资料、错题、试卷、聊天、个人报告：默认元数据、来源和受控引用；必要正文明确范围、提供方和目的；严格考试禁止本场答案，撤权后停止流及新读取。
- 正式草稿的hash/receipt来自服务器；工具结果不得让模型自报执行成功，state=ready只在实际草稿持久化后返回。

所有工具：规范参数hash、run_id+call_key幂等、当前上下文授权、允许状态、工具预算与调用次数待核、最小结果、外发默认拒绝、输出来源和水位、失败脱敏。禁止模型控制设备主写fence、直接发退款/付款/调账、认证恢复/角色授权、高危发布、任意SQL/Shell/URL或绕过权限；无可用安全方案则保持关闭。
