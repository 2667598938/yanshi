# 4C-LEARN-001：任务页面 → 本地 → 同步核对

负责人 Codex 3，审查者 Codex 1；本卡仅提交学习现状、差距与下一切片建议。未修改业务、协议、数据模型或任务池，未合并历史分支。

## 固定依据与验收范围

- `spec_ref` / `code_base_ref` / 本次 main 快照 M：`cf308935f6f6606de06da60bd314bb6ee48d4ce8`。
- 学习历史 L：`c73e642e82cc5e2762de2bb59b285b9342ad69a1`；线上闭环候选 O：`09fa13742db762226745e3e728edad98cfb5c9fb`。
- 本卡目标分支 `docs/four-codex-learning-map-001`；唯一可写目录 `docs/four-codex/codex-3/`。
- 下表及正文以 `M:相对路径` 引用现行源码，历史差异明确标 L/O。逐文件 Git blob 与 SHA-256、比较结果及静态检查存于 [source-evidence.json](source-evidence.json)，共 49 条固定源码引用。它们证明读取过这些字节，不证明程序运行通过。
- 运行验收、浏览器、真实 PostgreSQL、CI 均 `not_run`；独立审计 `not_requested`。本卡静态核对已完成，不能填充 V-A1–V-A5 或学习功能的运行通过状态。

正式产品原则取自 `M:docs/specification-baseline/spec/16-decision-log.md`：ONB-D01（游客真实本地任务与显式导入）、PLAN-D01/02/04/07/09（独立任务、时间/状态分离、历史、统计及跨域）、FOCUS-D07（状态独立）、REV-D01（收录不依赖 AI）。`02-learning.md` 解释功能范围；`23-r0-05-planning.md` 明确技术参数、接口及实现细则仍为候选。

`contracts/openapi-learning.json` 的 `info` 明示“未实现、未冻结”，任务接口为 `proposed-not-implemented`。`learning-domain-contracts-v2.7.14.candidate.json` 实际是 REV14 错题/复习合同，不是可直接实施的任务创建 payload。不能因文件存在或已有完整开发授权就冻结新 API。

## 页面到服务器的现行链路

| 层与 M 路径 | 实际源码行为 | 与新规则的边界 |
|---|---|---|
| `web/src/views/TasksView.vue` | `save()` 将标题、科目、phase、验收标准、dueDate、estimatedMin 交 tasks store；`toggle()` 由用户点击完成/重开；专注入口只带 taskId/subjectId/content 跳转 | 无日期行进入“其他待办”，未丢失，但未单独分组；列表完成态是旧 done 布尔值 |
| `web/src/stores/tasks.js` | add/update/toggle/remove 调用同步引擎；新增 dueDate 缺省今日，显式空字符串保留；toggle 写 done/doneAt；内存更新前检查账号 scope | 未实现新任务事件、原定日/排期/截止分离；rangeRate 是当前 dueDate 队列，不能称原计划兑现率 |
| `web/src/db/index.js` | Dexie tasks 与 outbox/syncMeta，账号库 `yanshi_db_u<id>`；scope 检查实际数据库对象；可按参数导入游客数据 | 当前数据库结构可作为历史证据，不能当冻结的新学习模型；显式导入的完整产品链本次未运行 |
| `web/src/sync/engine.js` | writeRecord/patchRecord 在 tasks+outbox+syncMeta 事务内写本地并排队；同记录改动合并，删除未提交新项可直接移除；batch 和 operationId 持久化 | 此处支持旧通用 record，不等于新 `planning.task.*` 注册命令已准入 |
| `web/src/api/index.js` → `server/app/routers/sync.py` | 已有 `/api/v1/sync/commands` 和 `/records?since=`，使用当前登录用户鉴权 | 与 F3 拟建 `sync.push` 是不同合同；本卡未打开任何写接口 |
| `server/app/schemas/task.py`、`schemas/sync.py`、`services/sync.py` | TaskValue 检查旧字段；operationId+签名幂等，expectedRevision 冲突整批回滚；LearningRecord/LearningChange/LearningOperation 同事务提交 | 不是新 tasks/task_events、统一回执、绑定主体的 opaque cursor 或新依赖 DAG 的实现证明 |
| `web/src/sync/engine.js`、`sync/account.js` | 回执与 outbox 版本匹配才清除；请求期间本地变更保留并更新 revision；pull 跳过未推送/待裁决项，随后刷新 store | 断网、刷新、并发、账号切换需真实测试；源码注释和测试文件存在不能代替运行 |

