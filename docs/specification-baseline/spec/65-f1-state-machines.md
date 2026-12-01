# F1 全领域状态机目录（42组候选）
状态名是逻辑设计，不是最终DB枚举；未批准的转换、超时/限制保留Proposed。禁止将多个正交维度塞入一个status。每条转换的守卫、命令、事件、授权、事务、终态、重试、补偿及测试需在F2/F3细化。
| ID | 聚合/维度 | 合法候选路径 | 守卫 | 副作用/禁止 | 来源 |
|---|---|---|---|---|---|
| SM01 | identity.registration | draft→verified→confirmed→created；expired/rejected | 证明+协议+注册政策+唯一身份 | AccountCreated仅一次；失败无账户 | 62 |
| SM02 | identity.challenge | issued→verified→consumed；expired/locked/revoked | 用途、期限、尝试限制、原子消费 | OTP不能跨用途复用 | 62 |
| SM03 | identity.binding | pending→active→restricted/unlinked；换绑事务 | 保留可信方式及新证明、归属唯一 | 双解绑竞态锁账户；失败保留旧方式 | 14,62 |
| SM04 | identity.session | active→revoked/expired | audience、credential lineage及epoch | 撤权阻断流/旧令牌 | 14,62 |
| SM05 | identity.recovery | created→delivery_pending→awaiting_proof→verified→reset_completed；manual_review/expired/revoked/failed | 凭证一次性、本人设密；无可信渠道门控 | 成功撤旧会话；未知送达不表示完成 | 18,62 |
| SM06 | identity.account_deletion | requested→verified→restricted→erasing→completed；canceled/blocked | 本人step-up、范围、留存法务规则 | 进度分域；交易待结算不伪造注销完成 | 51,56,62 |
| SM07 | profile.onboarding | not_started→in_progress→deferred/completed；deferred→in_progress | 草稿revision、主动确认 | readiness独立；重新打开不重发权益 | 15 |
| SM08 | profile.study_profile | draft→active→archived；显式切换 | 单当前档案、历史稳定引用 | 旧profile不被目录自动覆盖 | 15,20 |
| SM09 | catalog.release | draft→staged→validated→reviewed→published→superseded/withdrawn | 关键事实人工核验、源证据、base revision | 索引指针一致；回滚新版本 | 20–22 |
| SM10 | planning.task | draft→todo→in_progress↔paused→done；todo可done；活动态→canceled；done→todo重开 | 本人确认、revision、验收标准 | archive独立属性；逾期派生；原承诺不变 | 23 |
| SM11 | planning.recurring | draft→active→paused→archived | 稳定原实例键、版本与例外 | 仅未开始未来实例可批改；历史不重写 | 24 |
| SM12 | focus.session | ready→running↔paused→closing→closed；discarded | fence、规则快照、时间有效区间 | 结束幂等，不自动完成任务 | 26,27 |
| SM13 | focus.authority | leased/local_pending→lease_lost/released；接管新epoch | 在线租约单主；离线仅候选 | 旧fence禁止权威结算 | 26,27 |
| SM14 | focus.review | pending→accepted/conflict/rejected；accepted→voided或新修订 | 真实来源、区间去重和裁决 | 不伪造server_observed；投影重算 | 26,36 |
| SM15 | review.schedule | active↔paused→archived；重加入新版本 | 已确认策略；保留旧轮 | 暂停不吞轮次 | 31 |
| SM16 | review.occurrence | scheduled→due→settled；延期/跳过/取消按策略 | 正式结果唯一；自由练习独立 | 离线冲突候选不推下一轮 | 31 |
| SM17 | exam.attempt | draft→in_progress→submitted→grading_pending→finalized；abandoned/expired_pending/voided | 卷与评分版本、主写epoch、截止 | 到时封存可验证答案；待评非0；评分修订独立 | 33 |
| SM18 | attachment.object | requested→quarantined→ready/rejected→retired | 扫描、用途、引用、权限 | 失败无可下载公开对象 | 34 |
| SM19 | material.card | draft→active↔paused→archived | 多空及答案版本；正式轮归review | 卡编辑不覆写尝试 | 34 |
| SM20 | analytics.projection | building→validated→active→stale/superseded；failed | generation、水位、源revision | 原子切换；不拼接新旧 | 36 |
| SM21 | ai.run | created→authorized→reserved→queued→running→succeeded/failed/canceled/interrupted；interrupted→reconciling→终态 | 授权、预算、epoch、最终事件 | EOF非成功；结算独立 | 41 |
| SM22 | ai.attempt | prepared→dispatching→accepted/unknown→streaming→completed/failed/canceled/unknown | 持久intent、provider ID、能力预算 | unknown先核对；禁止盲重发 | 41 |
| SM23 | ai.proposal | draft→ready→confirmed→executing→applied/partial/conflict/failed；expired/rejected/canceled | hash绑定最终集合、权限、revision、expiry | 补偿事件独立；重放原回执 | 40 |
| SM24 | commerce.settlement | not_required/reserved→settlement_pending→settled/released；disputed独立争议 | 可验证交付、范围预算、唯一结算 | 不负余额；失败释放，已过期释放直接过期 | 48 |
| SM25 | social.friend_request | pending→accepted/rejected/canceled/expired | 双方授权、block重验 | 解除好友/拉黑独立；不恢复旧授权 | 43 |
| SM26 | social.room_membership | requested/invited→active→left/kicked/revoked | 准入、房间容量、角色权限 | 退出成员与退出位置不同 | 43 |
| SM27 | social.position | none→entered→exited/stale；切换新epoch | 当前单位置，连接/席位独立 | 不停止个人计时；隐私不显示真实位置 | 43 |
| SM28 | social.share_grant | active→revoked/expired | 对象、字段、历史范围、期限、viewer | 撤销立即阻断新读取，清投影 | 44 |
| SM29 | content.publication | draft→submitted→approved/rejected→published→withdrawn/removed | 审核、版权、版本与授权 | 新稿不覆盖旧批准版；撤回阻断读取 | 34,44 |
| SM30 | incentive.challenge | draft→scheduled→active→settling→completed/canceled | 锁规则、参与自愿、预算 | 退出/裁决独立；奖励唯一 | 45 |
| SM31 | incentive.redemption | quoted→reserved→fulfilled/released；disputed | 星光及库存原子预占 | 补偿不负余额；不换钱/Token | 45 |
| SM32 | habit.occurrence | planned→checked/skipped/on_leave；revision修订 | 实际/原定日独立、唯一实例 | 自报不生成正式时长 | 52 |
| SM33 | commerce.subscription | trialing/active→expired/refunded；续费意向独立 | 核验履约、服务月锚点、等级承诺 | 取消续费不取消已付期；不删历史数据 | 47 |
| SM34 | commerce.order | created→pending_payment→paid→fulfillment_pending→fulfilled；closed/failed；paid_after_close | 渠道核验、唯一交易、履约回执 | 真实到账即使迟到也核对；不重复发 | 49 |
| SM35 | commerce.payment_attempt | prepared→dispatched→pending/unknown→verified/failed | 验签/查单、金额商户及币种 | 客户端跳转非付款成功 | 49 |
| SM36 | commerce.refund | requested→reviewed→frozen→submitted→processing/unknown→succeeded/failed | 原订单试算、可退冻结、渠道核验 | 成功冲正、失败释放；未知不重发 | 49 |
| SM37 | commerce.campaign | draft→scheduled→active↔paused→ended→archived | 版本、资格、预算、已接受报价 | 耗尽需新报价；不补扣 | 50 |
| SM38 | operations.release | draft→validating→ready→approved→scheduled/publishing→published/superseded；failed | hash/基线/权限/依赖prepare、激活门 | 回滚新版本；已发生事实不回滚 | 55 |
| SM39 | operations.work_item | open→assigned→processing→awaiting_review/external→resolved/failed/canceled | 具体域回执，工单非业务权威 | 关闭工单不标订单已履约 | 54,56 |
| SM40 | operations.job | queued→running→retry_wait→running→succeeded/failed/dead_letter/unknown | epoch租约、幂等及上游核对 | 旧worker拒绝；unknown不盲重试 | 56 |
| SM41 | operations.data_request | requested→verified→processing→completed/partial/blocked | 本人范围、当前授权及各域回执 | 导出/删除/恢复分别编排；不复活墓碑 | 51,56 |
| SM42 | notification.delivery | queued→dispatching→sent/failed/unknown；retry_wait | 渠道许可、去重、真实回执 | sent不等于阅读；邮件失败不回滚业务 | 44,51 |
## 统一执行语义
状态未列出的转换默认拒绝，不能任意PATCH status。状态变化由权威命令完成，事件是过去发生的事实；archived/visibility/deletion/auth/billing等不同维度独立。对并发以预期revision、业务锁及唯一约束判定唯一成功；重试先在当前权限允许的范围查已有回执，若同键不同hash则冲突。过期/失权不能因恢复旧状态被绕过。终态修订走新版本或补偿事件，不能把已生效事实改成从未发生。
## 四类关键竞态
双设备同时结束focus：先合法fence及revision成功；相同operation重放回执，旧fence仅离线候选。考试与计时：考试截止由exam权威，focus结束/暂停不自动交卷也不延长严格考试；到时封存服务器已验证的作答版本，离线未知进入expired_pending，合法候选裁决前不造分。AI取消与完成：run结果与账本结算独立；取消先阻断新tool/attempt，已经交付部分按可验证规则结算，未知进入reconcile。支付关闭后到账：不因订单关闭丢弃真实付款，按49核对后履约或原路退款；不能自动重开重复发额。
## 非穷尽声明
42组覆盖主要聚合，不证明所有子状态已枚举。F2需补充每个转移前/后状态、数据约束及权限，F3定义operation_id、错误码、并发和事件合同。