# 35项新增原子候选支持

逐项对照远程实际操作守卫/请求结构，原编号和原文不变。直接支持仅说明接口有可核对的相关能力，不说明需求所有条件已覆盖。165+35=200，剩余355仅父级。所有not_run。

| ID | 原要求 | operationId | 具体证据 | 剩余缺口 |
| --- | --- | --- | --- | --- |
| PLAN-D03-R02 | 科目目标 | profile.goals.daily.set | 请求含profile_id、subject_id、target_seconds；原目标归profile | 目标版本和未知状态实测 |
| MAT-D01-R01 | 文件图片PDF链接笔记 | material.create | kind、object_id、external_uri、text_body；类型互斥 | 具体图片/PDF/扫描授权待核 |
| MAT-D03-R03 | 撤权 | social.share.revoke | expected_revision；立即阻断 | 撤权与读流竞态未验 |
| CLZ-D01-R01 | 手动制卡 | material.card.publish | prompt、kind、blanks手动制卡 | 卡片版本校验 |
| CLZ-D01-R03 | 多空问答 | material.card.publish | blanks及多空稳定键 | 空键唯一和题型结构 |
| CLZ-D01-R04 | 独立回忆/辅助证据 | review.occurrence.settle | evidence、assistance分开 | 真实证据语义 |
| CLZ-D01-R05 | 统一复习引擎 | review.cycle.enroll,review.occurrence.settle | enroll接受card_id；settle接受card_version_id | 正式轮唯一及卡片目标归属 |
| AI-D02-R01 | Owner接入 | operations.ai.provider_draft | endpoint_ref/secret_ref/config | 真实供应商及注册配置未闭合 |
| AI-D02-R02 | 动态模型目录 | ai.models.list | 动态读取候选可用目录 | 真实模型就绪 |
| AI-D02-R03 | 逐能力核验 | operations.ai.model_verify | 固定model-version验证及step_up | 逐能力fixture |
| AI-D03-R02 | 自动仅本地指定 | ai.quote.create | route和model_version_id请求 | 路由枚举与不可静默外发 |
| AI-D05-R01 | 显式版本确认 | ai.proposal.confirm | version_id/hash/expected_revision | 真实确认及权限 |
| AI-D05-R03 | 冲突 | ai.proposal.revise,ai.proposal.confirm | CAS及旧hash失效 | 并发及旧版本拒绝 |
| AI-D09-R02 | 重放 | ai.run.events | run_id固定且重放不新run | seq及保留期 |
| AI-D10-R03 | 报价预占 | ai.quote.create,ai.run.start | quote_id/hash，原子预占后dispatch | 额度全局分配 |
| AI-D10-R05 | Owner只计量 | ai.owner.run.start | Owner独立路径且无用户钱包 | 成本和计量实测 |
| SOC-D01-R02 | 拉黑 | social.block.create | blocked_id与撤权优先 | 关系授权竞态 |
| SOC-D02-R01 | 可见性与准入分离 | social.room.create | discoverability与admission_mode独立 | 可见性与准入规则 |
| SOC-D02-R02 | 固定临时 | social.room.create | room_kind | 临时房生命周期 |
| SOC-D02-R04 | 邀请申请 | social.room.join,social.room.join_review | invite_code与申请审核 | 不提前激活成员 |
| SOC-D03-R02 | 单位置 | social.position.enter | 单位置守卫及device_id | 跨房接管epoch |
| SOC-D04-R01 | 实时状态与计时独立 | social.position.exit | epoch退出位置不退成员；计时独立 | 计时不停止的负例 |
| SOC-D05-R02 | 字段/历史范围独立授权 | social.share.create | field_mask/history_from/history_to | 字段级权限 |
| SOC-D05-R04 | 撤权 | social.share.revoke | 立即阻断 | 当前权限线性化 |
| SOC-D07-R01 | 学习动态评论收藏 | content.comment.create,content.favorite.set | 评论正文及独立收藏开关 | 动态入口及权限另核 |
| SOC-D08-R05 | 举报申诉 | content.report.create,content.appeal.create | 举报目标及本人申诉 | 治理审计 |
| COM-D02-R03 | 验证后售卖 | commerce.offers.list | 只售验收权益 | 可售就绪的真实门 |
| COM-D03-R02 | 季年按月 | commerce.subscription.cycles | 独立服务月真实发放查询 | 季度/年度按月算法待验 |
| COM-D04-R01 | 会员月额到期 | commerce.wallet.buckets | 期限来源查询 | 会员额度到期边界 |
| COM-D11-R02 | 原交易试算 | commerce.refund.quote | order_id/payment_transaction_id | 试算持久化和原交易退款 |
| OWN-D01-R01 | Owner可视化预览用户端 | operations.studio.preview | scenario_key和fixture_version隔离预览 | 同渲染器未实现 |
| OWN-D04-R03 | 合成隔离 | operations.studio.preview | 合成隔离守卫 | 真实数据不进入fixture |
| OWN-D05-R01 | 保留校园轮播 | operations.studio.pages | 轮播与状态保护 | 所有manifest不能删除校园轮播 |
| OWN-D12-R02 | 有界急停 | operations.emergency.stop | scope_key/reason/step_up；保留退款数据权利 | 有界紧急停用 |
| OWN-D14-R02 | 隐私请求 | operations.data.delete | scope_keys、确认及逐域删除 | 本人数据权利和传播 |
