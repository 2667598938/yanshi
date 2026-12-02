# 事务锁序及跨域边界候选

依据远程76 TX01–TX17与110。锁类DAG只是设计检查，不是PostgreSQL死锁证明；锁的实际物理实现、隔离级别、索引和重试尚待实测。

| ID | 操作 | 来源 | 候选顺序 | 事务边界 |
|---|---|---|---|---|
| L01 | 拆分应用 | TX03 | principal_permission → profile → plan_baseline → task_sorted → obligation_sorted → leaf_sorted → draft → receipt_outbox → stream_head | 草稿先无锁读取定位；最后锁草稿重验hash；失败全回滚 |
| L02 | 重复实例物化 | TX03/TX17 | principal_permission → profile → series → occurrence_key → task_sorted → receipt_outbox → stream_head | 同稳定键重放；有界批次，不在stream锁后回读业务锁 |
| L03 | 专注候选裁决 | TX04 | principal_permission → focus_epoch → focus_lease → focus_session → focus_fact → focus_intervals → focus_candidate → receipt_outbox → stream_head | 旧有效事实保留至新事实原子激活；不在本事务更新星光账本 |
| L04 | 模考候选与截止 | TX06 | principal_permission → exam_attempt → exam_answer → exam_candidate → exam_submission → exam_score → receipt_outbox → stream_head | 候选命令不写正式answer/submission/score；截止与交卷同attempt锁 |
| L05 | AI授权及报价 | TX07 | principal_permission → ai_branch → campaign_sorted → wallet → bucket_sorted → ai_run → reservation → receipt_outbox → stream_head | 同意/授权同步检查；Owner跳过用户钱包；外部调用事务外 |
| L06 | AI结算 | TX08 | principal_permission → campaign_sorted → wallet → bucket_sorted → ai_run → reservation → receipt_outbox → stream_head | 不反向获取branch；真实使用证据；拒绝双结算 |
| L07 | 草稿确认 | TX09 | principal_permission → ai_proposal → receipt_outbox → stream_head | 确认与应用两个事务，执行重新鉴权和目标锁；不持proposal跨域执行 |
| L08 | 付款核验 | TX10 | payment_inbox → order → payment_transaction → receipt_outbox → stream_head | 验签/查单事务外，payment_inbox是渠道证据并非consumer_inbox |
| L09 | 订单履约 | TX11 | principal_permission → order → subscription → term → cycle_entitlement → wallet → bucket_sorted → receipt_outbox → stream_head | 已存在订单先锁；真实到账冲突进入核对，不吞款 |
| L10 | 退款冻结 | TX12 | principal_permission → order → payment_transaction → refund_intent → wallet → bucket_sorted → receipt_outbox → stream_head | 外部调用后另事务核对；不锁订阅后反向获取order |
| L11 | 续费报价 | TX11 | principal_permission → subscription → term → quote → receipt_outbox → stream_head | 只读原合同，报价阶段不锁已存在order；订单接受/履约不得subscription→order |
| L12 | 关系撤销 | TX13 | principal_permission → subject_position_sorted → room_sorted → membership_sorted → share_grant_sorted → receipt_outbox → stream_head | 先定位涉及主体排序；房间终态先拒访问；批次清理不锁个人计时 |
| L13 | 同步快照 | TX16/17 | principal_permission → snapshot_request → receipt_outbox → stream_head | 一致性读取不在stream锁后获取业务行锁；成品异步证明另门 |
| L14 | 配置发布 | TX15 | release_scope → active_pointer → release_bundle → release_readiness → receipt_outbox → stream_head | 不持发布锁跨网络或获取任意业务写锁；不可变依赖重验及CAS，竞态证明待核 |
| L15 | 偏好重置 | TX17 | principal_permission → preference_key_sorted → receipt_outbox → stream_head | 不存在行用逻辑稳定键守卫+唯一性；逐目标冲突整体回滚 |
| L16 | 删除请求 | TX16 | principal_permission → data_request_tombstone → receipt_outbox → stream_head | 先权威撤权；各域清理另事务；不持请求锁遍历所有域 |
| L17 | 复习计划采用（新增缺口） | TX03/TX05 | principal_permission → profile → review_target_sorted → review_cycle_sorted → review_occurrence_sorted → task_sorted → draft → receipt_outbox → stream_head | 建议专门adopt命令只生成计划关联，不推进复习轮次；需和计划域共同复核 |

实际拓扑检查：51锁类、69边，候选图无环。

## 特别纠偏
1. TX10 payment_inbox 与TX17 consumer_inbox不是同一锁；不得借统一名称形成反向锁序。
2. 续费报价只锁订阅/term，不在持订阅锁时获取已有订单；实际履约遵循order→subscription。新建订单的并发预约键需再设计。
3. AI报价与结算均按campaign→wallet→bucket→run；不得结算中反向取得branch。
4. 跨域草稿确认不持proposal锁执行其他领域；不同事务用持久确认版本及唯一执行组回执。
5. 发布锁不得跨网络；删除先撤权再逐域独立执行。
6. 本图未包含所有历史TX和具体索引隐式锁，故不得宣称全系统死锁自由。

