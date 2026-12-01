# R0-09 统计事实与指标合同
状态：R0-09产品原则 Approved；派生工程细则 Proposed；Yanshi（研时），非Yanxu。依赖PLAN-D07、FOCUS-D05–07、REV-D05–07、EXM-D04、BILL-D01。全部验收not_run。

## 旧项目证据
远程af83a2d读取旧源码，原代码基线4aaa00e。web/src/utils/stats.js:5–22术语表值得保留；14默认300×7；25–33、65–80按s.date与actualSec聚合不支持跨日；79缺值回退0且取整；116、136各比例取整；147无历史返回today；247–248 dayCount仅按done非番茄模式。StatsView.vue:41–44使用本地store/effectiveSessions判断空；65–66回退300、乘7；69按当前rangeRate；71 mastered布尔值；76–79过滤无匹配科目；125–133再次独立聚合热力。Heatmap.vue:53、92区分未来及显示时长但没有同步完整性。静态风险，未运行复现；保留术语表、趋势、热力、下钻与异常提示，重建统一口径。

## 事实及统计粒度
| 事实 | 唯一粒度 | 权威域 |
|---|---|---|
| 有效学习区间 | session_id+interval_id+accepted_revision | learning |
| 原计划义务 | baseline_revision+obligation_id（叶级执行单位） | learning |
| 任务事件 | task_id+event_id/revision | learning |
| 正式复习 | occurrence_id唯一结算 | review |
| 作答与得分 | attempt_id/item_id/score_revision | review |
| 资料/背诵 | 文件/卡片版本与有效事件 | content/review |
| AI消费 | run_id/receipt_id/ledger_entry | commerce |
analytics只读投影不拥有事实。任务预计时间、文档打开时长、房间停留、AI聊天不得冒充有效学习时间；计划/专注/考试/复习交叉引用而不重复计量。档案或明确未归档范围绑定身份；默认当前档案，可查询历史或跨档案去重汇总，无目标仍能分析。更换院校不重归属历史。

## 时间与数据状态
UTC保存事实，按档案时区及归日版本将有效区间和半开查询区间[start,end)求交；跨午夜及DST按真实秒数切片，不假设日恒24小时。默认按历史学习日归属汇总，重选时区为标记明确的分析视图，不修改历史。周默认周一，未完日/周标进行中，未来日不计日均分母。整数秒计算，显示才取整。旧数据缺区间按legacy/estimated单列，不造暂停或跨日切片。
个人确认量包含通过校验裁决的在线、离线、自报补录与修订；分别显示来源，缺精确区间的估计另列。待同步、待裁决、运行中只展示候选值，不与确认量直接相加；已有确认记录不能被冲突候选自动撤销。竞争/奖励按FOCUS-D05独立准入，默认合规在线记录，不把“在线观察”等同注意力证明。修订触发独立奖励冲正，不改账本历史。
每个有效切片一个叶级主科目或未分类，父科目汇总后代；活动是另一个互斥维度，多选标签不是可加分区。归档/失配科目不丢时长，不按任务数量均分。指标状态complete/partial/stale/unavailable/not_applicable/future；complete且事实空集才显示0（仅未记录），partial显示已确认子集与缺口，失败显示未知，未来空，分母0为N/A。完整指快照聚合完整，不代表捕获全部现实学习。

