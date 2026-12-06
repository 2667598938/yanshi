# 4C-COLLAB-AI-001：房间、AI候选及现有CI证据核对

日期：2026-12-06 UTC。执行者 codex-4；独立审查者 codex-1。本次仅在指定文档目录交付状态映射和后续切片，不修改业务、测试或迁移，不合并、不部署。

## 基线与结果边界

- `spec_ref` / `code_base_ref`：`cf308935f6f6606de06da60bd314bb6ee48d4ce8`（main）。独立工作目录 `/workspace/yanshi-codex-4`，分支 `audit/four-codex-collab-ai-map-001`。
- AI候选：`codex/yanshi-ai-gateway@c9070f7b5f34db5d701a66faf51bd711c2695ede`。
- Personal审计及测试：`audit/personal-ai-governance-20261205@4e243d10deac4d4c8afc57e4bfbcbdbe1abe9769`。原报告审计业务基线为 `09e48c99d36a0751942c2e17d1e9bcd209fa4572`，不是Gateway候选。
- 既有增量审计：`audit/continuous@29fedee2c8761b44c93184df6bf086194955d9c2` 的 R016。
- 本轮 `git ls-remote` 读回以上四个分支，与上述SHA一致。#29实际为 open、draft，head仍为 `4e243d10...`；API返回其base SHA为 `09e48c99...`。不能把PR记录的base、工作目录父提交和当前main混为一项。

固定文件摘要在 [SOURCE-MANIFEST.json](SOURCE-MANIFEST.json)。已执行文件/路径/摘要及文档范围核对；功能运行、浏览器、真实设备、外部模型、迁移演练均 `not_run`。读取历史CI日志不等于本轮运行或独立验收通过。候选代码存在不表示已合入main、已部署或原问题已关闭。

## 正式依据与现有房间行为

`spec/16-decision-log.md` 的 SOC-D01–13、AI-D01–12及工程方向为批准依据；`spec/43-r0-11-social-rooms.md` 明确产品原则 Approved、派生工程细则 Proposed。不把候选心跳阈值、表结构和接口当作冻结合同。C2.2实施授权不解除这些产品/技术/验收约束。

| 领域与依据 | main中可直接定位的行为 | 差距与下一步边界 |
| --- | --- | --- |
| 成员与共享，SOC-D02/03/05 | `server/app/services/room.py::require_member`、`room_state` 检查本房成员/共享确认；非共享或隐私成员的目标、统计等字段从响应移除 | 保留现有服务端过滤。不能据此宣称细粒度字段授权、全部历史窗口和所有接口已通过 |
| 在线状态，SOC-D03/04/13 | `services/presence.py` 有设备记录、活动窗口、房间有效成员检查和单位置投影；`room.py::room_state` 计算在线/隐私；`RoomView.vue::presenceText` 保留成员状态区及“隐私中” | 当前无有效记录/超时统一落为offline；前端 `!m.online` 显示“离线”。批准原则要求未知/缺失不得伪装离线，需区分主动离线与未确认；阈值仍待核定，不在本次自定 |
| 房间排行，SOC-D09、43“实时与归属” | `_aggregate_sessions` 由有效 `SessionFact` 按user/date聚合、排除冲突/删除；`room_state` 限定可读成员并隐藏私密统计 | 聚合没有房间位置区间交集条件；它是个人全站事实的成员投影，不能声称已实现房间内专属学习时长。新房间归属算法需位置/授权窗口正式合同和独立验收 |
| 成员生命周期与个人学习，SOC-D03/04 | `leave_room`、`kick_member` 清成员/房间在线记录；计时学习服务另有权威 | 静态分离方向可保留；退出/被踢后个人计时、多端旧事件和重连行为仍待实际验证 |
| 音视频，SOC-D06 | 已有 `routers/room_media.py` 和 `web/tests/room-media-lifecycle.test.js` 等实现/测试路径 | 不等于真实跨网络、移动端拒权、退出停轨已通过；文字优先和媒体独立发布门继续保留 |

可复用现有普通回归入口包括 `server/app/tests/test_rooms.py`、`test_room_sharing.py`、`test_room_boundaries.py`，以及 `web/tests/room-lifecycle.test.js`、`group-presence.test.js`、`presence-identity.test.js`。本次未运行这些测试，不按文件存在计通过。

