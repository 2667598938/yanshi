# 32项优先操作合并准入（不合并原七卷）
源 f19df568d04da287dcc69a6975970c342a8dfb3d；独立候选104逐项核查。none仅表示本轮无新增M类模型缺口，不代表状态、权限或业务验收通过。全部仍不允许执行。

| 操作 | 模型/专项 | 合并前须满足 | 状态 |
|---|---|---|---|
| ai.owner.conversation.create | F0 | Owner主体与MFA；初始branch同conversation；不得建立普通账号钱包 | not_run |
| ai.owner.messages.list | M05 | Owner上下文和消息块最小投影；每次读取当前委派权限 | not_run |
| ai.owner.context.authorize | M05 | 授权用途与外发同意分离；接收方、scope hash与epoch | not_run |
| ai.conversations.list | none | 本人分支metadata，不返回正文或密钥；分页授权 | not_run |
| ai.memory.save | M05 | 独立记忆保存同意，不自动外发；撤销与删除 | not_run |
| planning.task.start | none | CAS todo→in_progress，不启动专注；已拆分父任务拒绝 | not_run |
| planning.task.pause | none | CAS in_progress→paused，不暂停独立专注 | not_run |
| planning.task.archive | M01 | 归档独立属性；活动任务归档及拆分父任务边界待核 | not_run |
| planning.task.split.preview | M01 | 稳定承诺叶、原revision、原有证据、hash；不创建正式叶 | not_run |
| planning.task.split.apply | M01 | 锁草稿/源任务/有效叶；新增拆分记录和叶；同draft唯一 | not_run |
| planning.series.create | M02 | 稳定原发生键、日期型子集及有界物化；时间型DST未定 | not_run |
| focus.fact.revise | M03 | 独立候选保留旧事实；裁决后关闭旧区间；竞争资格独立 | not_run |
| focus.fact.delete | M03 | 授权与墓碑先生效；真实void事件后重算，不改其他事实 | not_run |
| review.cycle.pause | none | 当前周期CAS；提醒按轮次取消；不删除原due | not_run |
| review.cycle.resume | none | 重验cycle state和原due；提醒重算不产生重复轮次 | not_run |
| review.history.list | none | 正式轮次/自由练习/候选证据区分，当前权限 | not_run |
| review.plan.preview | review-adopt-gap | 纯预览不推进轮次；需专用adopt校验轮次与计划版本 | not_run |
| exam.writer.takeover | M04 | 当前attempt CAS、设备授权与单调epoch；不改变deadline | not_run |
| exam.answer.candidate.submit | M04 | 独立候选实体与同卷归属；唯一client_op；不写正式答案 | not_run |
| exam.answer.candidate.resolve | M04 | 只拒绝或保留非严格证据；不覆封存、不改严格成绩 | not_run |
| exam.score.suggest | M06,M05 | 固定提交/评分规则、允许目的且真实已交付run；只草稿 | not_run |
| material.selection.get | M07,M05 | 定位版本与提取版本；读取不等于外发；无文本unknown | not_run |
| material.bookmark.create | M07 | 本人注释，引用固定版本及现有授权；不修改原文 | not_run |
| sync.snapshot.get | M08 | 当前设备/流/epoch/水位；GET不发新下载授权 | not_run |
| social.friend.remove | M09 | 关系及依赖授权同权威事务；独立授权另核 | not_run |
| social.room.dissolve | M09 | 房间终态同步拒新权限，幂等清理；不停止私人计时 | not_run |
| incentive.challenge.withdraw | none | 当前资格CAS，规则版本及自愿退出；不盲冲正 | not_run |
| commerce.subscription.renew_quote | M10 | 锁原合同与锚点；报价非发额；真实付款后唯一履约 | not_run |
| commerce.subscription.cancel_renewal | M11 | 手动无mandate，未来渠道撤约证据；不截已付期 | not_run |
| operations.release.diff | M13 | 类型化依赖、真实ready；脱敏差异，不暴露密钥 | not_run |
| operations.work_items.list | none | 委派目的及范围；不输出任意私人正文 | not_run |
| profile.preference.reset | M12 | 明确继承与CAS；全部目标检查、同组原子；不复活旧值 | not_run |

先批准110字段与不变量，再更新独立F2候选字典、逐接口请求/响应（含M04/M08新增实体关联、M12 CAS）及权限状态合同；仍需F0/F5证据。不得因用户批准研究方向就把32项并入七卷。
