# R0-06 专注领域与学习事实
状态：FOCUS-D01–09 产品原则 Approved；技术细则 Proposed，测试 not_run。仅 Yanshi（研时）。开发须等待合同冻结。
## 1 旧快照证据（静态，未运行）
| ID | 文件/符号 | 事实与风险 |
|---|---|---|
| FOC-A01/02 | web/src/views/FocusView.vue mode 计算 | micro/mock 映射 timer，180min 推断 mock；类型丢失 |
| FOC-A03 | server/app/models/session.py SessionFact; schemas/session.py MAX_SEC | 10800s 上限共用，无法表达长模考 |
| FOC-A04 | schemas/session.py normalize_session | timer done 仅截断 raw，无达到 planned 的必要条件 |
| FOC-A05 | stores/timer.js; schemas/session.py | pauseAccum/maxPauseMs 无暂停区间，无法精确切日或重叠 |
| FOC-A06/07 | routers/timer.py; services/sync.py | 租约无 fence，通用同步与 release 分开，需防旧主设备及结算竞态 |
| FOC-A08 | stores/timer.js finish | 先清除 localStorage 再异步事务写 session/outbox；崩溃窗口 |
| FOC-A09/10 | services/session_records.py refresh_facts; routers/timer.py resolve | 全墙钟区间连通组冲突，裁决删除不保留记录；需有效区间与修订 |
| FOC-A11/12 | schemas/session.py date; stores/timer.js doneSessions/todayCount | 开始日归属；done 混合计数 |
| FOC-A13 | services/session_records.py refresh_facts | >=25min 非冲突调用 award_stars；需验证冲突后冲正，不能据此断言整个奖励体系无冲正 |
| FOC-A14 | web/src/utils/clock.js | server anchor + performance.now，回退 Date.now+offset；休眠/回拨须验证 |
保留旧实现的时间校准、幂等、单主租约、离线 outbox、保守冲突检测等有效原则；不复制旧状态模型。来源为用户上传 yanshi-main-4aaa00e(1).zip。
## 2 模式及快照
- POMODORO：可配置专注/短休/长休、轮数；仅达到已冻结专注目标计一颗，休息不计学习，下一轮明确开始；默认25/5/15/4候选。
- COUNTDOWN：任意允许时长，到点截断；不因25分钟而变为番茄。
- STOPWATCH：手动结束，达到保护上限结束并提示，不计番茄。候选普通上限180min、连续暂停30min；不强制用户只学三小时，可开始新轮。
- MICRO：独立类型、候选5min，完成不计普通番茄。
- MOCK：与真题/模考尝试ID关联但可独立；考试时长取经用户确认的方案版本，允许特殊长时考试（上限由方案和平台安全界限共同限定）。模拟考试默认不允许暂停（候选）；考试提前交卷结束，不伪造完成率；断网不意味着实际交卷。
- BREAK：独立休息状态/记录，可跳过，排除有效时间及学习排行。默认不自动开始下一轮；可配置提醒但不可后台无授权制造专注事实。
模式、时长、计量、暂停、学习日、提醒规则均在开始时快照；配置发布/会员到期不改变正在进行的计时。普通计时、补录、查询、冲突裁决免费。无科目/任务/目标均可开始，默认记未分类而非伪造科目。活动类型与科目/任务独立。
## 3 状态与正交维度
生命周期：ready → running ↔ paused → closing → closed；discarded 为显式放弃且不计时的终态（需确认），本地保留真实早停可进入 closing。恢复不是新会话。closing 重试保持同一ID。服务端 online authority 与 local authority 单独状态：leased / local_pending / lease_lost / released；记录审核：pending / accepted / conflict / rejected / voided；来源：server_observed / offline_self_reported / manual / imported_legacy / corrected。来源不可由用户改成 server_observed。以上维度不得共用 status。结束原因：target_reached、user_finished、early_stop、limit_reached、pause_timeout、takeover、recovery_uncertain、discard。模考是否交卷由考试域记录，任务是否完成由任务域记录。
## 4 有效时间
UTC时间点，内部毫秒整数、半开区间 [start,end)，相邻不冲突；区间必须有序、非负、被会话边界包含、暂停/活动互斥。有效区间取运行段并集，与目标/保护边界裁剪，暂停不计，超过目标不计；可核验有效时长=有效区间长度之和，汇总后再显示取整。例25min倒计时：运行10min、暂停5min、继续15min，墙钟30min、有效25min。客户端宣称 done 不能替代服务端重算；提前结束保留有效时长但不计完成番茄。时钟不确定区间标 pending，不能凭心跳推断认真学习。模考考试墙钟与实际学习有效时间分别记录。
学习日原则已批准，具体参数候选：UTC存事实，默认Asia/Shanghai的档案时区，可显式设置IANA时区，学习日边界默认00:00（可选自定义，需后续统计确认）。按有效区间交集切日，23:50–00:20 无暂停 = 10min+20min，一次会话、一颗番茄只计完成时学习日。跨DST按真实瞬时边界计算，保留当时规则版本；修改时区只影响新会话，历史重算须显式预览另建报表版本。此规则替代旧候选“全部归开始日”；历史迁移仍需显式确认并保留旧口径。所有总计等于各桶之和，不能把会话总时长复制到每日。
## 5 私人记录及修订
可查看完整列表、筛选、备注、科目/任务调整、手工补录、修订时间、删除/撤销。补录填真实起止、暂停或有效区间，来源手工；只知道总时长且无区间的历史材料不伪造时点，候选作为未定位估计独立展示，不混入区间统计。时间修订生成新revision并保留必要的原事实及原因（删除权另行处理）；标 corrected，重新验冲突、归日和统计。仅备注修改不降级计时来源。关联任务可空或归档；任务删除不级联删专注。用户自主查看私人记录，Owner不直接改时长、不任意查看正文。隐私删除保留必要最小审计/法定记录，不以不可变为由永久保留私密正文。
## 6 统计与激励
个人汇总 accepted 且不重叠的计时、离线自报和补录；明确分来源、待同步、待裁决、未定位估计。公共排行、共学状态和奖励独立准入，默认仅符合策略的在线观察记录，不能承诺真人学习认证；离线/手工/历史/修订记录默认不进入竞争排行和自动奖励（已批准的默认原则）；有证据的误判提供申诉，不能把人工审批变成伪造线上来源。已发奖励变为不合格应生成幂等冲正，不改AI Token账本；星光与人民币/AI额度隔离。跨房间共享只显示用户授权字段，房间心跳与计时租约不是同一事实。多科目关联默认一个主科目，附加标签不重复累计；未确认分摊不能按每个标签各累计全时长。复习和模考通过同一 focus_id 去重，不额外加一次学习时长。


---
