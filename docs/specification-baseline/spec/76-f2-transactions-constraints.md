# F2 事务边界、数据约束及索引策略
状态Proposed；ENG-D01–06方向Approved。候选PostgreSQL事务方案为READ COMMITTED+显式行锁/CAS/唯一约束，对跨行谓词用锁定守卫行或SERIALIZABLE并重试；具体隔离、死锁重试次数及SQL实现待验证。无数据库脚本。
## 关键条件唯一与跨行不变量
普通UNIQUE/FK/CHECK只覆盖单表/可声明约束；不能用CHECK引用其他行或假装应用检查天然无竞态。以下是必须实现的约束及拟议手段。
| ID | 实体/约束 | 候选落地 |
|---|---|---|
| DB-C01 | principal.kind与accounts/owner_accounts互斥 | 分类型唯一映射+事务校验；session audience、device/credential主体一致 |
| DB-C02 | auth身份全局唯一，保留最后有效登录方式 | 锁principal及有效凭据集合；并发解绑串行；唯一标识抢占；历史释放单独审核 |
| DB-C03 | 单当前档案、有效主目标、活跃复习周期 | 条件唯一；切换同事务；空值不参与错误合并 |
| DB-C04 | 同账号所有私有引用 | 复合FK(scope,id)；跨scope仅专门授权桥；RLS候选防御层非唯一授权 |
| DB-C05 | 任务/目录/文件夹树无环及同版本 | 锁祖先或递归验证及并发保护；父容器不重复计分 |
| DB-C06 | 计划原承诺不可被重排/拆分静默抹除 | plan_baselines/obligations追加；拆分关联及唯一义务；AS OF历史独立 |
| DB-C07 | 单主计时及epoch单调 | 持久focus_epochs锁；未释放租约部分唯一；旧epoch拒绝；TTL参数待核 |
| DB-C08 | 当前accepted有效区间不重叠 | account锁+半开区间重叠检验；可评估btree_gist排斥约束（扩展批准待定）；历史版本不参与；跨日切片秒守恒 |
| DB-C09 | 一轮正式复习唯一接受结算 | review_settlements.occurrence_id唯一；锁周期/轮次；下轮ordinal唯一；自由练习不推进 |
| DB-C10 | 严格考试单主、固定deadline/提交 | 锁attempt；校验epoch/题版本/deadline；submission唯一；封存答案引用，评分修订单独 |
| DB-C11 | 同一AI分支活跃run唯一 | 活动态条件唯一或分支守卫锁；seq唯一；终态事件与run更新同事务 |
| DB-C12 | 草稿确认最终集合唯一 | version/hash/actor/expiry/permission epoch；新草稿失效旧确认；每组回执幂等 |
| DB-C13 | 额度范围兼容与守恒 | wallet行锁+bucket/用途分配；每桶余额非负，GRANT及各状态净变动守恒，归一计量唯一；不以balance手工改写 |
| DB-C14 | 同run一次终结、活动预算不超 | reservation及settlement.run_id唯一；预算行锁、固定锁顺序；Owner无用户钱包行；未知保留并核对 |
| DB-C15 | 真实付款与唯一履约 | 验签/查单证据；channel+provider_txn_id唯一；锁order；履约唯一键含benefit/cycle；重复付款单独退款 |
| DB-C16 | 月发额稳定资格 | subscription+cycle_start+grant_slot_key唯一；slot跨版本不变，追加grant独立；已付期不重叠 |
| DB-C17 | 退款不超过已付且不挪用他桶 | 锁订单/原付款及指定购买桶；成功累计+未决预约不超实付；冻结→成功冲正/失败释放；未知不重发 |
| DB-C18 | 房间名额、位置及成员分离 | 锁账号位置epoch、按稳定ID锁room；成员/席位独立条件唯一；容量变化需显式过渡 |
| DB-C19 | 好友/拉黑及授权撤销 | 双主体按稳定ID锁；授权epoch；当前读/WS/AI/download重验；不全量广播后客户端隐藏 |
| DB-C20 | 星光资格唯一及余额非负 | 锁star_account、资格唯一、库存/预算；不足冲正进待处理，政策未批准不自动扣 |
| DB-C21 | 配置发布不激活半套 | release锁基线/manifest hash/准备回执；active pointer CAS；已售承诺不回滚；跨服务门控 |
| DB-C22 | 通用命令、Outbox/Inbox | actor/command/key唯一+hash；业务写与receipt/outbox同事务；消费者效果与inbox同事务 |
| DB-C23 | 同步游标不漏提交 | 候选同account+stream守卫行锁，在业务提交内分配cursor；未提交不推进可见水位；不以sequence预分配直接作游标 |
| DB-C24 | 删除与恢复 | 撤权优先、逐域墓碑及当前授权；旧备份恢复前重放；附件只有无合法引用才回收 |
## 余额恒等式及示例
每额度桶候选恒等式 granted = available + reserved + refund_frozen + consumed + expired + refunded，各项≥0；补偿优先独立反向事件/追加合法grant，若恢复已消费额度要相应减少consumed或新建补偿桶，不重复供给。账本每事件 delta_granted = sum(其余六项delta)。所有投影量由账本重建对账。预约行 reserved_tokens = consumed_tokens + released_tokens + expired_tokens + outstanding，outstanding≥0，终态outstanding=0。每个bucket.reserved等于活跃分配outstanding总和（不含退款冻结）；用事务检查及对账验证跨行等式。
例本地桶100、通用100、本地预算100/外部100：两桶分别reserved100，外部只可用通用；实际本地70/外部60→消费130、释放70，已到期月桶剩余不复活。按67全局可行分配，不给定具体最小费用流实现；排序/舍入/实际价格待核。
星光账本与Token完全独立；不把pending_reversal当现金债务；未批准抵扣算法不启用。
## 原子事务与锁顺序（逻辑）
锁顺序是候选统一合同，所有多对象按稳定ID排序；禁止先锁子行再反向锁父行。每个命令只取必要集合。外部调用不在DB事务中；不假装HTTP支付/模型参与数据库原子提交。
| TX | 操作 | 锁及原子写 | 失败/外部边界 |
|---|---|---|---|
| TX01 | 注册确认 | challenge→标识守卫→principal/account→同意→准入核销→receipt/outbox | 外部发送/核验先完成；礼包由幂等消费者 |
| TX02 | 绑定换绑/恢复 | principal→身份/凭据→会话→权限epoch→回执 | 两渠道证明先备齐，独审未就绪拒绝 |
| TX03 | 计划/重排 | profile→plan/baseline→按ID任务→事件→回执 | 草稿过期/版本冲突无静默覆盖 |
| TX04 | 专注接管/结束 | account focus_epoch→lease→session/fact→当前区间→事件 | 旧fence仅离线候选；统计异步重建 |
| TX05 | 正式复习 | target→cycle→occurrence→attempt/settlement→下轮→outbox | 失败不推进；自由练习独立 |
| TX06 | 考试保存/交卷 | attempt→答卷→submission manifest→评分状态→outbox | 到时与手交竞争唯一；离线未知不造分 |
| TX07 | AI报价接受 | principal授权→活跃分支守卫→campaign预算(按ID)→wallet→bucket(按ID)→run/reservation/allocations/outbox | 事务提交后才dispatch；范围不可行无请求 |
| TX08 | AI追加/结算 | campaign预算→wallet→bucket→run/reservation→meter/settlement/ledger→receipt | 同一方向锁定；未知不盲重发；原预约受保护 |
| TX09 | AI草稿确认/执行 | proposal/version→确认记录；执行阶段按目标域锁及组回执 | 确认非业务成功；执行前再次鉴权；跨域补偿显式 |
| TX10 | 付款核验 | inbox→order→transaction→履约任务outbox | 验签/查单在外部；浏览器跳转不标paid |
| TX11 | 履约/月发额 | order（如有）→subscription→term→cycle/entitlement→wallet→bucket/ledger→fulfillment | 与退款/AI按锁序；缺源事实拒绝 |
| TX12 | 退款 | order→payment→refund意图→wallet→指定bucket/freeze→outbox | 外部退款后另事务核验冲正；未知冻结待核 |
| TX13 | 房间/好友 | 主体/position守卫按ID→room按ID→成员/席位/授权epoch→outbox | 退出房间不结束计时；权限即时失效 |
| TX14 | 星光/兑换 | 资格/挑战预算→star_account→reward库存→ledger/redemption | 虚拟履约失败释放；不碰Token |
| TX15 | 发布 | scope发布守卫→base/current pointer→release/依赖回执→pointer+audit/outbox | 未就绪不激活；回滚新版本 |
| TX16 | 删除/备份导入 | 权限主体epoch→request/墓碑→各域独立事务及回执 | 先拒新访问，再清理；不恢复旧授权、余额 |
| TX17 | 事件消费/同步 | 业务域锁→consumer inbox/receipt→效果与新outbox→sync stream head最后 | 不在持stream锁时再取得业务锁；跨流按ID排序；外部副作用先intent |
具体锁图必须在F3/实现评审验证无环。TX07/08/11/12共享wallet顺序；不得在锁wallet后获取order/预算/分支守卫；run状态单独命令若需wallet则从共同入口按序重新获取。事务失败回滚写入；唯一冲突返回已有回执或领域冲突，绝不吞掉。读回执仍做当前授权。 
## 索引、查询及容量
- 所有FK索引候选（避免删除/联接扫描）；查询以account/principal开头的私有复合索引、状态+时间+id稳定分页；按room_id+状态、run_id+seq、order_id+状态、bucket钱包+到期、job状态+执行时点。低基数状态列不单独堆索引，实际EXPLAIN与写放大评估后保留。
- 部分索引适用于active/未撤销/待处理；谓词不能依赖不断变化的now作为静态索引判断。有效期限在事务检查；NULL唯一语义显式处理，不能靠NULL阻止重复。全文搜索/GIN仅对授权索引，隐私撤权立即门控，索引清理异步。
- 大表候选：run_events、ledger、outbox、audit、sync_changes、focus intervals；初期不预设按月分区。若分区必须证明全局唯一、FK、查询裁剪、保留和跨分区事务；不将未批准分区周期写死。冷热归档和备份保留待核。
- 数据库角色按读写职责、应用层逐对象授权、RLS可做纵深防御但连接池主体上下文必须隔离；不得声称单个应用DB账号天然提供域隔离。日志/错误回执不得包含验证码/支付秘密/私聊原文。

