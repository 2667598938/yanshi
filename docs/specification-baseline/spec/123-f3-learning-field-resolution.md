# 学习域字段语义增量

从远程旧field-audit-learning实际歧义/未定位项选择22个不同于上轮178的出现位置；核对F2实际字段。JSON内嵌路径是注册结构候选而非物理列。

| 操作 | 位置 | 字段 | 权威/候选 | 守卫 | 状态 |
| --- | --- | --- | --- | --- | --- |
| planning.tasks.list | response | /items/*/revision | tasks.revision | 仅本人任务列表版本，不返回task_events.revision | candidate |
| planning.task.create | response | /data/revision | tasks.revision | 新任务当前行版本；事件版本独立 | candidate |
| planning.task.edit | response | /data/revision | tasks.revision | 正式编辑后任务新版本，重放同回执 | candidate |
| planning.task.reschedule | path | /task_id | tasks.id | 当前profile/account归属；不接受事件/义务ID | candidate |
| planning.task.reschedule | response | /data/revision | tasks.revision | 新排期版本；原基线义务不随之改变 | candidate |
| focus.history.list | response | /items/*/review_state | focus_sessions.review_state / focus_fact_versions.review_state | 历史DTO未明确当前session审查态还是所选fact态；须拆字段或锁定语义 | blocked |
| focus.history.list | response | /items/*/source_kind | focus_fact_versions.source_kind | 正式事实来源与session初始来源不同；未裁决候选及legacy条目须显式区分 | blocked |
| focus.history.list | response | /items/*/revision | focus_sessions.revision | 若id是session，CAS版本必须来自session；历史事实另fact_version；legacy项结构待核 | blocked |
| review.occurrence.settle | path | /occurrence_id | review_occurrences.id | 同本人target/cycle，非attempt或settlement的ID | candidate |
| review.occurrence.settle | response | /data/settlement_id | review_settlements.id | 正式唯一结算，候选或自由练习无正式settlement | candidate |
| review.occurrence.settle | response | /data/next_occurrence_id | review_occurrences.id | 实际创建下一正式轮时才返回；无下一轮为null | candidate |
| exam.answer.save | request | /response/kind | paper_items.kind + answer_schema | 按固定题版本判别答案种类，不信客户端kind；映射表未冻结 | blocked |
| exam.answer.save | response | /data/answer_id | exam_answer_versions.id | 合法在线保存产生的版本ID，非题ID | candidate |
| material.create | response | /data/version_id | material_versions.id | 实际创建的初版、同materials/account | candidate |
| review.occurrence.settle | request | /response/text | review_attempts.response/text | 题/卡固定版本及response注册结构，正式结算与自由练习独立；字段形状/互斥规则待冻结 | blocked |
| review.occurrence.settle | request | /response/choice_keys/* | review_attempts.response/choice_keys/* | 题/卡固定版本及response注册结构，正式结算与自由练习独立；字段形状/互斥规则待冻结 | blocked |
| review.occurrence.settle | request | /response/blanks/*/blank_key | review_attempts.response/blanks/*/blank_key | 题/卡固定版本及response注册结构，正式结算与自由练习独立；字段形状/互斥规则待冻结 | blocked |
| review.occurrence.settle | request | /response/blanks/*/response | review_attempts.response/blanks/*/response | 题/卡固定版本及response注册结构，正式结算与自由练习独立；字段形状/互斥规则待冻结 | blocked |
| exam.answer.save | request | /response/text | exam_answer_versions.response/text | 固定卷paper_items.answer_schema、deadline、writer_epoch、CAS；字段形状/互斥规则待冻结 | blocked |
| exam.answer.save | request | /response/choice_keys/* | exam_answer_versions.response/choice_keys/* | 固定卷paper_items.answer_schema、deadline、writer_epoch、CAS；字段形状/互斥规则待冻结 | blocked |
| exam.answer.save | request | /response/blanks/*/blank_key | exam_answer_versions.response/blanks/*/blank_key | 固定卷paper_items.answer_schema、deadline、writer_epoch、CAS；字段形状/互斥规则待冻结 | blocked |
| exam.answer.save | request | /response/blanks/*/response | exam_answer_versions.response/blanks/*/response | 固定卷paper_items.answer_schema、deadline、writer_epoch、CAS；字段形状/互斥规则待冻结 | blocked |

focus_sessions.current_fact_revision已存在；历史事实与当前会话版本不可混用。剩余其他旧歧义/未定位由482减至460项未登记处置；新增候选仍未冻结。
