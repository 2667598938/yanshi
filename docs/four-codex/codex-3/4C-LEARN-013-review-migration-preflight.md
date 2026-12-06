# 4C-LEARN-013 错题历史迁移与旧客户端兼容预检

准备和自测由 Codex 3 完成，独立审查交 Codex 1。代码和规范基线固定为 [`b2959abf7d47d07dc93c8bf9f2879da830404f5b`](https://github.com/2667598938/yanshi/tree/b2959abf7d47d07dc93c8bf9f2879da830404f5b)。本卡交付候选迁移与兼容方案，供总控确认后分派。来源包括 [派工](https://github.com/2667598938/yanshi/pull/60#issuecomment-7458497363)、[旧链路审计 #56](https://github.com/2667598938/yanshi/pull/56) 和 [结算合同 #59](https://github.com/2667598938/yanshi/pull/59)。

## 现行读写与可保留证据

| 固定入口 | 基线事实 | 迁移含义 |
| --- | --- | --- |
| [Alembic 501872be5499](../../../server/alembic/versions/501872be5499_learning_sync_records_and_operations.py#L20)、[e2a4c6d8f0b1](../../../server/alembic/versions/e2a4c6d8f0b1_learning_change_cursor.py#L11)、[c2e4f6a8b0d2](../../../server/alembic/versions/c2e4f6a8b0d2_group_change_types.py#L11)、[模型](../../../server/app/models/learning.py#L16) | 学习记录以 `(user_id, id)` 存当前 JSON、revision 和软删标记。操作表存旧命令回执，变更表提供 ID、revision 和可选类型索引。类型迁移使用当前记录辅助填充。 | 当前记录和墓碑可当来源账。以当前值回填的类型、变更索引及通用操作回执无法证明每个历史复习事件完整，也无法证明正式结算。 |
| [旧 HTTP 入口](../../../server/app/routers/sync.py#L15)、[pull](../../../server/app/services/sync.py#L89)、[CAS 与整条覆盖](../../../server/app/services/sync.py#L276) | `GET /api/v1/sync/records` 无游标或游标超前时返回全量；增量按变更索引取当前记录。旧 `POST /api/v1/sync/commands` 按账号和 revision 处理整条错题 JSON；删除写入 `record=null`，服务端正文替换为 `"null"`。 | 保持现有信封、回执及全量/增量兼容。已有墓碑单独保留，不能从墓碑推断已删正文。回滚若只依靠游标超前回退，覆盖不了数值仍有效但数据代际已变的客户端。 |
| [浏览器库](../../../web/src/db/index.js#L32)、[错题载入](../../../web/src/stores/mistakes.js#L16)、[复习写入](../../../web/src/stores/mistakes.js#L120) | 旧日期字符串在载入时会按本机日期规则转毫秒，无法解析时可能用 `Date.now()`。历史项由客户端写入自评、客户端时间及阶段。日期转换和复习都能生成旧待发整条记录。 | 保存能取得的原始表示、来源和转换状态。旧时间、自评、当前阶段和 `mastered` 只作旧历史。无法从它们推断受权设备、可信到期、策略版本、证据、胜方或正式完成。 |
| [编辑表单](../../../web/src/views/MistakeEditView.vue#L131)、[outbox 合并](../../../web/src/sync/engine.js#L66)、[批次持久化](../../../web/src/sync/engine.js#L232)、[冲突裁决](../../../web/src/sync/engine.js#L177) | 编辑先写本地资料，再入队整条记录。outbox 按记录合并；已持久化的 `pendingLearningCommand` 带独立批次及操作 ID。冲突暂存在 `syncMeta`，「保留本机」可按新 revision 重发整条。图片未补齐时队列可能继续滞留。 | 普通编辑、旧复习、删除、日期转换、补传和冲突重发可能使用同一通道。仅按时间、字段是否出现或入队顺序无法证明用户意图。重试必须保留原操作 ID 和载荷，待确认队列需要持续可追踪。 |

原迁移链静态读取了 31 个版本，单一仓库 head 为 [`68fa3d9f4664`](../../../server/alembic/versions/68fa3d9f4664_v3_backend_basics.py#L5)。这是固定仓库提交的迁移头，正式库实际 revision 及历史数据分布尚待授权环境核对。

## 最小迁移和兼容候选卡

**依据。** REV-D04–06 已批准版本化策略、正式复习与自由练习分离及历史不静默覆盖。INV08、DB-C09、TX05 约束正式轮结算，DB-C22/TX17 约束回执、事件和同步顺序。#59 审批允许沿用 F3 的 `/settle` 注册名与同事务回执设计。下述资料白名单、旧端提示及迁移顺序属于待审候选。[产品决定](../../specification-baseline/spec/16-decision-log.md#L64) · [INV08](../../specification-baseline/spec/67-f1-invariants-protocols.md#L12) · [事务约束](../../specification-baseline/spec/76-f2-transactions-constraints.md) · [#59 独立审查](https://github.com/2667598938/yanshi/pull/59#issuecomment-7458351138)

**历史导入和对账。** 首段在隔离 PostgreSQL 对合成错题执行可重复的只读源提取，保存原账号映射、记录 ID、源 revision、墓碑、水位、来源哈希和映射版本。每份来源按来源系统、账号、记录及固定子键做稳定映射，版本升级沿用已建目标 ID。保留可核对的旧历史及附件引用，给缺时区、乱序、损坏 JSON、未识别结构和权限缺失记录异常。缺正文的墓碑维持删除状态；已撤回或无权访问的内容遵循数据权利规则。按 owner 和记录类型对账有效记录、墓碑、历史条目、映射异常、跨 owner 引用和附件引用。影子迁移应产出零条正式 attempt、settlement 或下一轮。旧本地未确认内容走本人导入预览或保留原账号待决，操作回执与旧游标不进入正式域。[F2 迁移 M0–M7](../../specification-baseline/spec/77-f2-migration-design.md#L28) · [F5 两次隔离演练](../../specification-baseline/spec/190-f5-implementation-and-migration-plan.md#L16)

| 阶段 | 用户可见行为及写入边界 |
| --- | --- |
| 灰度关闭，尚无正式写入 | 旧客户端继续读取和编辑旧错题，保留本地排期及原通用同步。影子历史只用于校验。正式按钮和命令由服务端门控，影子数据与正式统计不混用。 |
| 对合成目标开启灰度 | 旧端继续走原读写路由。已迁移目标的 GET 与成功/冲突回执使用同一份旧形状资料投影。允许更新的内容从固定白名单提取，候选为 `subjectId`、`chapter`、`reason`、`tags`、`content`、`idea`、`analysis`、`images`、`answerImages`、`sourceDate`。必须通过原账号、附件权限及资料 revision 校验。服务端只合并允许字段。旧排期字段保持兼容读取语义；旧请求不能取代正式阶段、添加正式历史或变更归属。 |
| 旧端带积压任务重连 | 覆盖旧普通编辑、混合编辑与复习、纯复习、删除、图片待传、响应丢失及「保留本机」改 revision 重发。已确认的旧命令用原键查原回执，避免把历史命令重新解释成正式结算。能够安全提取且确有变更的资料可按冻结规则提交；未获批准的调度或删除意图保留可定位的待决状态。旧端若无法表明拒绝或部分接受，保持该客户端/目标在旧流程，直至升级或具备经批准的兼容方案。 |
| 有正式写入后关闭灰度 | 关闭新正式提交，保留已提交结算、历史、墓碑、回执及待投递事件，供当前仍获授权的客户端核对。已迁移目标继续执行旧写隔离。旧端还能编辑批准的资料字段。切回旧写路径前需证明不会双写、复活已删除记录或让正式历史消失。先停写、保存水位和已提交事实，合并对账后再由 Owner 决定路由。 |

灰度隔离的关键是**由服务端在旧通道入口执行**；客户端隐藏按钮只能改善体验。同一目标的资料写入和正式结算使用各自的事实所有权。旧通道可见的资料 revision、`LearningOperation` 和 `LearningChange` 沿用旧语义。正式结算、领域 outbox 和回执用独立命令身份和水位，不接受旧 `operationId` 或 `pullCursor` 作为正式命令证据。正式投影以授权读接口恢复一致快照，再处理仍属于原账号的本机候选。关闭灰度时若新旧客户端都无法给出一致读视图，保持正式写关闭并保留前一份可读状态。[旧通道禁止覆盖正式历史](../../specification-baseline/spec/09-api-sync.md#L75) · [F3 队列、epoch 与快照](../../specification-baseline/spec/85-f3-offline-sync.md#L2)

### 需要 Owner 决定的行为

1. 老用户看到旧排期和 `mastered` 时，使用何种历史标签，是否继续允许旧流程复习，以及何时要求升级。旧端成功回执不能暗示已正式推进。若旧客户端无法表达部分成功或拒绝，需确认按版本排除灰度、要求升级或提供经审查的过渡提示。
2. 重连遇旧端复习和资料混合，是否允许先确认资料并保留旧复习意图。纯复习及败方候选的保留期限、显示位置、是否可显式转自由练习和采用哪类证据，由 Owner 与 #59 的首期范围一并冻结。
3. 已迁移错题收到旧删除，用户期待隐藏、停排还是进入正式删除/撤回流程。冻结取消删除、历史可见性及授权撤销处理，补验 REV-T43。格式或附件异常是否允许人工修复，保留周期和支持入口也需决定。

### 分派依赖与拟写路径

- **可独立分派的第一段**为合成迁移与对账演练。Codex 1 需固定实际 Alembic 父版本、稳定键和合成账号映射，明确分配诸如 `server/app/services/review_legacy_migration.py`、`server/app/tests/test_review_legacy_migration.py` 及单个新迁移版本路径。若先用合成影子表，优先分配测试和夹具，正式迁移另卡。
- **旧端兼容段**依赖上面的 Owner 行为及资料白名单冻结。Codex 1 单独协调现有共享路径 `server/app/routers/sync.py`、`server/app/services/sync.py`、`web/src/sync/engine.js`、旧端兼容测试以及所需的 `web/src/stores/mistakes.js` 和冲突界面。正式域模型、路由、事件注册和新客户端投影另按事实所有者分派。
- **正式灰度**依赖 #32 中经核验的账号/设备身份与撤销、旧端支持版本清单、迁移两次对账及回滚演练、Owner 灰度范围。若目标归属依赖档案，先核对 R-02/HIST。正式 F3 重连另等白名单、权限、DAG 和一致快照放行。当前可完成合成验证；上述依赖未冻结时无法保证已迁移错题的旧端重连、删除或正式历史显示正确。[#32 身份接入](https://github.com/2667598938/yanshi/pull/32) · [F3 准入](../../specification-baseline/spec/85-f3-offline-sync.md#L12)

## 验收与证据

下列验收针对未来获准的实现；完整命令随固定基线和测试入口交接。

| 核验 | 做法与应收证据 |
| --- | --- |
| 两次同输入迁移与墓碑 | 隔离 PostgreSQL 串行运行同一来源水位和映射版本两次，含不同账号同 ID、有效历史、无正文墓碑、日期字符串、未知时间、损坏 JSON 与附件权限样本。对照每账号/类型计数、稳定 ID、来源哈希、墓碑及异常清单，正式轮次、结算与事件为零。再加一段含编辑/删除的增量，注入中断后重跑并核对没有复活或重复。 |
| 旧端读写和重连 | 使用固定最旧支持客户端加新客户端，独立上下文缓存相同合成源。覆盖旧全量和增量、资料编辑、旧整条重发、操作 ID 同载荷重试与异载荷、混批整批冲突和继续同步其他记录。检查 UI 确认与实际回执一致。保存请求顺序、脱敏回执、两端 IndexedDB 队列及服务端对账。另用无关账号和已撤销设备验证授权隔离。 |
| 正式历史、发布和回滚 | 正式轮发生并发结算后，旧端改 revision 重发仍不能改变其唯一结算、下一轮和领域事件数。分别在首条正式写入前、正式提交后、提交响应丢失时关闭门控；核对已提交回执仍可受权读取，未接受的候选有明确状态，回滚保留历史/墓碑且不重复事件。故障后再次开启前核对快照和水位；增加游标值未超前但数据代际变化用例。覆盖 REV-T23/T24/T25/T43/T50 与 F3-T34，#60 的 SQL 证据仅覆盖 DB-C09/TX05 的夹具不变量。 |

本轮实际执行的前端基线命令如下，固定快照中使用已有依赖目录。退出 0，3 个文件、9 项通过，分别覆盖旧错题到期推进、失败回退与重载历史、通用待发队列及冲突回放。另执行 `python3 tools/codex_queue.py --owner codex-3` 和迁移链 AST 静态核对，均退出 0。既有后端用例提供 CAS、墓碑和恢复后全量基线，本轮未另跑；[基线 #59 后端 CI](https://github.com/2667598938/yanshi/actions/runs/47656039608) 已通过。当前没有正式迁移实现、旧客户端二进制对测或生产证据。

```bash
cd web
npm test -- tests/mistake-review-due-transition.test.js tests/mistake-review-retry.test.js tests/sync-boundaries.test.js
```

[游标与恢复用例](../../../server/app/tests/test_sync_cursor.py#L6) · [通用冲突用例](../../../server/app/tests/test_sync_conflict.py#L60) · [复习 UX 验收](../../specification-baseline/spec/32-r0-07-review-ux-governance.md#L58) · [F3-T34](../../specification-baseline/spec/88-f3-f2-traceability-gates.md#L336)

下一动作由 Codex 1 审查并决定先分派合成迁移段，或先冻结旧端兼容选择。确认 Owner 决定后再冻结支持版本与验收口径。
