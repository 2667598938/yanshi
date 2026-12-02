# 错题及复习切片
依据远程F2 71/75、SM15–20、TX05/06及本地M04/M07；仅候选。所有锁/约束、业务验收尚未执行。
| 合同 | 场景 | 权威 | 事务及守卫 | 事件边界 | 负例 |
| --- | --- | --- | --- | --- | --- |
| REV14-01 | 捕获错题与答案 | mistake_entries→problems→problem_versions / answer_versions | 先锁本人profile/subject与来源权限；题干/图片、用户实际答案、参考答案及解释分别记录。新问题/答案版本、entry和Outbox同事务。来源仅声明不能标已核；用户可记录未知答案。 | 仅真实捕获后MistakeCaptured；AI只草稿 | 跨账号图片、无题干无合法图片、伪官方答案拒绝或降证据；空参考答案仍可记录 |
| REV14-02 | 注册目标及周期 | review_targets→review_cycles | 目标mistake_id XOR card_id；同账户；目标稳定，不因题目新版本复制；在target锁下至多一活动周期(active/paused)，归档后新周期新版本；规则版本固定。 | ReviewCyclePaused/Resumed只在状态真实变化时 | 两个并发加入仅一个活动周期；未批准间隔策略不物化 |
| REV14-03 | 延期与预览 | review_occurrences→review_schedule_events | TX05 target→cycle→occurrence；expected_revision绑定occurrence；original_due_at不改；新due_at与历史原因同事务。预览不写正式轮，采纳另确认；暂停保留原实例并停提醒，恢复按原计划重算待办，不批量视为完成。 | 事件仅真实调度变更；不以预览触发 | 重复延期幂等；旧版本拒绝；预览取消无事实 |
| REV14-04 | 正式复习结算 | review_attempts→review_settlements→review_occurrences | 锁target→cycle→occurrence；核对当前活动周期、目标版本及答案kind；服务端命令派生attempt.kind=scheduled；完整提交后唯一settlement(occurrence_id)、下一轮稳定(cycle_id,ordinal)，两者与outbox同事务。 | ReviewSettled仅正式结算成功 | 重复网络提交不产生新attempt/轮次/奖励；同键异hash冲突；暂停或旧离线仅候选 |
| REV14-05 | 自由练习及离线候选 | review_attempts | free/redo与scheduled独立，occurrence_id为空或仅受控来源关联，不进入正式settlement；客户端actual_at与received_at分离；不伪造focus事实。离线冲突先保留候选，裁决后的合法正式结果仍须通过原唯一门。 | 只记录真实练习事实；无自动ReviewSettled | 同一错题多次复刷可保留历史；不能用自由练习刷正式轮或竞争奖励 |
| REV14-06 | 复习历史及归档 | mistake_entries / review_targets / review_cycles | 本人历史按固定problem/card/answer版本显示；题目修订不改变旧attempt。归档先阻止新调度，取消/暂停提醒；恢复显式新策略，保留已结算历史；删除走数据权利与墓碑。 | 投影刷新非业务结算 | 归档后迟到提醒抑制；撤权后历史正文不可读；不能复用旧轮次 |
| REV14-07 | 多空制卡与答题 | cloze_cards→cloze_versions→cloze_blanks→review_attempts/cloze_attempt_parts | 每版blank_key及ordinal唯一，答案集合/匹配规则固定；正式结算属于review；各空结果为证据，整卡一次settlement。发布草稿经确认；不自动把模型生成答案视为已核。 | 卡创建/更新与复习结算独立 | 重复blank_key拒绝；部分缺答不伪全对；历史尝试仍指旧卡版本 |
