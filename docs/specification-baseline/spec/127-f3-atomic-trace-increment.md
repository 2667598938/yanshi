# 127 原子需求直接支持增量

原555编号、文字、原有追踪均保持；新增47项直接候选支持，累计247/555。仅标记至少部分直接支持；如灰度、外发和账本规则仍阻断，不能视为整项闭合。

| 编号 | 需求 | 候选服务 | 必要守卫/缺口 |
| --- | --- | --- | --- |
| HOME-D05-R01 | 草稿 | operations.release.create | 创建实际草稿，未发布 |
| HOME-D05-R02 | 校验 | operations.release.validate | 校验真实依赖；不伪造就绪 |
| HOME-D05-R03 | 预览 | operations.studio.preview | 仅合成预览，真实业务零写入待测 |
| HOME-D05-R05 | 回滚 | operations.release.rollback | 新回滚版本，不回滚事实 |
| HOME-D08-R01 | 一次性恢复凭证 | identity.recovery.complete | 一次性用途凭证，F0阻断 |
| HOME-D08-R02 | 本人设密 | identity.recovery.complete | 本人设置新密码，不允许Owner代设 |
| AI-D05-R02 | 幂等回执 | ai.proposal.receipts | 逐组领域回执，同键同hash不重复执行 |
| AI-D06-R02 | 来源 | ai.context.authorize,analytics.drilldown | 明确上下文引用及证据，外发独立 |
| AI-D09-R01 | UTF-8流 | ai.run.events | UTF-8 SSE，任意字节拆分及重连测试 |
| AI-D09-R03 | 终态/部分交付 | ai.run.events,ai.run.receipt | 结果终态与计量终态独立 |
| AI-D10-R01 | 低高档 | ai.quote.create,ai.run.start | 本地/接入模型分档报价；费率待核 |
| AI-D10-R02 | 个人钱包 | ai.run.start,ai.run.receipt | 本人钱包预占/结算；范围分配待核 |
| AI-D10-R04 | 一次结算 | ai.run.receipt | 唯一结算回执；重复事件不二次扣费 |
| SOC-D02-R03 | 房主协管 | social.room.join_review,social.room.transfer.accept | 当前房主协管及转让资格核验 |
| SOC-D03-R01 | 多房成员 | social.room.join,social.room.members.list | 多房成员归属与单位置独立 |
| SOC-D04-R04 | 撤权 | social.share.revoke | 撤权同步阻断，异步清理独立 |
| SOC-D05-R01 | 最低状态 | social.room.members.list | 状态必显且按viewer过滤 |
| SOC-D07-R02 | 受权分享 | content.feed.list,content.publication.create | 当前内容授权；草稿不等于公开 |
| SOC-D07-R03 | 内容治理 | content.report.create,content.appeal.create,content.publication.review | 举报、申诉、审核独立 |
| SOC-D08-R01 | 好友私信 | social.message.send,social.messages.list | 线程按好友权限，陌生默认禁发待验 |
| SOC-D08-R02 | 房间留言 | social.message.send,social.messages.list | 房间线程及成员资格 |
| SOC-D08-R04 | 幂等送达 | social.message.send | client_message_key幂等，送达独立 |
| SOC-D09-R01 | 自愿排行挑战 | incentive.challenge.join | 自愿参加且锁规则 |
| SOC-D09-R04 | 版本 | incentive.challenge.join | 挑战版本路径，旧规则保留 |
| COM-D01-R02 | 月季年 | commerce.offers.list,commerce.order.quote | 月季年SKU合同，按月发额 |
| COM-D01-R03 | 独立Token包 | commerce.offers.list,commerce.order.quote | 独立Token SKU及报价 |
| COM-D04-R02 | 购买包无固定到期 | commerce.wallet.buckets | 购买桶无固定到期；不能凭展示证明消费规则 |
| COM-D04-R03 | 赠额明示期限 | commerce.wallet.buckets | 赠额期限可见且真实 |
| COM-D07-R03 | Owner只记量 | ai.owner.run.start | 独立Owner受众，无用户钱包 |
| COM-D08-R01 | 无交付释放 | ai.run.receipt | 无交付释放，结算事实可查 |
| COM-D08-R02 | 部分可核验结算 | ai.run.receipt | 部分交付结算，原始计量证据待核 |
| COM-D09-R02 | 回调查单 | commerce.callback.receive,commerce.payment.check | 真实验签与服务端查单，渠道仍关闭 |
| COM-D11-R05 | 对账 | commerce.owner.statements.list | 账单匹配状态，不代替实时查单 |
| COM-D13-R03 | 规则锁定 | commerce.owner.campaign.activate,ai.quote.create | 报价冻结活动规则，实际预算待核 |
| OWN-D03-R01 | 全站能力配置注册 | operations.config.list,operations.config.draft | 注册键、schema与权威引用 |
| OWN-D03-R04 | 就绪状态 | operations.config.list,operations.capabilities.list | 真实readiness，不以配置存在冒充就绪 |
| OWN-D04-R02 | 注册组件页面 | operations.studio.pages | 注册页面及组件候选 |
| OWN-D05-R02 | 授权素材 | content.asset_collections.list,operations.studio.draft | 授权素材及撤权门控 |
| OWN-D06-R02 | 定时灰度回滚 | operations.release.publish,operations.release.rollback | 定时字段和新回滚版本；灰度具体合同仍待核 |
| OWN-D07-R02 | 独立MFA | identity.owner.login | 独立MFA，F0阻断 |
| OWN-D08-R02 | 受控恢复 | identity.owner.recovery_assist | 仅协助核验，禁止代设密码 |
| OWN-D10-R02 | 只记量 | ai.owner.run.start | 只计量，不扣个人钱包 |
| OWN-D11-R01 | 统一运营指标 | operations.analytics.summary | 统一指标与版本 |
| OWN-D11-R02 | 质量水位 | operations.analytics.summary | 水位及数据质量未知态 |
| OWN-D12-R01 | 健康告警作业事故 | operations.overview.get,operations.jobs.list,operations.incidents.list | 工作区候选真实健康、作业和事故 |
| OWN-D13-R03 | 恢复演练 | operations.restore.drill | 隔离恢复演练，业务验收未运行 |
| OWN-D14-R01 | 追加审计 | operations.audit.list | 脱敏审计查询；追加不可变性待验证 |

F4布局、交互、无障碍及F5运行验收另设门，不通过泛化接口虚报覆盖率。