## 指标目录 stats.v1（候选）
每个指标必须具备metric_id/version、公式、粒度、单位、来源、分子分母、纳入排除、时区、范围、as_of、水位、精度、空值、可加性、下钻及验收。
| ID | 计算 | 约束 |
|---|---|---|
| M01 focus.confirmed_seconds | 合格有效区间与范围交集秒数去重求和 | 暂停休息、待裁决排除 |
| M02 focus.online_seconds | M01中在线观察秒数 | 不证明注意力 |
| M03 focus.daily_seconds | M01按归日切片 | 日合计等于总量 |
| M04 focus.daily_avg | M01/已到达完整口径日数 | 含零日，未来排除，缺失标部分；另可报活跃日日均 |
| M05 focus.active_days | 日确认秒数>0的天数 | 阈值版本化 |
| M06 focus.streak | 连续符合活跃规则的学习日 | 今日未结束显示截至昨日与今日状态，缺失未知，请假不造时长 |
| M07 focus.pomodoro_completed | 符合番茄模式的唯一完成会话，按完成日 | 普通25分钟不计 |
| M08 focus.session_count/longest | 完成日范围内结算会话数及最长有效秒 | 切片不当会话 |
| M09 focus.subject_share | 互斥科目秒数/M01 | 未分类保留，零分母N/A |
| M10 focus.activity_share | 互斥活动秒数/M01 | 多标签不加总 |
| M11 goal.time_attainment | 目标覆盖日实际秒/同日有效正目标秒 | 逐日求和，无默认300，覆盖不足明示，>100%保留 |
| M12 plan.baseline_fulfillment | 原义务按原承诺截止完成数/原义务数 | 延期取消不减分母 |
| M13 plan.current_schedule_rate | 当前快照有效排期完成数/有效义务数 | 明示版本，不冒充历史 |
| M14 task.completed_unique | 范围内完成事件对应去重执行单位数 | 重开再完成不增加唯一数，事件数另列 |
| M15 plan.delta | 原义务按时、延期、取消、其他未完成与新增数 | 原基线与增量分列 |
| M16 review.due_count | as_of到期未结算occurrence数 | 暂停退出按策略排除 |
| M17 review.formal_settled | 唯一已接受正式复习数 | 自由练习另列 |
| M18 review.on_time_rate | 当期应到且截止内结算数/当期应到数 | 明确允许窗口，延期保留 |
| M19 review.independent_correct_rate | 独立正确/有可判定独立作答结果数 | 辅助、揭示、未评另列；自评客观分层 |
| M20 mistake.unique/new/recurrence | 唯一条目、当期新增、独立错误事件 | 多错题本不重复 |
| M21 exam.score | 已确认分、已评满分、全卷满分、状态、来源 | 未评≠0；部分非完整 |
| M22 exam.score_ratio | 完整确认分/已知正满分 | 不代表相同难度或排名 |
| M23 exam.repeat_delta | 同卷版本、同模式、兼容评分的本次与基准差 | 不可比明确标识 |
| M24 cloze.practice | 卡片、空位、正式及自由事件 | 多空不增加整卡正式结算数 |
| M25 ai.user_token_spent | 已结算钱包消费净额，退款冲正另列 | 预占非消费，非供应商Token |
| M26 data.pending | 待同步/冲突/未知计量各自计数 | 不混入确认量 |
M11未设目标与0目标区分；只部分覆盖时只用覆盖日分子分母并显示覆盖数，目标版本前瞻生效，历史更正另留修订。M12原基线为首次明确发布的义务及承诺截止；日内新增不回写；拆分仅当原验收全部满足才计一次；晚完成计实际不追溯按时率；取消保留理由；重开/修订区分当时报表和当前重算。M09/10可用最大余数法使显示整数百分比合计100%，底层不舍入。

## 可复算例
23:50–00:20有效30min，切10/20，重复重放仍30，重叠15候选另列。数学10未分类20，比例1/3及2/3。首日目标60、次日未知，10/60=16.67%，覆盖1/2日；若目标60/120，30/180=16.67%。原计划5，按时3、延期1、取消1，原60%；若当前剩3均完成则当前100%，实际完成3。复习10次（6独立正确、2独立错误、2辅助），独立正确6/8=75%，不等于掌握75%。90/150完整分与45/60已评部分（全卷150）不可当同等考试成绩。

## 投影、同步与迁移
事务outbox包含event_id、domain/entity_id、owner_id、revision、effective_at、occurred_at、ingested_at、schema_version；按source_event_id幂等，拒绝旧revision覆盖，缺口补回。修订/撤销/删除重算受影响日期，投影可重建；查询固定scope、metric_version、as_of、水位、generation；并发重建新代校验后原子切换，旧代标stale，禁止拼接新旧。缓存键含主体及授权、档案、指标版本、范围、时区、水位、来源；撤销立即阻断权限后清理。关系数据库优先，不强制独立数仓；候选P95统计传播10秒、常用摘要500ms，待压测。迁移只保留可证事实、旧归日/缺失来源单列，禁止导入旧图表值或虚构历史。用手算、独立查询、重放交叉校验；必须验证总量=日切片和=互斥科目和。