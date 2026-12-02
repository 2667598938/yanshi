# 学习AI工具合同
12项逐服务准入复核，62项仍全部禁用。对当前Run中生成评分建议的工具，仅在已封存考试、已核授权和实际交付后持久化草稿；不得要求同一Run在执行尚未结束时已经完成，也不由工具重复启动收费Run。候选HTTP exam.score.suggest 接受已交付Run引用，非模型直接调用的代理。
| 工具 | 服务 | 守卫 |
| --- | --- | --- |
| user.review.history | review.history.list candidate | target root current scope; stable ordered history; runtime-only cursor; no raw answers; strict exam protection before reads |
| user.review.plan.propose | review.plan.preview candidate + explicit adoption gap | preview frozen occurrence revisions and budget; confirmation changes schedule/tasks only through domain commands; never settle/advance review |
| user.exam.score.suggest | exam.score.suggest candidate / M06,M05 | fixed submission + attempt revision + rubric; stage only after exam sealed; current Run result delivery must be evidenced independently, no recursive invocation; user confirmation creates new score version |
| user.exam.redo.plan.propose | planning.task draft with exam source | read confirmed attempt/score versions; create learning plan draft only, no new exam or score automatically |
| user.material.read_selection | material.selection.get candidate / M07,M05 | locator against fixed material/extraction version, current reference; text unavailable explicit; no storage URL; egress gate after read before actual send |
| user.material.annotation.propose | material.annotation.create | fixed locator and author rights; only draft; recheck at confirm; not modify original |
| user.cloze.list | material.cards.list + deck projection | own cards/authorized deck and current fixed version; runtime cursor; no answers |
| user.cloze.create.propose | material.card.publish | require >=1 blank; blank_key and ordinal unique by semantic validator; matching rules and correct answers candidate; no auto settle |
| user.mistake.capture.propose | review.entry.capture | bind evidence & attachment permission; never label generated answer verified |
| user.mistake.edit.propose | specialized mistake draft | keep nonempty changed fields; distinguish null clear; no overwrite previous answer versions |
| user.review.queue | review.queue.get | only active cycle, pending/due eligible occurrence; no reference answers |
| user.exam.attempt | exam.attempt.get | strict in_progress blocks answer/rubric/score hints; return permitted status/deadline only while active |
