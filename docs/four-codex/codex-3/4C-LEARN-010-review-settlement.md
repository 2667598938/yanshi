# 4C-LEARN-010 到期复习跨设备结算核对

代码和规范基线均为 `de0c6356001e497bbaf2aa35c040dfb604026082`。实施者 Codex 3，审查者 Codex 1。[派工记录](https://github.com/2667598938/yanshi/pull/55#issuecomment-7458129443)

## 结论

现有错题复习按客户端时钟计算阶段和历史，在同一 IndexedDB 事务中保存错题与待发记录。旧服务器同步只对整条错题记录做版本比较和更新。同版本的两次写入会产生通用记录冲突，但「保留本机」会把整条暂挂记录改用服务器当前版本重发。较晚的离线复习因此可能替换服务器已经保存的阶段和历史。既有通用冲突还原不能作为正式复习裁决。截至基线，服务端实现与迁移目录未找到独立的复习轮次、尝试及结算写入入口。

最小实现建议是为**已存在的单个错题到期轮次**提供服务端正式确认和只读回执，先用两个同账号设备会话验收唯一结算、历史保留与重复提交。正式接口、数据根、身份前置及旧通道的隔离须由总控固定后再实施。客户端离线候选保留和显式裁决随后另派。

## 批准要求与合同状态

| 依据 | 本切片需满足的条款 | 当前状态 |
| --- | --- | --- |
| [REV-D05、REV-D06](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/docs/specification-baseline/spec/16-decision-log.md#L65-L66) | 正式到期确认、自由练习和二刷三刷分别记账。一个到期轮次只有一个接受结果，竞争的离线候选须显式处理，历史不静默覆盖。 | 已批准产品原则 |
| [09 API 同步](../../specification-baseline/spec/09-api-sync.md#L75)、[INV08](../../specification-baseline/spec/67-f1-invariants-protocols.md#L12)、[DB-C09、TX05](../../specification-baseline/spec/76-f2-transactions-constraints.md)、[F5 工程不变量](../../specification-baseline/spec/188-f5-engineering-invariant-specs.md#L15) | 通用同步不得覆写权威复习历史。并发提交同一 occurrence，最多一条结算和一条下一轮。唯一性约束和事务回滚需实际验证。 | 规范验收条件，基线未给出已通过的业务验收 |
| [31 复习调度](../../specification-baseline/spec/31-r0-07-review-scheduling.md#3-正式事件与并发)、[REV14-04/05](../../specification-baseline/spec/157-f3-review-slice.md#L8)、[OpenAPI](../../specification-baseline/contracts/openapi-learning.json) | 以稳定的 occurrence 及版本确认正式结果；结算、下一轮与事件同事务。自由练习及离线候选分开。 | Proposed/候选。31 节的 `/submit` 与 F3 登记及 OpenAPI 的 `/settle` 并存，打包/重放信封、证据和响应仍需冻结。 |
| [85 离线同步](../../specification-baseline/spec/85-f3-offline-sync.md)、[REV-T22–25、T43、T50](../../specification-baseline/spec/32-r0-07-review-ux-governance.md#5-验收矩阵全量-not_run)、[F3-T34](../../specification-baseline/spec/88-f3-f2-traceability-gates.md#L336) | 正式复习的离线记录以候选处理，遇版本、时间或权限变化须保留正确状态。白名单、DAG、权限和一致快照验完再准入。 | `sync.push` 尚未准入，适用验收仍标 `not_run`。 |

## 固定代码路径

| 环节 | 基线入口 | 现行行为与合同缺口 |
| --- | --- | --- |
| 页面与本地事务 | [MistakesView.vue](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/views/MistakesView.vue#L94)、[mistakes.js](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/stores/mistakes.js#L120) | `remember/forget` 调 `review`。本机检查到期和同一错题阶段，写 `stage/nextReviewAt/mastered/history` 与 outbox。复习命令及同轮唯一键未出现在这条路径。 |
| 待发与确认 | [engine.js](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/sync/engine.js#L52)、[旧 syncApi](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/api/index.js#L43) | 同一记录的改动合并成整条 JSON；待发批次保存 `operationId`、`expectedRevision` 和记录快照，再提交旧 `/api/v1/sync/commands`。确认时只清掉与发出版本对应的队列项；请求中的新版本保留并更新基准。该幂等键标识传输批次。 |
| 服务端接收与 CAS | [路由](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/server/app/routers/sync.py#L27)、[同步服务](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/server/app/services/sync.py#L234)、[学习数据模型](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/server/app/models/learning.py#L16) | 按登录用户接受批次，事务内按记录版本比较。相同操作 ID/签名重放返回已提交结果，异签名返回 40903，旧版本返回 40902 和服务器记录。错题走通用类型校验及整条 JSON 持久化，未验证正式轮、到期、策略版本、尝试种类及因果。记录 revision 和传输幂等都无法替代 `occurrence_id` 的唯一结算。 |
| 失败回执与冲突界面 | [holdConflict/resolveConflict](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/sync/engine.js#L153)、[ConflictDialog.vue](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/components/ConflictDialog.vue#L3) | 40902 将本地及服务端记录保存在 `syncMeta`，暂挂期间 pull 跳过该项。「采用云端」应用服务端整条记录并清理本地待发，「保留本机」把本地整条记录改用新版本重排。这两个选择都没有正式结果和离线尝试的领域身份。 |
| 冷启动与账号边界 | [activateAccount/localAccountScope](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/db/index.js#L99)、[initSyncForUser](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/web/src/sync/engine.js#L487) | 本地库按账号隔离，已挂起冲突可以重载。正式设备身份、提交时效与待裁决历史仍需单独合同和实测。 |

## 最小候选实施卡：一个到期轮次只结算一次

**范围。** 仅接受一个已建立、已到期、活动中的错题轮次。服务端校验同一合成账号的两次设备会话、目标归属、固定题目/策略版本、预期轮次版本、当前时点和活动状态；按 DB-C09/TX05 收口，在一次事务中写入正式尝试、唯一结算、至多一个下一轮和可重放回执。不通过唯一门的请求只返回冻结后的正式结果/冲突信息，权威历史保持不变。败方离线内容须留在候选一侧，客户端采纳、保存自由练习及 UI 裁决另派。旧错题通道不得写入新的正式结算事实。

**前置和解除条件。**

- 总控固定有效的接口路径、命令信封、接受的证据和回执字段，区分相同操作重放、竞争回执、旧版本、未知结果及用户可执行的下一步。需要确认在同轮的两个有效输入竞争时，是否采用先完成合法事务的结果；败方候选何时可转自由练习、保留多久、如何提示与恢复。回退/重学规则和自评证据标签须采用已批准版本。
- 总控确认正式主体与设备会话的已验身份接入、目标/周期/轮次稳定键及实际数据库迁移基线。已有旧错题记录和旧 outbox 的迁移/兼容规则需决定；不得从 `stage/history` 直接认定已存在正式结算。正式轮重建若消费档案和目标，须核对 R-02/HIST 等前置；可使用合成种子验证隔离域事务，不能借此释放正式页面接入。
- 候选涉及共享路由注册、模型和迁移。待派路径建议为独立 `server/app/services/review_settlement.py`、`server/app/tests/test_review_settlement.py`，并由总控明确分配设计获准的模型、迁移、schema、路由和注册入口。该卡只设计建议路径，不授权写入。另行分配的客户端承接路径为 `web/src/stores/mistakes.js`、`web/src/sync/engine.js`、`web/src/components/ConflictDialog.vue` 和双设备回归文件。新通用 `sync.push` 所有者另行指定，维持关闭直至对应闸门通过。

**双设备验收。** 使用专用合成账号 U、无关账号 V、独立设备会话 A/B、两个独立浏览器上下文及同一固定学习日。先在隔离 PostgreSQL 用合成夹具建立一个活动周期、一个已到期轮次和一条更早的历史，记录基准行数和版本。候选路由、夹具及启动命令由正式实施卡随冻结合同提交，测试目标建议在 `server/` 执行 `python -m pytest -q app/tests/test_review_settlement.py`，前提是运行器提供专用 PostgreSQL，测试启动时须确认数据库方言及两个独立数据库连接。

1. 同轮两份独立请求从相同基线竞争。可分别复验 A/B 交替获胜和屏障并发。在每次实验中，恰好一条正式结算、一次正式尝试和一次下一轮，其他请求得到明示冲突或已有正式结果。重放首个已接受的同键同载荷得到相同回执，异载荷拒绝。失利设备候选不得以重新对齐 revision 的方式覆写历史。核对 `REV-T23/T24`、`F3-T34`、DB-C09、TX05。
2. 在首次提交即将提交时注入一次可复现的事务失败；核对结算、下一轮、回执和事件均未写入，再按同一标识重试。对未到期、已暂停、错误版本和独立账号 V 分别核对零副作用。服务器判定时点优先；客户端倒拨时间的输入按冻结规则拒绝或待核验。对应 `REV-T22/T25/T43/T50`。
3. 客户端承接卡启用后，在 A/B 离线各记录一次，再依次重连并重载。两端显示同一正式历史、下一轮和已保存的败方候选。显式处理败方时只能按批准规则保留/转为自由练习，不能再次结算。不得由通用「保留本机」覆盖权威历史。保存真实的两设备请求顺序、回执脱敏输出、数据库行数/唯一约束结果和 SHA，才可关闭双端场景。

## 本轮验证证据

Cloud Linux，Node v24.22.3、npm 11.19.1。在 `web/` 运行 `npm test -- tests/mistakes.test.js tests/sync-boundaries.test.js tests/sync.test.js tests/mistake-review-due-transition.test.js`，退出 0，4 文件、25 项通过。日志 SHA-256 `7f08dc2de0b3207480ce54864bd0503c5acb8370cfc8fa1114f0e1a633c95e4f`。覆盖单库到期及重复确认、现有 outbox 重放及冲突挂起等；HTTP 边界为模拟。

后端仅静态核对 [test_sync_conflict.py](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/server/app/tests/test_sync_conflict.py#L60) 的同账号两会话记录冲突和 [test_sync.py](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/server/app/tests/test_sync.py#L199) 的同键重放；既有用例使用通用记录与临时 SQLite。[测试夹具](https://github.com/2667598938/yanshi/blob/de0c6356001e497bbaf2aa35c040dfb604026082/server/app/tests/conftest.py#L14)。本轮未执行后端测试、双浏览器、PostgreSQL 并发和应用构建。请 Codex 1 复核合同状态、旧通道边界及拟派路径，再决定是否发实现卡。