旧同步与新 F3 必须分别记录：`M:spec/85-f3-offline-sync.md`（完整路径位于 `docs/specification-baseline/` 下）仍要求新 push 关闭，命令白名单、DAG、时间/权限及一致快照未验。旧同步链的存在不能消除这些新准入缺口。

## 领域差距与已有验收入口

以下路径均在 M，列出测试入口仅为复验准备，本卡没有执行这些测试。

| 领域/正式原则 | 现行证据 | 缺口与相关测试 |
|---|---|---|
| 任务：PLAN-D01/02/04/07/09 | TasksView、tasks store 与旧 TaskValue 已能表达独立任务、空日期、验收标准及手工完成/重开 | done/dueDate 不足以表达新时间和事件模型；`web/tests/crud-w1.test.js` 侧重表单且 mock 同步写入，不覆盖完整保存链；`reactive-clock.test.js` 是日期变化入口 |
| 专注：FOCUS-D07 | `web/src/stores/timer.js` 的 taskSeconds 从有效 sessions 求和，记录 taskId；`web/tests/learning-cycle.test.js` 含任务关联及休息不造时长 | 关联不等于任务完成；新全局租约、fence、跨设备候选裁决不能据旧路径宣告通过 |
| 错题/复习：REV-D01 | `web/src/stores/mistakes.js` 保存题/解析图片、本地阶段和复习历史；`web/tests/mistakes.test.js`、`review-v3.test.js`、`sync.test.js` 为复验入口 | 当前数组/阶段不是新 problem/version/occurrence/settlement 领域；REV14 单次正式结算及并发唯一性未在本卡核实 |
| 离线/隔离：ONB-D01、新 F3 候选 | `web/tests/accounts.test.js` 覆盖账号隔离；`sync-boundaries.test.js` 覆盖请求期间修改、删除、冲突和墓碑；后端 `test_sync.py`、`test_sync_conflict.py` 含幂等/CAS路径 | 前端 HTTP mock 测试不证明真实服务及 PostgreSQL并发通过；新快照/cursor/白名单依赖仍保留 |

## 两个历史快照的处置

`git merge-base --is-ancestor L M` 返回 0：L 已是 M 的祖先，不应把整条旧学习分支作为“未做”重复开发。对比选定九个文件，engine、mistakes store、sync.test 和 sync-boundaries.test 与 M 完全相同；TasksView、tasks store、timer、TaskValue、后端 sync 后续有变化。L 缺少 M 的 dayPeriod 保存及后续偏好/星光处理等差异，回拷会回退已有行为。L 的升级说明可作为历史需求证据，不能覆盖当前重建规范。

O 不是 M 的祖先。O 的 tasks store、mistakes store、TaskValue、后端 sync 和两份同步测试与 M 同字节；**独有可复用候选**在 TasksView 的单行 pending/禁用/错误提示及 engine 的 scope 绑定，另有 timer 差异。现行 M 未包含这些具体保护，但本卡没有运行 O 的测试，不能签署安全可复用或整分支合并。若后续采用，仅从固定 O 选择明确代码与对应测试，重新以当前基线审查和复验。此比较限列出的九个文件，不推断其他领域分支状态。

## 首个可独立验收的后续切片建议

