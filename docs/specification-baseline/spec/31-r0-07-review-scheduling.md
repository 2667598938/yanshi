# R0-07 复习调度、重做与接口合同
状态 Proposed；复习为学习管理，不代表知识掌握认证。调度普通功能免费。所有时钟使用权威UTC及档案时区展示。
## 1 分离状态
条目生命周期 active/archived/trashed；调度 enrolled/paused/completed/stopped；到期状态由 due_at 派生 not_due/due/overdue；证据维度 unassessed/needs_work/self_reported_recall/independent_correct（可附客观评分来源）；不得合并为 mastered。完成策略只表示结束该轮周期，可重新加入并保留旧历史。自由练习即使已完成周期仍可记录；默认不消耗未来节点，用户可显式发起新的复习周期，错误可提示重新纳入。看了答案后答对标 assisted_correct，不能作为独立正确。
## 2 策略候选
固定间隔模板保留旧8节点 5m/30m/12h/1d/2d/4d/7d/15d（间隔从正式确认时起算，不是从初次录入累计日历锚点）；可选简化 1d/3d/7d/14d/30d，自定义或后续自适应。首发推荐固定/分级确定性调度，模板与算法版本化。答错/不会回退一级或短间隔重学（策略参数）；模糊/借助提示不升级，维持或缩短；独立正确升级一级；最后一级通过后完成当前周期但不声称永久掌握。用户可暂停、恢复、设下次时间、延期、重新开始、退出计划；延期只调整当前有效排期，保留原due和审计。到期但未完成不算失败，积压不逐日复制；不自动创建大量未来任务。算法可在未来评估FSRS等适合记忆卡片的方案，但复杂题涉及推理与迁移，不直接宣称记忆模型预测考试掌握度。参考 Anki FAQ https://faqs.ankiweb.net/frequently-asked-questions-about-fsrs.html 与 https://github.com/ankitects/anki-manual/blob/main/src/deck-options.md 。
## 3 正式事件与并发
review_occurrence(id,entry_id,cycle_id,ordinal,original_due_at,due_at,policy_version,state,revision); review_attempt(id,occurrence_id nullable,kind scheduled/free/redo,problem_revision,response,evidence,assistance,actual_at,received_at,focus_ref); outcome receipt。一个occurrence最多一个接受的正式结果；UNIQUE(occurrence_id)针对接受的结果，另有命令幂等键与request hash；同键不同载荷拒绝。服务端事务锁定schedule/occurrence，验证账户/版本/到期/是否暂停/题目版本，写attempt、更新schedule并生成下一occurrence、发布outbox；提交失败无部分成功。重复提交返回原回执；旧版本返回冲突不覆盖；客户端按钮禁用不是一致性保障。两个离线设备同一轮提交仅一条成为正式结果，另一条保存为待裁决候选/自由练习（用户确认），不得推进两次。离线本机可练习并标待同步；服务端校验时间，异常不盲信客户端。完成、暂停、延期、删除与复习提交竞态统一revision和状态检查。
## 4 每日复习队列
今日待复习=已到期未结算（含逾期），今日稍后到期、未来、暂停单列；日期筛选采用档案时区，已完成不再计待办。排序：逾期/截止、用户置顶、近期错因、估计耗时；公平防饥饿，未知时长单列，不能等同0。候选每天容量由时间预算和用户选择设置，超载明确展示未排入、原因、延后建议；紧急到期不被默默隐藏。按科目、章节、错因、来源、难度、阶段筛选，允许批量选择练习；队列快照排序，单题完成后更新，跳过不改变结果。提醒聚合、可关闭、免打扰、频率限制；推送不保证准点。
## 5 重做与任务联动
一刷=原始作答证据，二刷/三刷=可重复的作答尝试，不代表第2/3个间隔节点。可选择同一道题或错题集生成重做练习；初次成绩和各次得分不可覆盖；复习评分和考试客观得分分别记录。手工复习任务/规则建议免费；AI主动安排按策略计量。计划任务引用occurrence或练习集ID；同一轮只能存在一个有效自动任务关联（幂等），手动额外练习任务可独立创建并标清，不自动完成其他任务。复习完成可提示用户确认任务；任务勾选完成不能伪造复习答案。专注或模考用同一focus_id引用，复习耗时若无专注事实只是练习测量，不自动再加总时长；可走FOCUS-D05真实补录。统计：到期兑现率按原队列、即时待复习量、正式次数、自由练习次数、独立正确率（分母为有独立作答证据的尝试）、自评回忆率分开；无分母显示暂无。标签聚合不可当作全科知识掌握率。
## 6 命令接口候选
GET /review/queue?as_of&subject&cursor; POST /mistakes/drafts; POST /mistakes/commit; PATCH /mistakes/{id} (If-Match/revision); POST /review/occurrences/{id}/submit; POST /review/practice; POST /review/schedules/{id}/pause|resume|reschedule|restart; POST /review/plans/propose|commit; POST /mistakes/{id}/trash|restore; export job。统一认证主体、幂等、revision、分页、稳定错误码：REVIEW_NOT_DUE/ALREADY_SETTLED/STALE_REVISION/ATTACHMENT_PENDING/INVALID_EVIDENCE/ACCOUNT_SCOPE_CHANGED。AI仅调用有权限读工具、生成草稿，确认后通过相同领域命令；不得直接改schedule/history、伪造答题。未到期默认自由练习，不返回成功推进。删除/撤回与任务链接处理须明确并保留必要最小引用。
## 7 迁移
保留旧stage、mastered、nextReviewAt、history、题图/答案图及来源；旧mastered映射为历史周期完成/自评，不当作独立答对。日期字符串按已知旧规则迁移，时区不明标uncertain，不造精确时间；旧history无稳定attempt_id时按旧记录ID及位置稳定导入，不捏造原题作答或时间；重复迁移可复算。预览新排期、允许用户保留或采纳，旧计划不可静默覆盖。


---