## AI主线、候选与旧审计的对应

批准AI-D02要求平台模型主路径、动态目录与逐能力验证；BYOK不是首发主链。`04-ai.md` 的 BILL-D01要求普通用户AI服务与独立计量规则一致。`161-f3-learning-ai-tool-contracts.md` 对候选工具仍有禁用与准入要求；旧代码有有限工具实现不构成新工具开放许可。

| 旧审计事项 | Gateway候选实际代码 | 本轮结论 |
| --- | --- | --- |
| PER-F03：Provider注册/DTO不一致 | `schemas/ai.py` 的Provider从 `services/ai_providers.py::PROVIDERS` 生成校验与JSON schema，不再手写旧Literal | 有明确候选整改；应以候选SHA重跑目录/DTO/UI一致性正常用例，旧main失败不能自动关闭 |
| PER-F04：模型目录获取无完整预算 | `services/ai.py` 记录所有cursor并设置页数、模型数、单页/总字节和整体时间限制；错误返回具名目录结果 | 有明确候选整改；20页/5000模型/30秒等是当前代码参数，不是本轮批准的产品常数。测试缺失/边界结果仍需证据 |
| PER-F01：受控出口一致性 | `services/outbound.py` 有受限客户端与连接目标约束，`ai_gateway.py` 对目录、对话、流和Agent调用使用出口上下文 | 候选存在防御性实现。仅做一般代码审查；未构造、运行或复现漏洞/攻击，不把静态检查写成安全验收通过。既有发现交适当后续复核 |
| PER-F02：生产独立加密配置 | `services/ai_key.py` 有版本化keyring及生产独立密钥校验，`ai_gateway.py::_require_byok_master` 在凭据使用前检查 | 原专项测试断言 `create_app` 初始化时拒绝；候选新增的是凭据使用路径校验，`main.py::create_app` 未见同一启动校验。时机不同，不能直接称原启动用例已修复。保留历史密文/轮换兼容性要求 |
| PER-G01：平台治理、运行与结算 | 候选有平台连接、目录、发布/能力证据/allowlist、`ai_owner.py` 的主管理员授权和二次验证；`ai_gateway.py::_check_platform` 在校验后明确返回409“平台模型计量与结算尚未启用” | 平台执行闭环未开放是当前代码事实。`ai_owner.py` 依赖现有admin及配置邮箱，不等于已落成正式独立Owner身份/audience。无权威Run/结算证据不能开放收费平台执行 |
| PG-T03/05：BYOK默认关闭策略 | `routers/ai.py::require_ai_setup` 仍直接return；候选保留个人Key配置路径 | 仍需核对批准首发策略和AI-D13 Proposed边界。不能以“关掉测试”或不经决策删历史Key来消除失败 |

## #29实际失败归因

只读取得Run元数据、Job步骤和完整解码日志后，保留必要摘录于 [CI-29-EVIDENCE.json](CI-29-EVIDENCE.json)。不重新运行历史安全测试，不访问生产或真实Key。