建议总控新派 `4C-LEARN-002`：**修正任务页“今日完成”侧栏恒为 0 的展示错误，并建立现行任务保存/完成链的回归证据**。这是现有页面一致性修复，不开始新任务领域或新同步协议。

静态反例直接来自 M：store 的 `open` 已排除 done，页面 `todayTasks` 从 open 取今日行，侧栏却再求 `todayTasks.filter(t => t.done).length`，因此恒为 0。顶部使用 `tasks.todayAll` 可显示已完成数。假设今天两项，一项完成：顶部应为 1/2，侧栏现有表达式必为 0。另一个侧栏“今日任务”取的也是待办数，需要明确与顶部总数一致，不能偷偷把“待办”当全部。

**实现边界候选：**

- 仅修改 `web/src/views/TasksView.vue`；新增 `web/tests/tasks-today-count.test.js`（任务卡需分配唯一写入者）。默认无需改 tasks store、engine、API、数据模型或迁移。
- 预期统一口径：顶部“今天 x/y”、侧栏“今日任务/今日完成”基于当前账号 `dueDate===today` 的同一集合，完成数为其中 done；补做旧任务仍只计页面已有“今天实际完成”指标，不混进今日排期分母。文档明确为现行本机集合，不宣称新服务器权威统计。
- 测试使用真实 Pinia、tasks store 和 fake-indexeddb，实际调用保存/完成流程；仅 HTTP 边界 mock。不要沿用 CRUD 表单测试把 writeRecord 全部 mock 后声称已验本地持久化。
- 若测试暴露 engine/账号切换问题，先交总控另派有范围的缺陷卡；不要顺手移植 O 或改共享引擎。

**候选验收（均待实施后运行）：**

1. `LEARN002-T01`：固定学习日，今日两项（一完成）+逾期、未来、未排期混合集合；顶部与侧栏均为今日总数2、完成数1；其他组保持可见。
2. `LEARN002-T02`：通过实际 store 完成今日项，Dexie 中 done/doneAt 与 outbox 同时变更，两个展示区域更新；重开后同时减少，事件不伪称新任务事件。
3. `LEARN002-T03`：断网保存成功保留任务和 outbox；重新 load 及 mock HTTP 确认后任务不重复，revision 更新、队列清理且 KPI 不变。此项仅证明本地与 HTTP边界协议，不证明线上服务。
4. `LEARN002-T04`：到次日/切换账号重新计算；昨日完成和另一账号任务不计入当前今日集合；当集合真实为空时显示0，加载/失败不得冒充完整云端统计。
5. 在 `web/` 执行 `npm test -- tests/tasks-today-count.test.js tests/crud-w1.test.js tests/reactive-clock.test.js tests/accounts.test.js tests/sync-boundaries.test.js`，再 `npm run build`；保存当前候选 SHA、环境、命令、退出码与原始输出。当前为 `not_run`，不预填通过。

**依赖与准入：**总控固定当时 main/规范 SHA，确认以上旧页面展示口径、分配两文件单写与独立审查后可派卡；无需等新 R-02 档案模型或新 sync.push 解锁。身份 A1→A5 及其审计仍按原依赖，不被此修复替代；HIST→R-B1→R-B2→R-02、A00/F0 阻断继续记录，任何扩大到新模型/新协议的任务须先满足对应合同和技术准入。当前卡只提出切片，未领取或实施 `4C-LEARN-002`。

## 本卡返回与复验

- 静态核对：49 条固定源码的 blob/SHA-256 回读、两个祖先关系、九文件差异分类及五个反例相关表达式检查通过，详情见 JSON。
- 本卡变更仅本目录。提交 SHA/PR 在交接消息和总控队列登记，避免文件自引用自身提交；本卡不自行写中央队列、不自签独立审计。
- `local_status=mapping_complete`；`audit_status=not_requested`；`runtime_status=not_run`。需 Codex 1 审查引用、差异结论和后续切片边界，再决定新派卡。
