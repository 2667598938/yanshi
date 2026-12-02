# 135 62工具独立DTO及七项专用服务合同
39旧工具结构来自远程候选工具注册；按v2.7.10已确认白名单递归裁剪，保留nullable、精确整数和小数表示。cursor由运行时保管；模型不能提供主体、凭据、调用键或外发许可。Owner配置及Studio改用v2.7.8类型化输入候选，适配器未验；其余历史结构并不意味着领域约束已闭合。23新增工具沿用原独立schema并补运行守卫。所有工具关闭。

| 工具 | 服务候选 | 职责 | 守卫 |
|---|---|---|---|
| user.time.now | time.read_clock | 读取服务端可信UTC及已验证IANA时区；本地日期由同一时钟计算 | 禁止把客户端时间作权威，未知时区拒绝或显式未知 |
| user.goals.get | profile.query_goals | 读取本人档案及目标版本、官方证据状态，不采纳 | 目标ID须与本人档案绑定；未知值不补造 |
| user.mistake.edit.propose | review.draft_mistake_edit | 创建错题修订草稿并绑定problem/answer/entry版本，不改正式事实 | 同一错误题目的版本不可混写，确认后仍需CAS |
| owner.provider.health | ai.query_provider_health | 读取已注册provider/version就绪及水位，脱敏，不主动产生付费请求 | 未知非健康；不返回密钥/endpoint秘密 |
| owner.moderation.queue | content.query_review_queue | 按治理权限投影待审核元数据和证据引用 | 不直接返回私人正文，工单目的、范围与期限 |
| owner.campaign.propose | commerce.draft_campaign_change | 活动版本/预算/适用规则草稿，不激活或调账 | 旧承诺不变；预算及价格、发布审批独立 |
| owner.moderation.propose | content.draft_moderation_action | 基于授权审核对象生成建议，正式处理独立确认 | 不得直接删作者数据或封禁；独立申诉路径 |

| 工具 | 类型 | 服务或操作 | 状态 |
|---|---|---|---|
| user.catalog.search | read | catalog.institutions.list | proposed-disabled |
| user.catalog.compare | read | catalog.compare | proposed-disabled |
| user.profile.get | read | profile.profiles.list | proposed-disabled |
| user.profile.subjects | read | profile.subjects.list | proposed-disabled |
| user.plans.list | read | planning.plans.list | proposed-disabled |
| user.tasks.list | read | planning.tasks.list | proposed-disabled |
| user.focus.current | read | focus.current.get | proposed-disabled |
| user.focus.history | read | focus.history.list | proposed-disabled |
| user.mistakes.list | read | review.mistakes.list | proposed-disabled |
| user.review.queue | read | review.queue.get | proposed-disabled |
| user.exam.papers | read | exam.papers.list | proposed-disabled |
| user.exam.attempt | read | exam.attempt.get | proposed-disabled |
| user.material.list | read | material.library.list | proposed-disabled |
| user.analytics.query | read | analytics.query | proposed-disabled |
| user.analytics.evidence | read | analytics.drilldown | proposed-disabled |
| user.rooms.list | read | social.rooms.list | proposed-disabled |
| user.room.members | read | social.room.members.list | proposed-disabled |
| user.wallet.summary | read | commerce.wallet.get | proposed-disabled |
| user.order.get | read | commerce.order.get | proposed-disabled |
| user.preferences.get | read | profile.preferences.get | proposed-disabled |
| owner.metrics.query | read | operations.analytics.summary | proposed-disabled |
| owner.capabilities.list | read | operations.capabilities.list | proposed-disabled |
| owner.config.list | read | operations.config.list | proposed-disabled |
| owner.jobs.list | read | operations.jobs.list | proposed-disabled |
| user.profile.target.propose | proposal | profile.target.adopt | proposed-disabled |
| user.task.create.propose | proposal | planning.task.create | proposed-disabled |
| user.task.edit.propose | proposal | planning.task.edit | proposed-disabled |
| user.task.reschedule.propose | proposal | planning.task.reschedule | proposed-disabled |
| user.task.complete.propose | proposal | planning.task.complete | proposed-disabled |
| user.task.cancel.propose | proposal | planning.task.cancel | proposed-disabled |
| user.mistake.capture.propose | proposal | review.entry.capture | proposed-disabled |
| user.exam.prepare.propose | proposal | exam.paper.create | proposed-disabled |
| user.material.annotation.propose | proposal | material.annotation.create | proposed-disabled |
| user.cloze.create.propose | proposal | material.card.publish | proposed-disabled |
| user.report.create.propose | proposal | analytics.report.create | proposed-disabled |
| user.post.propose | proposal | content.publication.create | proposed-disabled |
| owner.policy.propose | proposal | operations.config.draft | proposed-disabled |
| owner.release.prepare.propose | proposal | operations.release.create | proposed-disabled |
| owner.studio.propose | proposal | operations.studio.draft | proposed-disabled |
| user.time.now | read | time.read_clock | proposed-disabled |
| user.goals.get | read | profile.query_goals | proposed-disabled |
| user.calendar.free_slots | read | planning.schedule.preview | proposed-disabled |
| user.plan.adjust.propose | proposal | planning.schedule.preview,planning.schedule.apply | proposed-disabled |
| user.focus.start.propose | proposal | focus.session.prepare,focus.session.start,focus.lease.acquire | proposed-disabled |
| user.focus.pause.propose | proposal | focus.session.pause | proposed-disabled |
| user.focus.end.propose | proposal | focus.session.finish | proposed-disabled |
| user.review.history | read | review.history.list | proposed-disabled |
| user.mistake.edit.propose | proposal | review.draft_mistake_edit | proposed-disabled |
| user.review.plan.propose | proposal | review.plan.preview | proposed-disabled |
| user.exam.score.suggest | proposal | exam.score.suggest | proposed-disabled |
| user.exam.redo.plan.propose | proposal | planning.schedule.preview,planning.schedule.apply | proposed-disabled |
| user.material.read_selection | read | material.selection.get | proposed-disabled |
| user.notes.save.propose | proposal | material.create,material.annotation.create | proposed-disabled |
| user.cloze.list | read | material.cards.list | proposed-disabled |
| user.social.my_status | read | social.room.members.list,focus.current.get | proposed-disabled |
| user.share.propose | proposal | social.share.create | proposed-disabled |
| user.preferences.change.propose | proposal | profile.preference.update | proposed-disabled |
| owner.provider.health | read | ai.query_provider_health | proposed-disabled |
| owner.policy.diff | read | operations.release.diff | proposed-disabled |
| owner.moderation.queue | read | content.query_review_queue | proposed-disabled |
| owner.campaign.propose | proposal | commerce.draft_campaign_change | proposed-disabled |
| owner.moderation.propose | proposal | content.draft_moderation_action | proposed-disabled |

最小输出≠允许外发；必要业务ID由授权门控制，草稿hash不是凭证。7项只提出专用服务合同，未注册HTTP路由，也未实现。