| Run / Job | 实际运行基线 | 日志结果与归因 |
| --- | --- | --- |
| [47524644105](https://github.com/2667598938/yanshi/actions/runs/47524644105)，后端Job `145688367885` | Run head为 `4e243d10...`；checkout日志为PR merge `78b0458dda6871692d5674bce67a9591fcdd0b7a`（合入旧main `09e48c99...` 的测试合成提交） | 依赖安装、安全审计、迁移成功；pytest为 **8 failed / 382 passed / 12 skipped**。前端和容器Job成功。失败发生在新增Personal测试，不是安装/迁移/runner不可用 |
| [47524644145](https://github.com/2667598938/yanshi/actions/runs/47524644145)，Job `145688284958` | 明确checkout `4e243d10...`；`AUDIT_BASE_SHA=09e48c99...` | pytest为 **8 failed / 16 passed / 12 skipped**；记录和上传证据成功，最终 `Preserve failure gate` 使用 `CHECK_EXIT=1` 正确使Job失败。失败计数不是8个已证实现网漏洞 |

两次日志中的8个失败同源：Provider DTO两项（PG-T01）、BYOK默认门两项（PG-T03/05）、既有出口测试一项（PG-T15）、模型目录结束条件一项（CAT-S01）、生产加密初始化两项（missing-key / same-as-jwt）。PG-T03/05涉及新治理策略与历史行为的适用边界，必须保留批准/Proposed区分；其他项也不能从测试失败直接推断真实外部服务发生事故。

专项证据Artifact `15935020947` 实际存在、未过期、大小12921 bytes，GitHub声明ZIP摘要 `564d203efdf9d10d65a8ecb0cc2af5e8ddc162b6770a01e54d3665673e382406`。本轮未下载ZIP，未做内部成员摘要回读，因此不称全量产物已独立核验。12个skip保持blocked，16个passed是子测试计数，不是20项功能全部通过。

## 可交付后续切片

以下为派工候选，不是本次已实施代码。由codex-1先核定依赖及准入，再派任务；每片绑定自己的代码父SHA、可写路径和独立审查。优先做环境证据与用户可见的有限功能，保持复杂平台执行关闭。

| 候选切片 | 软件改动及范围 | 用户可见/交付验收 | 依赖与状态 |
| --- | --- | --- | --- |
| C4-NEXT-CI：明确AI审计目标和结果分层 | 在独立测试环境将 `baseline_sha`、`candidate_sha`、`test_suite_sha` 与实际checkout分开记录；保留JUnit/日志/逐项结果及退出码；基线差距与候选复验不混报。路径 `.github/workflows/personal-ai-audit.yml`、`server/app/tests/personal_ai/record_results.py` | 审查人能从单份产物判断运行哪份代码、哪些失败/blocked；已知失败不被吞掉；无需真实模型或凭据 | 需明确候选交付分支及审计变更权限；不能直接关闭audit-only scope断言来混入业务。prepared，未实施 |
| C4-NEXT-CATALOG：可选择且一致的供应商目录 | 基于c9070f7复用动态Provider和目录结果，在正常配置流程显示相同可选供应商、可理解的目录失败及手填模型入口；不重复另造注册表。路径 `server/app/schemas/ai.py`、`services/ai_providers.py`、`web/src/views/AiSettingsView.vue` 及相关正常功能测试 | 已列供应商可保存并请求目录；未知项给明确错误；目录不可用不无限加载，保留手填入口；输出不包含Key；旧用户配置保留 | codex-1先选定候选整合范围并核对合同，真实供应商连通另验；prepared，未实施 |
| C4-NEXT-STATUS：成员状态的未知展示 | 在现有成员在线区域区分明确离线和未确认/缺失；保留“隐私中”及共享限制，前后端字段依据正式增量合同。路径 `services/presence.py`、`services/room.py`、`web/src/views/RoomView.vue` 和状态显示正常回归 | 普通正常成员看到在线/离线；尚无确认或读取失败显示“待确认”；隐私成员仍显示“隐私中”；退出房间不结束个人计时；所有成员卡保留状态区 | SOC-D13已批准；具体DTO/兼容默认值、事件语义需先批准/核验；不自定新心跳阈值。prepared，未实施 |
| C4-NEXT-PREFLIGHT：部署配置就绪反馈 | 将AI独立加密配置的启动/就绪时机与既有验收合同对齐，先提供配置预检及明确禁用原因；使用合成配置做正常环境检查，不旋转真实密钥。候选路径 `server/app/main.py`、`services/ai_key.py`、部署说明 | 运维在开放AI前看到配置就绪结果；未就绪时用户得到可理解不可用提示；已有历史会话仍可读取、密钥不写日志 | 需codex-1确认启动失败与局部AI禁用的正式策略；历史密文兼容/回滚方案为前置。prepared，未实施 |

以下维持待准入：房间位置区间账本及排行算法、独立Owner身份、Run/报价/结算、完整Key轮换、AI-D13 BYOK计费/权限细则、新工具和真实音视频发布。它们需要各自正式合同、依赖和真实验收，不并入上述有限切片。

## 交付与交接

本次交付是文档、固定来源摘要、实际CI只读证据和候选切片；运行结果为 `not_run`，独立审查为 `not_requested`，交付后由codex-1审查绑定本任务提交。未改变V-A1–V-A5、R-HIST或B/R-02状态。R016身份问题由codex-2整改、codex-1审计，本卡不代签身份通过。

代码与测试环境修复将由新卡实施，本卡不自行扩大可写路径。最终Git提交、推送与PR链接由执行后的交接回报给出，不在文档预填虚构SHA。
