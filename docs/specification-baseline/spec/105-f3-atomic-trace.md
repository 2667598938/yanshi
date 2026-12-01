# 555 原子要求增量直接追踪
保留154父决策、555稳定原子ID与原文本；本轮32候选操作对45条原子要求形成直接支持关联（54条边），不等于闭合。其余510条仍父级候选；所有not_run。采用接口支持与完整验收分离，避免任务开始被误认为整个生命周期完成。

| 原子ID | 原文 | 本轮支持合同 |
|---|---|---|
| AI-D06-R01 | 最小上下文 | ai.owner.context.authorize |
| AI-D06-R04 | 外发授权 | ai.owner.context.authorize |
| AI-D07-R01 | 多轮多端 | ai.conversations.list |
| AI-D07-R02 | 历史分支切换 | ai.conversations.list |
| AI-D07-R03 | 可控记忆及删除 | ai.memory.save |
| COM-D03-R01 | 公历月锚点 | commerce.subscription.renew_quote |
| COM-D03-R03 | 续费顺延 | commerce.subscription.renew_quote |
| COM-D10-R01 | 手动续费 | commerce.subscription.renew_quote |
| COM-D10-R02 | 自动续费另同意 | commerce.subscription.cancel_renewal |
| COM-D10-R03 | 显著取消与提醒 | commerce.subscription.cancel_renewal |
| EXM-D03-R03 | 可选AI建议 | exam.score.suggest |
| EXM-D03-R04 | 本人确认 | exam.score.suggest |
| EXM-D03-R05 | 非官方评分 | exam.score.suggest |
| EXM-D05-R02 | 单主写 | exam.writer.takeover |
| EXM-D05-R05 | 离线裁决 | exam.answer.candidate.submit、exam.answer.candidate.resolve |
| FOCUS-D05-R02 | 修订 | focus.fact.revise |
| FOCUS-D05-R03 | 删除 | focus.fact.delete |
| FOCUS-D05-R04 | 来源 | focus.fact.revise |
| FOCUS-D05-R05 | 竞争及自动奖励默认合规在线 | focus.fact.revise、focus.fact.delete |
| MAT-D02-R01 | 阅读批注书签 | material.bookmark.create |
| MAT-D02-R02 | 版本定位 | material.selection.get、material.bookmark.create |
| MAT-D02-R03 | 选区AI | material.selection.get |
| OWN-D06-R01 | 草稿差异影响校验审批 | operations.release.diff |
| OWN-D06-R03 | 跨域依赖就绪 | operations.release.diff |
| OWN-D08-R01 | 用户运营工单 | operations.work_items.list |
| OWN-D08-R04 | 最小访问 | operations.work_items.list |
| OWN-D10-R01 | Owner独立AI | ai.owner.conversation.create、ai.owner.messages.list、ai.owner.context.authorize |
| OWN-D10-R03 | 查询草稿 | ai.owner.messages.list |
| PLAN-D02-R02 | 暂停 | planning.task.start、planning.task.pause |
| PLAN-D02-R05 | 归档 | planning.task.archive |
| PLAN-D04-R02 | 拆分 | planning.task.split.preview、planning.task.split.apply |
| PLAN-D04-R05 | 不修改原承诺 | planning.task.split.preview、planning.task.split.apply |
| PLAN-D05-R01 | 重复系列 | planning.series.create |
| PREF-D02-R02 | 默认与个人分离 | profile.preference.reset |
| PREF-D02-R04 | 局部重置 | profile.preference.reset |
| PREF-D03-R02 | 多端版本 | sync.snapshot.get |
| PREF-D03-R04 | 冲突裁决 | sync.snapshot.get |
| REV-D04-R02 | 暂停恢复 | review.cycle.pause、review.cycle.resume |
| REV-D05-R01 | 正式复习与自由练习/多刷分离 | review.history.list |
| REV-D05-R02 | 证据和自评 | review.history.list |
| REV-D07-R01 | 按预算科目错因优先级排队 | review.plan.preview |
| REV-D07-R03 | 不重复时长 | review.plan.preview |
| SOC-D01-R01 | 好友申请接受解除 | social.friend.remove |
| SOC-D02-R05 | 转让解散 | social.room.dissolve |
| SOC-D09-R05 | 退出 | incentive.challenge.withdraw |

仍未处理的范围包括F4页面、游客本地存储/导入、完整目录搜索对比收藏、复试辅助、通知、重复例外、资料版本编辑、共学邀请与治理、会员运营全部流程、F0认证证据等；不得将接口支持数换算为全产品完成率。
