# R0-05 计划与任务领域
状态 Proposed；CAT-D01–10及此前35项决策已批准。本文为需求和逻辑合同，不是业务代码。
## 1 旧项目证据与处置
| 来源 | 事实及风险 | 处置 |
|---|---|---|
| server/app/schemas/task.py TaskValue | done 0/1、dueDate空字符串、estimatedMin默认0、dayPeriod三值 | 状态机、可空估时、排期/截止分离 |
| web/src/stores/tasks.js add/toggle/rangeRate | 默认今日、phase字符串、切换done及doneAt、按当前到期日期统计 | 独立计划实体、事件、历史队列 |
| web/src/views/TasksView.vue doneList | 最近30条，今日逾期独立，投入与估时显示 | 保留分组及计时入口，补分页、筛选与无排期 |
| server/app/routers/v3.py rollover_tasks | 今日未完成直接改dueDate为明日并写LearningChange | 预览影响、保留原定日期、截止不变，统一命令 |
| server/app/services/task_imports.py | 按消息导入收据幂等、未知科目回退other、撤销保护修改/完成项 | 继承幂等与保护，未匹配显式确认，额外保护关联学习事实 |
这些是静态证据，不宣称已复现所有缺陷。
## 2 层级和事实所有权
备考档案（可无院校/考试日期）→阶段目标→周期计划（月/周/自定义）→任务。任务可直接创建，无需强制拥有上级计划；每任务至多一个主计划归属，其他视图仅引用同一ID。年路线图由阶段组成，不强制预生成全年每日任务。阶段可有起止日、里程碑、可量化目标与验收依据；周期计划可跨月，但同类型同范围的活跃计划重叠须提醒或拒绝重复主归属。阶段与计划完成由本人确认，进度汇总只供参考。临时任务也能计入实际学习，不自动插入过去的计划分母。科目、分类是引用，不复制目录内容。
| 逻辑实体 | 字段及约束 |
|---|---|
| milestones | id, profile, title, target_date nullable, criteria, state, revision |
| plans | id, profile, parent_optional, kind, range, timezone, goal_snapshot, state, revision |
| tasks | id, owner, profile, primary_plan nullable, parent_task nullable, subject nullable, title, criteria, priority, estimate_seconds nullable, original_scheduled_day nullable, scheduled_day nullable, deadline_at nullable, status, revision, source_ref |
| task_schedule_blocks | task_id, start_at, end_at, timezone, pinned, revision；一个任务可分多个时段，不复制任务 |
| task_events | id, task_id, actor, command_id, prior/new_state, previous/new_schedule, occurred_at, recorded_at, reason, revision；追加记录 |
| plan_baseline_versions | plan_id, revision, cutoff, cohort(task_id, planned_day, estimate), reason；不可变 |
| recurring_series/occurrences | series_id, recurrence_rule, zone, revision, occurrence_key, task_id；唯一(series_id, occurrence_key) |
| scheduling_drafts | input_snapshot, expected_revisions, config_version, changes, warnings, expires_at, state |
| availability_rules/blocks | profile, weekly windows, exceptions, fixed commitments, timezone, revision |
任务不是学习时间事实；专注领域唯一拥有计时事实。逻辑字段不等于冻结ERD。父子任务仅一层候选，防循环；容器型父任务不进入完成率分母，其子任务是执行单位，父任务汇总不重复统计；若父任务还有独立实际工作，拆出子任务。
## 3 任务状态机
草稿 draft→待办 todo→执行中 in_progress↔暂停 paused→完成 done；todo/in_progress/paused→canceled；done→todo（重开留事件），canceled→todo（恢复留事件）；历史归档是可见性不是任务状态。todo可直接完成，不必先计时；暂停任务不自动暂停计时，UI可请求专注领域联合操作并显示各自结果。逾期、今日、阻塞、未排期为派生标签，不是互斥状态。取消和软删除不抹掉历史，存在计时/复习事实时保留关联。永久删除由数据权利流程处理。计划发布/完成/归档与任务状态分离，不自动批量完成子项。
## 4 时间语义
original_scheduled_day为首次正式安排日，未排期首次安排时填充，此后不变；scheduled_day可变；deadline_at为明确最后期限，不因结转自动修改；completed_at由事件派生，重开保留历史。全天任务使用学习日，不把午夜UTC当截止；明确截止可设具体时间或该学习日结束，UI标注。日期、时区及学习日统一参照R0-06已批准原则及待冻结工程参数；默认北京时间候选，历史事实不因时区变化重归日。客户端离线事件保留实际发生/服务端接收时间，异常时钟标记待校正。
## 5 完成统计合同（候选）
三种独立口径：计划兑现率=原始计划队列中截至原计划周期结束已完成且未重开的任务数/基线队列数；按首次承诺或明确发布的基线版本固定分母，后续取消、延期、删除均不静默移出原队列，显示原因；修订版本另报，不覆盖原版。当前排期完成率=当前日期范围内有效任务已完成数/当前有效任务数，注明实时可变；实际完成量=范围内发生有效完成事件的独立任务数，重开后再次完成同日去重，跨日可分别展示事件但跨区间按任务去重。空分母显示不适用；未同步/冲突不伪装0；旧历史按可获得证据标记无法重建原始基线。任务完成率不等于学会、有效时长、录取概率。例：计划5项，原定日完成3项，延期1项，取消1项，则原计划兑现率3/5=60%；当前有效队列可能为3/3，不可宣传为原计划100%。迟完成单独显示，不追溯改原截止达成。基线生成时机（日计划发布或首次承诺）、时区及离线补报政策须Owner批准后冻结。
## 6 命令和一致性
所有手工、模板、AI、结转、复习生成任务进入同一领域命令。create/update/schedule/complete/reopen/cancel/archive/batch/commit-draft；每命令含op_id、expected_revision（创建0）、owner从会话取得、scope、payload；相同op_id同内容返回已有结果，不同内容冲突；批量默认原子提交，任何版本不匹配返回冲突及当前差异；事件和变更、outbox同事务。完成后禁止后台或AI直接改事实。离线支持个人任务草稿和单任务命令，跨设备并发拒绝静默覆盖，用户选择合并/重新提交；涉及多任务调度与共享配置的命令在线校验。撤销为新反向命令，仅对未修改且无依赖事实的对象自动撤销，其余展示保留原因。不可复用操作ID掩盖新意图。逻辑API：GET /me/tasks?scope=&status=&cursor=；POST /me/tasks/commands；GET /me/plans/{id}/baselines；POST /me/plans/drafts/{id}/commit；非最终OpenAPI。

v1.5：PLAN-D01–09 已批准（见16），本文技术参数、接口和实现细则仍为候选，测试未运行。


---
