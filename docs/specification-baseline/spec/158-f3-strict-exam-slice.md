# 严格模考及评分切片
依据远程F2 71/75、SM15–20、TX05/06及本地M04/M07；仅候选。所有锁/约束、业务验收尚未执行。
| 合同 | 场景 | 权威 | 事务及守卫 | 事件边界 | 负例 |
| --- | --- | --- | --- | --- | --- |
| EX14-01 | 固定试卷与开考 | papers→paper_versions→exam_attempts | 授权私人/公开卷和已发布版本，记录kind、retry_index、固定时间/评分规则；严格模式须具备合法题组和截止规则；录分模式不伪造严格计时；重做新attempt。 | ExamStarted仅真实开考 | 未授权卷、缺证据严格卷拒绝；卷变更不改运行中的attempt |
| EX14-02 | 在线保存与接管 | exam_attempts→exam_answer_versions | TX06先授权真实attempt及当前会话设备；锁attempt后读取服务器时间，核验in_progress、write_epoch及截止；题项必须固定卷，按item的answer_revision CAS，服务端追加版本。接管锁同attempt且epoch递增、旧设备失效、不改deadline。 | ExamAnswerSaved/ExamWriterTakenOver仅真实版本 | 旧epoch、错卷、截止边界拒绝权威写；幂等重试返回已提交的安全回执 |
| EX14-03 | 截止封存与手动交卷 | exam_attempts→exam_submissions→submission_answers | deadline为半开边界；保存与交卷/Worker共同锁attempt；建议以取得attempt锁后的可信服务器时间判断是否仍可保存，不能信客户端observed_at。达到截止只封存此前已合法提交的各item最新版本；唯一submission(attempt_id)，固定清单hash由服务端计算，空卷亦有submission。 | ExamSubmitted仅唯一真实封存 | 截止与提交并发仅一submission；晚到候选不得进入清单；Worker延迟不延长答题 |
| EX14-04 | 离线候选与裁决 | exam_answer_candidates | M04独立实体；同attempt/device/client_op_id唯一，request_hash匹配重放；candidate只pending→rejected/retained_non_strict；正式答案FK绝不指候选。另核定非严格证据的展示和留存，不修改已封存版本。 | CandidateRecorded/Resolved只刷新候选投影 | 客户端时间在截止前但服务器迟到仍不是正式答案；同键异hash拒绝；旧设备候选不得获得正式成绩 |
| EX14-05 | 客观评分与主观建议 | exam_submissions→exam_score_versions→exam_item_scores | 固定评分依据及题项/选做规则；确定性客观评分可由域服务产生；主观AI建议需要真实已交付Run及授权、固定submission/rubric、仅草稿；未评分null不等于零。评分确认追加版本、更新current_score_version CAS。 | ExamScoreRevised仅确认新成绩版本 | 严格考试未封存禁止本场AI；Run未交付/来源不匹配拒绝；分数超上限拒绝；确认不重写submission |
| EX14-06 | 成绩组合及比较 | exam_combinations/exam_combination_items | 同档案、同尝试唯一组合关联；指标须核对科目、满分、评分规则、选做和可比性，不能把缺失或未确认记0；重做独立成绩。 | 组合投影非正式成绩变化 | 不同规则/满分不静默合并；跨账号尝试拒绝 |