## 二次语义复核
DB-C02/TX01：预注册intent自身具有确认键/hash与受控回执引用；未创建账号之前不假造actor。已核验challenge唯一intent，确认锁证明与身份，建号后回执归真实主体；不存或重放刷新令牌。
DB-C10：单一exam试卷权威支持私人或已审核公共固定版本，content拥有公开使用授权；公开撤回不抹掉本人历史成绩，却阻断后续未授权题面/参考答案及外发。提交答案/评分item必须属于attempt固定卷。
DB-C04：公开引用非同owner私人FK；69白名单明确权限桥，禁止跨账号私有引用；用户与Owner混合的p作用域AI、设备、回执必须通过accounts.principal_id明确桥接。
DB-C15/17：正价履约指向真实付款交易，退款绑定原交易，累计限该笔核验金额。零价营销不得伪造PaymentVerified，独立验收前关闭。
DB-C06：逐日目标版本归profile，不由analytics写权威；分析投影只读来源。事件同revision内可有多个稳定ordinal，不能将一次命令多个事件误当重复。
事务全局锁图仍待验证，TX01–17为逻辑顺序，尤其授权撤销和跨域操作之间应通过共同权限守卫/epoch及明确提交线性化点；不能宣称仅凭读取epoch消除TOCTOU。
