# 134 13组F2及32接口合并门
承接118–120。新增明确不可破坏的不变量及并发反例，不修改正式字典，不批准具体字段或DDL。

| 组 | 不变量 | 负例 | 预期 |
|---|---|---|---|
| M01 | 拆分前后同一root obligation，叶节点集合无环、无重叠；已完成证据不复制 | 同draft重复提交只一条split；同根并发拆分一方CAS冲突 | 原兑现率分母不增加，叶节点完成与实际时长独立 |
| M02 | 系列+原发生日稳定唯一；编辑版本不能换历史键 | 两个Worker同日物化，唯一键仅一实例 | 历史时区、例外及日期保持 |
| M03 | 新候选独立；旧有效事实仅原子切换后变更指针 | 重复裁决、旧revision、重叠区间拒绝 | 统计与奖励按实际有效事实重算、冲正独立 |
| M04 | attempt+item+client_op独立候选；固定paper版本及原epoch | 截止与晚到并发，候选不能写正式answer/submission | 候选不改变严格成绩及竞争资格 |
| M05 | 同意目的/接收方/字段/期限与授权版本绑定；记忆保存与外发分开 | 撤权先提交，随后旧grant外发拒绝 | 已合法发送字节不可撤回；未来读取阻断 |
| M06 | 提交、rubric、run、评分版本锁定；建议不是分数 | strict进行中或非本场run拒绝；确认旧评分CAS | 手工或AI建议仅通过正式新score版本 |
| M07 | 资料版本+提取版本+定位；对象与业务reference同权限 | 更换提取版本后旧定位不能默默指向新文本 | 摘录、书签不产生学习时长 |
| M08 | 快照=账号+设备+流+epoch+水位+摘要 | 快照生成中撤权、并发变化；不可漏掉已提交变化 | 下载另鉴权、旧队列不复活授权 |
| M09 | 授权来源明确；独立授权不能因解除好友误撤 | 解除好友与请求同时，派生授权立即拒绝 | 独立授权仍按当前隐私/拉黑检查 |
| M10 | 续费quote绑定订阅、term、币种、承诺及原版本 | 同时续费、旧term、迟到付款核对 | 同一付款唯一履约且期限不重叠 |
| M11 | 手动续费首发；自动签约、撤约、支付授权及提醒独立 | 取消未来自动扣费与已有付款竞态；真实渠道未核关闭 | 取消不撤销已付有效期限 |
| M12 | scope逻辑键+继承标记+新revision，不删除CAS证据 | 旧离线显式值重放到重置后的新revision拒绝 | 默认变更不覆盖显式选择 |
| M13 | 环境/作用域/领域版本/摘要/validator版本及ready同manifest | 并发发布、依赖漂移、旧generation刷新拒绝 | 原子切换；回滚新release而非恢复旧事实 |

| operationId | 模型缺口 | 锁序 | 反例 | 准入 |
|---|---|---|---|---|
| ai.owner.conversation.create | F0 | L05 | 初始branch同主体；无用户钱包 | blocked-not-merged |
| ai.owner.messages.list | M05 | read | 消息块最小投影、撤权后禁止旧页 | blocked-not-merged |
| ai.owner.context.authorize | M05 | L05 | 拒绝用户私人字段、接收方不匹配 | blocked-not-merged |
| ai.conversations.list | none | read | cursor不可跨主体复用 | blocked-not-merged |
| ai.memory.save | M05 | L05 | 保存同意不能代替外发授权 | blocked-not-merged |
| planning.task.start | none | L01 | 拆分父任务拒绝；不启动专注 | blocked-not-merged |
| planning.task.pause | none | L01 | 不暂停独立专注 | blocked-not-merged |
| planning.task.archive | M01 | L01 | archive不等于取消原承诺 | blocked-not-merged |
| planning.task.split.preview | M01 | L01 | 仅保存草稿，不退役叶 | blocked-not-merged |
| planning.task.split.apply | M01 | L01 | 旧hash/CAS拒绝；同draft一次 | blocked-not-merged |
| planning.series.create | M02 | L02 | 日期型原发生键；时间型阻断 | blocked-not-merged |
| focus.fact.revise | M03 | L03 | 只建候选，旧事实保持 | blocked-not-merged |
| focus.fact.delete | M03 | L03/L16 | 先撤权墓碑；不重复冲正 | blocked-not-merged |
| review.cycle.pause | none | TX05 | 不删除原due/轮次 | blocked-not-merged |
| review.cycle.resume | none | TX05 | 不自动增加正式轮次 | blocked-not-merged |
| review.history.list | none | read | 候选、自由练习、正式证据分开 | blocked-not-merged |
| review.plan.preview | review-adopt-gap | L17 | 缺独立adopt，不可用任意plan apply代替 | blocked-not-merged |
| exam.writer.takeover | M04 | L04 | 不改变deadline，旧epoch拒绝 | blocked-not-merged |
| exam.answer.candidate.submit | M04 | L04 | 申报epoch不是主写权；唯一op | blocked-not-merged |
| exam.answer.candidate.resolve | M04 | L04 | 不写封存答案或strict score | blocked-not-merged |
| exam.score.suggest | M06,M05 | L07 | 只草稿、禁止本场答疑 | blocked-not-merged |
| material.selection.get | M07,M05 | read | 无文本unknown；读取不自动外发 | blocked-not-merged |
| material.bookmark.create | M07 | TX17 | 不可改原资料；locator固定版本 | blocked-not-merged |
| sync.snapshot.get | M08 | read | GET不签发新下载grant | blocked-not-merged |
| social.friend.remove | M09 | L12 | 独立分享不无条件撤销；拉黑优先 | blocked-not-merged |
| social.room.dissolve | M09 | L12 | 终态后立即拒新加入，不停止个人计时 | blocked-not-merged |
| incentive.challenge.withdraw | none | TX14 | 不盲冲正其他奖励 | blocked-not-merged |
| commerce.subscription.renew_quote | M10 | L11 | 仅报价，不能预先发额；order接受需重验 | blocked-not-merged |
| commerce.subscription.cancel_renewal | M11 | L09 | 手动无签约不伪造撤约；未来渠道独立门 | blocked-not-merged |
| operations.release.diff | M13 | read | 脱敏差异；ready不伪造 | blocked-not-merged |
| operations.work_items.list | none | read | 禁止无条件私人正文 | blocked-not-merged |
| profile.preference.reset | M12 | L15 | 全组原子；旧离线版本拒绝 | blocked-not-merged |

所有32项继续阻断合并；缺口不靠新增接口数量关闭。
