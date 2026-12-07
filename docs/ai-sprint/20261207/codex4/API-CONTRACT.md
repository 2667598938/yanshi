# Codex 4 提交给统一网关与 AI 前端的接口提案

固定代码基线为 `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935`。本文件补充 [Codex 1 首批网关合同](https://github.com/2667598938/yanshi/pull/131)。

## 网关与计量

- 以下路径省略 `/api/v1`。聊天路由接受 `model_id`（平台稳定 ID）与 `model_mode`（`auto` 或 `manual`）。账本未就绪时，聊天、音频、文档问答及图片转录返回 HTTP 409 / `40920`，包括未提交选择和管理员走普通用户入口的请求。
- 请 Codex 1 确认聊天执行授权接口。现有适配调用网关的 `require_user_settlement`。结算开放后建议由 `authorize_user_call` 根据当前认证账号、模型选择和必要能力授权，提供供应商协议、规范化 API 前缀、原生模型 ID、已验证能力和服务端凭据。显式 `model_id` 或 `manual` 固定所选模型。`auto` 的备用也应满足授权和能力约束，并在首段内容输出前决定是否切换。
- 建议授权对象提供按 `run_id` 幂等的 `reserve` 与 `finish`。出站前预占，用原始用量结算，未知字段留空。失败、截断、取消、断线均要可对账。请返回独立的供应商尝试标识，并确认终态、计量、释放的事务边界以及工作进程中断后的恢复规则。
- 语音需补充可验证的 `audio_transcription` 与 `audio_speech`，含模型发布、权限及计量报价。当前适配 OpenAI 官方音频端点。未接入的服务商、缺少凭据或权限时明确返回原因。
- `PUT /ai/key` 返回 HTTP 403。`POST /ai/models` 在结算关闭期间返回 HTTP 409 / `40920`。`GET /ai/key` 返回未配置。`DELETE /ai/key` 允许清理历史个人密文。已登记的纯 AI BYOK 回归由 Codex 4 迁移。混合账户、支付、房间及学习回归由总控另行协调。

- `/ai/enabled` 提供 `personal_api_enabled: false`。聊天入参已实现 `use_learning_records: false`，关闭学习摘要与本人学习工具。Codex 1 可在目录中发布 `learning_records_opt_out: true` 供 Codex 3 启用选项。所有场景缺省时都不注入学习摘要，需用户在本次明确开启。

## SSE、停止与历史

- `status` 事件携带 `state=waiting_first_token`、`conversation_id`、`message_id`、`run_id`、`sequence`。每个事件用同一 `run_id`，`sequence` 从 1 递增。`delta` 保留 `text`，携带 `streaming`。`done` 保留既有字段并携带 `succeeded`。`error` 保留 `message`，携带 `reason`，并区分 `truncated`、`canceled`、`failed` 和 `interrupted`。
- 主动停止先调用 `POST /ai/messages/{message_id}/cancel`，请求为 `{"run_id":"…"}`。收到当前状态后取消本地 SSE 读取。仅会话所有者与对应 run 可操作，终态不可覆盖。刷新或离开页面可直接关闭读取，未主动停止的连接中断按 `interrupted` 处理。
- `GET /ai/conversations/{id}` 的助手消息提供 `state`、`reason`、`run_id`，同时保留 `failed`、`aborted`、`interrupted`。请前端按具体状态渲染，并在会话仍生成时刷新状态。现有重试和「将建议转为练习任务」直接写入 `input` 与 `attachments`，请改为独立发送参数，保留当前草稿。生成过程里的学习摘要提示也应按场景显示。
- 本切片复用 `AIMessage.tool_trace` 与现有租约。过期后首次读取或下次生成会将活动状态恢复为 `interrupted`。请在网关集成时验证实际生产数据库的并发和退出事务。

## 文档、音频与联网

- `POST /ai/chat/documents` 接受 multipart `chat`（与聊天请求相同的 JSON 文本）和 `file`（最多 2 个，合计 8 MB）。文档为请求级私有输入。后续需用原文时须再次上传。长期存储需要统一文件所有权、配额、删除和引用模型，请由 Codex 1 提供。
- 引文定位使用 PDF 原页码、Word 段落号、PowerPoint 幻灯片号、Excel 工作表名。请在共享依赖增加 `pymupdf`，在需要 OCR 的环境配置 Tesseract 和 `YANSHI_AI_OCR_LANGUAGE`，并验证容器语言数据包。
- `POST /ai/audio/transcriptions` 接受 multipart `file` 和可选 `selection` JSON，返回 `data.text` 与 `data.run_id`。`POST /ai/audio/speech` 接受 `{text, model_id?, model_mode?}`，返回 `audio/mpeg` 与 `X-AI-Run-ID`。
- `use_search: true` 使用服务端 Brave Key。只有当前问题的前 200 字符发送给搜索服务。正文从验证过的公网 HTTPS 地址读取，不跟随重定向，限制响应大小和正文长度。`sources` 只包含正文读取成功的网页。

## 天翼真实供应商验证（2026-12-07）

验证在本机运行，使用合成素材和独立供应商诊断。平台普通聊天未出站，测试未改动正式账本或生产配置。用量来自真实响应，实际供应商账单金额未返回。

| 测试 | 真实结果 | 输入 / 输出 token | 供应商请求 ID |
|---|---|---:|---|
| 授权模型目录 | HTTP 200，返回 `xing4.1-preview` 和 `xing-vl2.0` | — | `2a6a940aa090b19a688b163ff85263d4` |
| 本地提取合成 PDF 和 Word 后发送文本 SSE | HTTP 200，`stop` 和 `[DONE]`。完整回答 `PDF_MARKER: ORBIT-47 (synthetic.pdf, 第 2 页); WORD_MARKER: MAPLE-82 (synthetic.docx, 段落 1)` | 111 / 38 | `e6052897-0ddf-9705-8c05-786039f809ad` |
| 合成红色 PNG 视觉 SSE | HTTP 200，`stop` 和 `[DONE]`，完整回答 `Red` | 74 / 2 | `38ed3d092ebf12e585111ef28a3cd4d2` |
| 供应商截断 | HTTP 200，先返回 `alpha`，结束原因 `length`，随后返回用量和 `[DONE]` | 18 / 1 | `e077dd33-d673-9b49-8d75-4d2c4261ba89` |
| 研时流式适配器实连截断 | 退出 0，识别 `truncated`，捕获部分输出 `alpha` 和原始用量 | 14 / 1 | `81e43614-0075-9ff5-8d98-2adfb7b5779d` |
| 研时流式适配器实连目录模型 | 退出 0，使用目录返回的小写 ID，完整回答 `OK` | 9 / 1 | `23c3fe61-8f6a-9e69-8bff-badf3267e557` |

本次发现供应商在截断帧之后才发用量。执行层现将已收到的 token 计数和脱敏请求标识随失败交给计量接口，刷新历史可读取已保存的 token 数。供应商接口验证与正式平台流式验收分别记录。语音、Brave 查询和正式钱包结算仍受阻。Codex 1 的固定组合环境已用英文 Tesseract 识别合成扫描 PDF。中文 OCR 和部署依赖待验证。

纯 AI 定向与迁移回归共 121 项通过。与 Gateway 固定提交 `349cd18b7663a57100f84b745f65fe7a67b6fc4b` 组合运行 60 项通过。测试中的授权替身仅用于执行层和持久化断言，供应商运行证据见上表。

## 2026-12-07 接续验收（第二轮）

### 基线与候选

| 项 | 完整 SHA | 说明 |
|---|---|---|
| main | `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935` | 队列固定基线 |
| #131 网关 | `4ca4f20627c2500a29f2d1e16c3f1c7ad9713716` | 执行代码头 `e3c44870260fbae36085663b79fc280dfb5d0f6a`，最新提交仅补文档 |
| #133 用户端 | `3397767287a7d17746bcef566404ff7737340771` | 最新头，CI 前端仍 2 项失败 |
| #134 本卡 | `b3092d5770d3104d107ae7446833b9bd2e0a220b` → `b9e0b9f56e1ac07175a88a9e27ecd867bc766326` | 上一轮交付 → 本轮接续提交 |
| #132 后台 | `1e0c720e0bdd13511bb4bccedc1f1d00bde40e15` | 本轮未纳入组合，仅记录 |
| 组合验证树 | `4007aac2479d39e82dbafb90074b727d25ff7c4c` | 本地 main + #131 + #133 + #134(`b9e0b9f5`)，未推送 |

本轮改动仅落在队列 `write_paths` 内：`server/app/routers/ai.py`、`server/app/services/ai_search.py`、`server/app/tests/test_ai_stream_reliability.py`、`server/app/tests/test_ai_multimodal.py` 及本文档。未修改网关、计量、模型、Schema、迁移、用户端组件及混合回归测试文件。

### 网关执行契约核查（#131）

- `server/app/services/ai_gateway.py` 仍为 `BILLING_READY = False`，仅提供 `require_user_settlement()`：抛出 HTTP 409 / `40920`。`authorize_user_call` 在 #131、#132、main、dev 均无定义；`server/app/services` 中不存在 wallet、ledger、settlement 或预占释放模块。
- 结论：正式调用授权、额度预占、实际用量结算与释放**均未提供**，网关继续关闭。平台执行接入无法开始。
- 服务器端复验：普通成员（`test_ai.py::test_platform_generation_fails_closed_with_or_without_model`）与管理员（`test_ai_stream_reliability.py::test_admin_ordinary_entry_is_blocked_without_supplier_egress`）走普通入口均为 HTTP 409 / `40920`；管理员用例覆盖 `/chat`、`/chat/stream`、`/runs`，并把 `httpx.AsyncClient` 替换为禁止出站的替身，记录到 0 次供应商调用。
- 手动固定模型、自动模式回退、失败/截断/取消的真实对账：**BLOCKED**，负责人 codex-1。待网关开放测试环境后按“授权 → 预占 → 首段前定路由 → 原始用量结算/释放”的顺序补验。

### 与 #133 的用户端联合验收

- 事件字段与 #133 消费一致：`status` 携带 `run_id`、`sequence`、`conversation_id`、`message_id`；`delta` 携带 `text`、`streaming`；`done` 携带 `succeeded`；`error` 携带 `reason` 及 `truncated`/`canceled`/`failed`/`interrupted` 的终态区分。
- 路由缺口已修：此前 `POST /ai/runs`、`GET /ai/catalog` 均未注册，而 #133 固定使用这两个路径。本轮在 `server/app/routers/ai.py` 中让 `/ai/runs` 与 `/ai/chat/stream` 共用同一流式处理器；`/ai/catalog` 转发网关目录并合并 `learning_records_opt_out: true`，网关缺失时返回 `chat_available: false`、`blocked_code: 40920`。这只是路由接线，不绕过计量；网关一旦实现目录路由，Codex 1 可将该处理器迁入网关侧。
- 本地浏览器复验（**测试替身，非生产供应商、非真实授权**）：普通账号发送合成问题后点击“停止生成”；浏览器网络记录 `POST /api/v1/ai/messages/6/cancel` → 200；数据库消息 `state=canceled`、`reason=用户已停止生成`、`aborted=true`；刷新并重开历史后仍显示“已停止生成 / 重试”。截图见 `evidence/browser-cancel.png`。该运行使用合成供应商与本地授权替身，不能替代真实钱包执行验收。
- #133 自身：AI 相关 67 项中 65 通过、2 失败（`p5-billing` 仍按旧免费额度/Key 文案断言）；组合前端全量 605 项中 603 通过、2 失败，与 #133 CI 的 2 项失败一致。**未闭合**，负责人 codex-3。刷新恢复、断网中断、截断可见、重试/续答/建议重生成保留草稿与附件由 #133 组件测试覆盖。

### 回归结果

- 本分支后端全量：`pytest app/tests -q --tb=short`，退出码 1，**389 passed / 12 failed / 13 warnings / 592.64s**。
- 12 项失败全部位于写路径外，均为旧 BYOK、旧计费或旧场景假设：`test_account_ai.py`(1)、`test_beta_end_to_end.py`(1)、`test_current_workflows.py`(1)、`test_group_v1.py`(1)、`test_integrity_workflows.py`(1)、`test_p5_billing.py`(3)、`test_self_audit.py`(1)、`test_student_workflows.py`(3)。本轮未修改这些文件；负责人为总控按账户、计费、房间、学习路径分派。
- 本分支前端全量：121 个文件、**587 passed**，退出码 0。
- 组合验证树后端全量：退出码 1，**404 passed / 12 failed / 18 warnings / 651.22s**，失败清单与上项完全相同。
- 组合验证树前端全量：122 个文件、605 项，**603 passed / 2 failed**（`p5-billing` 旧口径），退出码 1。
- 组合验证树 AI 定向：gateway、protocol、stream reliability、multimodal、ai、model catalog 共 **66 passed**，退出码 0。
- 上次全量 CI `47765551659`（head `b3092d5`）：后端测试失败；前端测试、生产构建、Windows 静态检查、Linux 容器验收通过。
- 独立审查：PR #134 当前 reviews 为 0，未满足队列要求的独立审查；保持草稿。

### 多模态验收

- 文本与视觉沿用固定提交 `b3092d5` 的真实天翼证据（上表 5 次调用，226 输入 / 43 输出 token，实际账单金额未知）。
- PDF：本地 PyMuPDF 2.2（仅测试环境安装，未写入锁文件）跑通合成 PDF 的页码定位；`deploy/azure/Dockerfile.api` 与 `server/requirements.lock` 均无 PyMuPDF → **部署依赖 BLOCKED**，负责人 codex-1。
- 中文 OCR：本机无 `tesseract`，镜像未安装 `tesseract-ocr` 与 `chi_sim`，仅有协调环境的 `eng/osd` → **BLOCKED**，负责人 codex-1。
- 语音：无获准的 `audio_transcription` / `audio_speech` 模型与凭据；适配器仅支持 OpenAI 官方音频端点，未发起供应商出站 → **BLOCKED**，负责人 codex-1（模型与计量）+ 总控（凭据）。
- 联网：测试环境无 Brave Key，页面显示“联网搜索暂不可用”，搜索入口返回“尚未配置” → **BLOCKED**；正文读取用真实公网请求独立验证，`fetch_public_page('https://example.com/')` 返回 171 字符，无凭据、无供应商调用。
- 地址过滤：`blocked_address` 已覆盖 IPv4-mapped、site-local、NAT64/Teredo/6to4、link-local、loopback、unspecified；与网关公网选择策略对齐，随组合 66 项通过。

### 复现命令与退出码

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| 本分支 `pytest app/tests/test_ai_stream_reliability.py app/tests/test_ai_multimodal.py -q` | 31 passed | 0 |
| 本分支 `pytest app/tests -q --tb=short` | 12 failed, 389 passed, 13 warnings in 592.64s | 1 |
| 本分支 `npx vitest run --pool=threads --maxWorkers=2` | 121 files, 587 tests passed | 0 |
| 组合树 `pytest app/tests/test_ai_platform_gateway.py test_ai_protocol.py test_ai_stream_reliability.py test_ai_multimodal.py test_ai.py test_model_catalog_current.py -q` | 66 passed | 0 |
| 组合树 `pytest app/tests -q --tb=short` | 12 failed, 404 passed, 18 warnings in 651.22s | 1 |
| 组合树 `npx vitest run --pool=threads --maxWorkers=2` | 603 passed, 2 failed | 1 |

### 剩余阻断与负责人

| 阻断 | 状态 | 负责人 |
|---|---|---|
| 正式调用授权、额度预占、实际用量结算与释放 | BLOCKED | codex-1 |
| 真实执行接入与手动/自动/失败/截断/取消对账 | BLOCKED | codex-1 开放后由 codex-4 补验 |
| #133 `p5-billing` 2 项旧口径与前端 CI | OPEN | codex-3 |
| 12 项跨模块旧契约测试 | OPEN | 总控逐路径分派 |
| PR #134 独立审查 | OPEN | codex-1（reviewer） |
| 中文 OCR 与 Tesseract 语言包 | BLOCKED | codex-1 |
| PyMuPDF 进入共享锁与镜像 | BLOCKED | codex-1 |
| 语音模型授权与凭据 | BLOCKED | codex-1 + 总控 |
| Brave 测试环境配置 | BLOCKED | codex-1 + 总控 |
| 生产钱包并发、PostgreSQL 与正式账单金额 | BLOCKED | codex-1 |

## 2026-12-07 接续验收（第三轮：钱包路由接入与冲突修复）

### 远端快照

| 项 | 完整 SHA | 说明 |
|---|---|---|
| main | `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935` | 固定基线 |
| #131 网关 | `dd13956d862eb57fe874e5faa46dd765744e08ce` | 代码头 `1ce90ab88778b48f864cdbba5d60661c4dc20eed`，新增隔离钱包、报价、截断收据、额度分桶、账单对账及入口门顺序修复 |
| #132 后台 | `440ea9ddde0dd064729e48209cbf35204251b748` | 供应商账单对账面板与 Chromium 管理流程测试 |
| #133 用户端 | `75b51758831a7b567ffe3b67645edce519dbcada` | 接入钱包、报价、重连持久化、文档/音频合同；CI 全绿 |
| #134 本卡 | `c537599f04a5fce11783da28696f549bcdfafe36` | 本轮移除重复平台路由；上一轮代码 `b9e0b9f5`、文档 `c48fefa5` |
| 组合验证树 | `75d6c834`（本地） | main + #131 `dd13956d` + #132 `440ea9dd` + #133 `75b51758` + #134 `c537599f`，未推送 |

### 新发现：本卡临时路由遮蔽了网关钱包入口

- #131 在 `server/app/routers/ai_admin.py` 的 `catalog_router` 注册 `GET /api/v1/ai/catalog`、`POST /api/v1/ai/quotes`、`POST /api/v1/ai/runs`、`GET /api/v1/ai/wallet`、`GET /api/v1/ai/runs/{run_id}/receipt`；`main.py` 将 `catalog_router` 排在 `ai.router` 之后。
- 第二轮为补 #133 缺口，在 `server/app/routers/ai.py` 临时注册了 `/ai/catalog` 与 `/ai/runs`。FastAPI 按注册顺序匹配，本卡的两个同名路由先命中，导致 #131 的钱包入口在组合树中永远不可达。
- 复现（组合头 `f756aea7`，含 #131 `57a4de0a` 与本卡 `c48fefa5`）：`test_ai_isolated_wallet.py` **9 项失败**，全部返回 `409 / 40920`，其余 58 项通过。失败覆盖报价单次使用、过期/上下文变化、预占与幂等结算、额度桶、管理员对账、供应商失败、截断结算、并发取消。
- 修复提交 `c537599f04a5fce11783da28696f549bcdfafe36`：删除 `/ai/catalog` 处理函数与 `/ai/runs` 堆叠装饰器，仅保留旧 `/chat`、`/chat/stream` 的 40920 门禁；保留 `LEARNING_RECORDS_OPT_OUT = True` 能力常量；相应删除本卡测试中的 `/runs` 参数与 catalog 断言，避免继续宣称本卡拥有平台路由。
- 修复后同一组合定向 **65 passed**（wallet、gateway、SSE、multimodal、protocol），退出 0；#131 自身钱包测试全部恢复。路由所有权回到 Codex 1，未修改网关、Schema、迁移或计量实现。

### 最新组合回归

- 后端全量：`pytest app/tests -q --tb=short`，退出 1，**417 passed / 12 failed / 0 errors / 19 warnings / 896.04s**。日志 SHA-256 `23DFEC942A45641695BD355E71500CB226A00B4A6332BFF104A14E6C85A3C293`。
- 前端全量：`npx vitest run --maxWorkers=2`，退出 0，**123 个文件通过 / 1 跳过；644 项通过 / 1 跳过**，耗时 602.66s。日志 SHA-256 `AD4FF1A2211DFC9DAACB0B15EAE3561FE890373AA698B318A3ED00FB36738091`。跳过项为 `ai-admin-browser.test.js`（需外部 Gateway 浏览器环境，仓库默认跳过）；`p5-billing` 的 5 项旧文案断言已被 #133 最新头修复。
- 12 项后端失败与第二轮完全相同，全部在本卡 `write_paths` 之外：`test_account_ai.py`(1)、`test_beta_end_to_end.py`(1)、`test_current_workflows.py`(1)、`test_group_v1.py`(1)、`test_integrity_workflows.py`(1)、`test_p5_billing.py`(3)、`test_self_audit.py`(1)、`test_student_workflows.py`(3)。根因仍是旧 BYOK 成功路径、旧免费额度/Key 文案、无结算直接生成和旧场景假设，需总控按账户、支付、房间、学习路径分派。

### #131 CI 的 78 个设置错误与退役 BYOK

- #131 最新头 CI（run `47785900958`）仍为 **6 failed / 317 passed / 78 errors**，退出 1；78 个错误发生在测试夹具阶段，统一为 `PUT /api/v1/ai/key` 返回 `40321`。
- 根因不是钱包逻辑：main 的 `server/app/tests/test_ai.py::friend` 夹具仍写入 `isolated-byok-test-key` 并 mock BYOK；#131 新增的 `guard_legacy_generation` 按退役合同拒绝该写入，于是所有复用该夹具的旧 AI 与混合场景测试在 setup 阶段报错。
- 本卡已在 `b9e0b9f5` 中迁移该夹具：删除 BYOK Key 写入与 `call_openai`/`stream_openai` mock，改为 `authorize_test_model()` 注入平台授权替身，并保留原断言。组合树因此从 78 个设置错误降为 **0 errors**，剩余 6 类旧账户/计费失败与 #131 CI 一致。
- 合并顺序要求：若 #131 先合入 main，本卡的 `test_ai.py` 迁移必须在同一合并窗口生效，否则旧夹具会再次触发 78 个 40321；由 Codex 1 在合并审查中确认，不能用本卡修改网关守卫来规避退役合同。

### 执行与多模态状态

- `/ai/runs`、`/ai/quotes`、`/ai/catalog`、`/ai/wallet` 现由 #131 网关路由提供；本卡只保留旧聊天入口的 40920 门禁。隔离钱包仅在 `environment=test`、`ai_isolated_wallet_enabled=true` 且配置单模型时可用；生产 `BILLING_READY=False`，普通用户继续 40920。第八轮起，对话计量开关不再限定测试环境，也不限单个模型，见第八轮。
- 本轮 65 项定向包含报价 → 预占 → 供应商实际 Token 结算/释放 → 收据 → 取消/截断/供应商失败路径，使用合成供应商，**不等同于真实供应商账单或生产钱包并发验收**；真实账单金额仍 BLOCKED，负责人 codex-1。
- 中文 OCR、Tesseract 语言包、PyMuPDF 入锁/镜像、语音模型授权、Brave 配置与生产钱包并发均维持上一轮 BLOCKED 状态，未在本轮扩大范围。

### 本轮复现命令与退出码

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| 组合树 `pytest app/tests/test_ai_isolated_wallet.py test_ai_platform_gateway.py test_ai_stream_reliability.py test_ai_multimodal.py test_ai_protocol.py -q` | 65 passed, 7 warnings in 95.82s | 0 |
| 组合树 `pytest app/tests -q --tb=short` | 12 failed, 417 passed, 19 warnings in 896.04s | 1 |
| 组合树 `npx vitest run --maxWorkers=2` | 123 passed / 1 skipped files；644 passed / 1 skipped tests in 602.66s | 0 |
| 本分支 `pytest app/tests/test_ai_stream_reliability.py test_ai_multimodal.py test_ai_protocol.py -q` | 35 passed in 24.90s | 0 |
| 本分支 PR CI（head `c537599f`） | 12 failed, 386 passed, 1 skipped in 410.60s | 1 |

### 本轮阻断与负责人

| 阻断 | 状态 | 负责人 |
|---|---|---|
| #131 最新 CI 的 78 个旧夹具设置错误与 6 项旧账户/计费失败 | OPEN | codex-1 合并前接入 #134 的 `test_ai.py` 迁移 |
| 12 项跨模块旧契约测试 | OPEN | 总控逐路径分派 |
| PR #134 独立审查（当前 0 reviews） | OPEN | codex-1（reviewer） |
| 真实供应商账单金额、生产钱包并发/PostgreSQL 压测 | BLOCKED | codex-1 |
| 中文 OCR、PyMuPDF 部署依赖、语音授权、Brave 配置 | BLOCKED | codex-1 + 总控 |

## 2026-12-07 接续验收（第四轮：纳入 #137 后的四方组合）

### 远端快照

| 项 | 完整 SHA | 说明 |
|---|---|---|
| main | `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935` | 固定基线 |
| #131 网关 | `a5d4688943e538c36ca4a709ded8a494376b4cd9` | 新增版本化研时点数定价、免费额度策略、价目发布，移除每日请求上限 |
| #132 后台 | `15d5ccd5` | 免费额度策略面板与模型价目管理 |
| #133 用户端 | `84bbf98fd2b4f3d50e8bf7faf45a8a7ab2acc218` | 统一显示研时点数消耗、截断恢复锁修复；CI 后端通过 |
| #137 混合回归 | `93f054cbccaddbbc73e1934dd6730f747b21ef2c` | Codex 1 迁移 12 项跨模块旧回归，保留历史所有权、用量查询、导入、撤销与中断覆盖 |
| #134 本卡 | `02ee6f899543773562b55216a15098aa4dbfaeae` | 路由冲突修复与三轮验收记录 |
| 组合验证树 | `e57e87a78268ad3b55b2279bea32e734a6d55dcf`（本地） | main + #131 `a5d46889` + #137 `93f054cb` + #133 `84bbf98f` + #132 `15d5ccd5` + #134 `02ee6f89`，未推送 |

### 四方组合回归结果

- AI 定向：**70 passed**，7 warnings，119.00s，退出 0。覆盖隔离钱包报价/预占/结算/释放、截断收据、供应商失败原因、免费额度与预算、管理员价目、SSE 生命周期、取消、多模态与协议。
- 后端全量：`pytest app/tests -q --tb=short`，**434 passed / 0 failed / 0 errors**，19 warnings，894.12s，**退出 0**。日志 SHA-256 `88DEBAA34EDA85E91333C660ED4A2ACA109F3E5DB95F7E44909E9AE6F15CEBE2`。此前两轮的 12 项跨模块失败全部由 #137 关闭。
- 前端全量：`npx vitest run --maxWorkers=2`，**123 个文件通过 / 1 跳过；650 项通过 / 1 跳过**，500.50s，**退出 0**。唯一跳过项为需外部 Gateway 浏览器环境的 `ai-admin-browser.test.js`。
- 迁移头唯一：`alembic heads` 输出 `13a53aea731b (head)`，无分叉。
- 本次组合仍为本地合成环境（SQLite + 合成供应商 + 授权替身），不代表真实供应商账单、PostgreSQL 并发或生产部署验收。

### #137 的范围与审查结论

- 变更仅限 9 个测试文件与 1 个新夹具 `ai_history_fixtures.py`，全部在其队列 `write_paths` 内；未修改网关、计量、模型、迁移或业务实现。
- 迁移方式：删除个人密钥写入与 BYOK 供应商 mock，历史记录通过 ORM 直接构造；生成路径统一断言 `409 / 40920`；用量查询、额度展示、导入确认、撤销与中断不可导入等断言均保留。逐项核对 `test_p5_billing`、`test_beta_end_to_end`、`test_student_workflows` 的差异，未发现通过删除断言换取通过的情况。
- 该 PR 基于 #131，`mergeStateStatus=CLEAN`；合并窗口必须同时纳入 #131、#137 与 #134 的 `test_ai.py` 迁移，三方测试迁移互不覆盖。

### 本轮复现命令与退出码

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| 组合树 AI 定向（wallet/gateway/stream/multimodal/protocol） | 70 passed, 7 warnings in 119.00s | 0 |
| 组合树 `pytest app/tests -q --tb=short` | 434 passed, 19 warnings in 894.12s | 0 |
| 组合树 `npx vitest run --maxWorkers=2` | 123 passed / 1 skipped files；650 passed / 1 skipped in 500.50s | 0 |
| 组合树 `python -m alembic heads` | `13a53aea731b (head)` | 0 |

### 剩余阻断与负责人

| 阻断 | 状态 | 负责人 |
|---|---|---|
| #131、#137、#133、#134 的独立审查均未开始 | OPEN | 各卡 reviewer |
| 四个 PR 均为草稿，合并顺序待总控确认 | OPEN | 总控 |
| 真实供应商账单金额、生产钱包并发与 PostgreSQL 压测 | BLOCKED | codex-1 |
| 中文 OCR、PyMuPDF 部署依赖、语音授权、Brave 配置 | BLOCKED | codex-1 + 总控 |

## 2026-12-07 接续验收（第五轮：后端收尾分支与前后端联调）

所有者授权接管全部后端收尾（前端界面不在本轮范围）。本轮**未修改任何产品代码**：后端全量与联调均未发现需要修复的后端缺陷，新增内容仅为本节与 `integration/` 目录下两个联调脚本。

### 分支与执行环境

- 收尾分支 `fix/ai-backend-closure-20261207`，本轮验证时的头为 `dba9dcd`。合并链：#141 `386b2c89` → #138 `0bd85830` → #139 `481716a1` → 统一前端 `feat/ai-ui-unified-20261207` `d079b6fe`；相对 main `5035e8b4` 共 91 个提交。
- 用 `git merge-base --is-ancestor <sha> HEAD` 逐一确认，分支已包含 #131 `c1873a87`、#132 `15d5ccd5`、#133 `7a2470ab`、#134 `851ec950`、#137 `93f054cb`、#138、#139、#141 与统一前端。
- 执行环境为云主机（本地电脑离线后迁移，收尾分支在云主机按同一合并链重建）：Python 3.12.11、Node 22.23.4；后端依赖按 `requirements.lock` 安装（FastAPI 0.159.1、PyMuPDF 1.28.2），前端依赖 `npm ci` 安装 110 个包。

### 本轮命令、真实输出与退出码

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| `pytest app/tests -q --tb=short`（server/） | 451 passed, 19 warnings in 685.63s | 0 |
| `npx vitest run --maxWorkers=2`（web/） | 124 个文件通过 / 1 跳过；692 passed / 1 skipped in 655.68s | 0 |
| `npm run build`（web/） | built in 4.76s | 0 |
| `python docs/ai-sprint/20261207/codex4/integration/check.py` | 联调 60/60 通过 | 0 |

日志 SHA-256 前 16 位：后端全量 `BEF22443223E1FA0`，前端全量 `3FCF4309BAE00BE4`，前端构建 `92C82C4B1B6548AB`，联调 `39F409BF73BC6105`。日志保存在执行机的 `evidence/` 目录，未入库。

后端用例数由上一轮组合的 434 增至 451，来自 #138 与 #139 新增用例；前端由 650 增至 692，来自统一前端新增用例。

### 前后端联调方法与证据标注

- `integration/harness.py` 启动后端（127.0.0.1:8000），`npx vite --host 127.0.0.1 --port 27341 --strictPort` 启动前端，`integration/check.py` 的全部业务请求都经 Vite 代理发出，与浏览器同源路径一致。
- **证据标注：合成上游，非真实供应商验收。** 启动脚本只在最底层替换网络出口 `ai_providers.request_json`，路由、授权、计量、钱包、SSE 传输均为真实产品代码；40920 门禁未被放开。真实供应商出站为 0。
- 隔离验收模型按配置的 `AI_ISOLATED_WALLET_MODEL_ID` 直接落库（与隔离钱包测试夹具做法一致），因为该 id 在注册接口中随机生成，无法通过接口指定。其余步骤全部走真实接口。
- 合成上游调用记录共 6 次：`GET /models` 1 次、`POST /chat/completions` 5 次，均为合成替换，不是真实出站。

### 联调结果（60/60）

| 链路 | 结果 |
|---|---|
| 接口契约 | 前端 `web/src/api` 引用的 33 个 AI 接口路径全部存在于后端路由表 |
| 40920 门禁 | 旧版 `/ai/chat/stream` 返回 409 / 40920；普通入口写入本人密钥返回 403 / 40321；未授权模型被拒；拦截期间上游出站 0 → 0 |
| #138 连接检查 | `POST /admin/ai/connections/{id}/test` 返回 `status=reachable`、`catalog_count=2`；连接列表不回显密钥 |
| #139 探测指标 | 默认未配置探测日限额时返回 429 / 42921；探测成功后 `/admin/ai/overview` 的 `probe_metrics` 为 `requests=1`、`by_status.succeeded=1` |
| 上架规则 | 未通过文本探测前上架返回 409 / 40921；探测通过后上架成功 |
| 报价与钱包流 | 报价成功；额度为 0 时运行返回 402 / 40220 且不出站；发放 800 单位后 `/ai/runs` 经代理返回 `status → delta → done`，首帧 0.072s |
| 计量 | 收据 `debited_units=18`（输入 12 + 输出 6），钱包 800 → 782，与策略 `input_units=1, output_units=1` 一致 |
| 幂等 | 同一 `Idempotency-Key` 重放返回同一 `run_id`，钱包保持 782 |
| 取消闭环 | 上游延迟 5 秒、流保持打开时取消成功；第二次取消返回同一终态；流以 `state=canceled` 收尾；等待迟到返回后钱包仍为 782、`reserved=0`；收据 `debited_units=0`；管理员对账可查 |
| 取消后续聊 | 在同一会话立即继续对话返回 200 |
| 免费额度 | 未配置策略时返回 409 / 40925；配置平台、连接、模型、用户四级策略后运行成功，钱包保持不变，管理端 `requests=1` |
| 权限 | 普通成员访问管理接口返回 403 |

### 联调中核实为设计行为的项（均非缺陷）

| 现象 | 结论 | 依据 |
|---|---|---|
| `/ai/messages/{id}/cancel` 在 `ai.py` 与 `ai_admin.py` 各有定义 | 不冲突 | 钱包取消路由仅在隔离钱包就绪时注册且排在前面；旧版生成入口被 `require_user_settlement` 无条件拦截（409 / 40920），真实部署中的运行均为钱包运行 |
| 使用不可解析的合成域名创建连接被拒 | 防内网访问校验按真实 DNS 执行 | 返回 400 / 40021「供应商地址必须是公网 HTTPS API 地址」；联调改用文档保留域名 `example.com`，仅做 DNS 校验 |
| 探测返回 429 | 探测会产生真实费用，默认关闭 | 需同时配置 `AI_PROBE_DAILY_LIMIT`、`AI_PROBE_DAILY_BUDGET_MINOR`、`AI_PROBE_CURRENCY` |

### 遗留项与负责人

| 事项 | 状态 | 负责人 |
|---|---|---|
| 成员端 `GET /ai/usage` 的 `requests/remaining` 沿用旧版每日计数，不反映隔离钱包与免费运行；免费用量目前只在管理端 `free-ai/usage` 可见。服务端限额拦截正确，无资损风险，是否调整成员端口径需产品确认 | OPEN | 产品 + Gemini |
| `web/public/previews/ai-neural.html` 已提交版本相对其源文件过期（`npm run build` 的前置步骤会重新生成，不影响构建产物） | OPEN | Gemini |
| 队列状态未同步：#134 的 `candidate_sha` 仍为 `b3092d57…`（实际头 `851ec950`）；`4C-ID-026` 已由 PR #125 合并但队列仍为 `assigned` | OPEN | 总控 |
| #131、#132、#133、#134、#137 的独立审查均未开始；最终合并顺序待确认 | OPEN | 各卡 reviewer + 总控 |
| PyMuPDF 与中文 OCR 的镜像依赖 | 已解除 | `pymupdf==1.28.2` 已入 `requirements.lock`；`Dockerfile.api` 已含 `tesseract-ocr-chi-sim`，阿里云编排使用同一镜像。未做生产部署验证 |
| 生产钱包并发与 PostgreSQL 压测、语音授权模型、Brave Key | BLOCKED | codex-1 + 总控 |
| 三家真实供应商出站验收 | 已完成，见第六轮；三家账单金额未返回，未对账 | codex-1 |

## 2026-12-07 接续验收（第六轮：三家真实供应商出站验收）

所有者提供腾讯云 MaaS、天翼云 TeleAI、678API 三家的服务地址与密钥，要求自行测试并完成后续工作。本轮为**真实出站**：经研时后端发出的请求不经过任何替换，直接到达三家供应商并产生真实用量。本轮**未修改任何产品代码**，新增内容为本节与 `integration/` 目录下三个真实供应商脚本。

### 密钥保管与证据标注

- 三组密钥只保存在执行机仓库之外的私有文件中（目录权限 700、文件 600），脚本通过环境变量 `YANSHI_SUPPLIERS_FILE` 读取。密钥不写入提交、文档、日志与回复；入库前已逐一比对，三个脚本与本节均不含密钥。
- 以下结果均为真实出站。非真实的部分只有三处：隔离验收模型由联调专用接口 `POST /__harness/seed-model` 直接落库（隔离钱包只接受指定的模型 id，而模型 id 在登记时随机生成，无法经管理接口指定）；管理员与成员为本地测试账号；模型的供应商费率为测试用名义值（输入 100、输出 200 美元每百万 token），不是三家的真实价格。
- 钱包扣减的是隔离策略下的合成单位（`input_units=1, output_units=1`），与供应商的实际账单金额无关。三家账单金额均未返回。
- 本轮对话请求合计约 55 次，单次输出不超过 256 token，另有一次 1024 token 的对照测试。

### 方法

| 脚本 | 作用 |
|---|---|
| `integration/real_smoke.py` | 直连三家：读取模型列表，并各发起最少量的对话请求 |
| `integration/real_harness.py` | 启动研时后端（`127.0.0.1:8000`，不替换出站），每家使用独立数据库；探测日限额设为 20 次、10 美元 |
| `integration/real_gateway_check.py` | 经研时后端的 13 项检查：创建连接、连接列表不回显密钥、#138 连接检查、供应商模型列表、#139 文本探测、#139 概览指标、成员目录、报价、真实流式运行、回复非空、收据、钱包扣减、发现模型 |

说明三点：

- 发现模型放在流程最后验证。它会把供应商的全部模型登记为草稿；若先执行，验收模型会因模型名已被占用而无法落库。这是脚本最初的操作顺序问题，产品行为正确：发现接口对已登记的模型是复用，不产生重复记录。
- 所有者同时给出不带 `/v1` 的 `https://www.678api.ai`。研时在服务地址后拼接 `/models` 与 `/chat/completions`，因此连接地址须使用带 `/v1` 的形式。
- 腾讯云与天翼云的运行消息为 30 字节的「请用一句话介绍你自己」；678 使用 78 字节的消息（原因见下文「678 会额外注入输入 token」）。

### 结果

| 供应商 | 服务地址 | 模型数 | 通过 | 运行使用的模型 | 真实运行 | 收据（token 与扣减） | 钱包 | 退出码 |
|---|---|---:|---:|---|---|---|---|---:|
| 腾讯云 MaaS | `https://tokenhub.tencentmaas.com/v1` | 160 | 13/13 | `deepseek-v4.1-flash-1017` | 2128ms，回复非空 | 输入 35、输出 114，扣 149 | 800 → 651 | 0 |
| 天翼云 TeleAI | `https://api-maas.teleai.com.cn/v1` | 2 | 13/13 | `xing-vl2.0` | 3665ms，回复非空 | 输入 39、输出 35，扣 74 | 800 → 726 | 0 |
| 678API | `https://www.678api.ai/v1` | 41 | 13/13 | `glm-5.3` | 3421ms，回复非空 | 输入 175、输出 58，扣 233 | 800 → 567 | 0 |

- 三次运行的流式事件均为 `status → delta → done`，首帧 0.07–0.08 秒。
- #138 连接检查分别耗时 804ms、212ms、850ms，`status` 均为 `reachable`。
- 扣减均等于输入与输出 token 数之和，运行后预占为 0。
- 发现模型登记的数量与供应商模型列表一致（160、2、41），且包含已登记的验收模型。
- 直连冒烟三家均通过（退出码 0）：模型列表分别为 HTTP 200 / 998ms / 160 个、200 / 162ms / 2 个、200 / 1399ms / 41 个。

### 首次运行未通过的记录

三家都不是一次通过，以下是全部未通过的记录。这些运行由脚本移入仓库前的版本产生，流程与判定条件相同，只是当时还没有「失败运行不扣额度」这一项显式检查；不扣费的结论来自收据的 `debited_units=0` 与钱包余额 800。

| 供应商 | 通过 | 现象 | 原因 | 研时的处理 |
|---|---:|---|---|---|
| 腾讯云 | 9/12 | 运行以 `provider_failed` 结束 | 推理型模型 `glm-5.4` 在 256 输出额度下正文为空 | 扣减 0，钱包 800 |
| 天翼云 | 9/12 | 运行在 12.1 秒以 `provider_timeout` 结束 | 上游一次偶发慢响应；随后连续 6 次直接调用均为 1.9–2.6 秒 | 扣减 0，钱包 800 |
| 678API | 3/6 | 读取模型列表返回 HTTP 503 | 中转服务暂时不可用；此前经研时的连接检查已通过并识别 41 个模型 | 未产生运行 |
| 678API | 9/12 | 运行以 `usage_unverified` 结束 | 中转层对 30 字节的消息报告输入 164 token，超过报价输入上限 158 | 扣减 0，钱包 800 |
| 678API | 9/12 | 运行以 `provider_timeout` 结束 | 258 字节的消息直接调用耗时 7.5 秒，已接近 12 秒上限 | 扣减 0，钱包 800 |

### 需要所有者或产品确认的事项

本轮未对以下任何一项修改产品代码。

| 事项 | 依据 | 影响 |
|---|---|---|
| 推理型模型无法在钱包对话中使用 | 隔离策略固定 `max_output=256`。腾讯云 `glm-5.4`、`glm-5.3`、`glm-5.2`、`hy4-flash` 与天翼云 `xing4.1-preview` 的输出额度全部被推理占用：`finish_reason=length`、正文为空。腾讯云 `glm-5.4` 把额度提高到 1024 后正文仍为空 | 研时判为失败且不扣费，无资损；但这些模型上架后用户始终得不到回复。另外，`glm-5.4` 的文本探测可以通过，说明**探测通过不代表可运行** |
| 固定 12 秒上游超时 | 慢响应的供应商或中转在生成长回答时会超时（天翼云 1 次、678 共 3 次） | 超时判为失败且不扣费；是否放宽或改为可配置需决定 |
| 678 响应中的模型标识与请求不一致 | 请求 `glm-5.3`、`glm-5.4`，响应的 `model` 均为 `gpt-6.2-sol`；腾讯云与天翼云的响应与请求一致 | 研时当时不读取该字段，无法确认实际提供服务的模型。**第七轮起记录该字段**：标识不一致时照常使用，收据记录上游给出的模型，见第七轮 |
| 678 会额外注入输入 token | 30 字节的消息报告 164 个输入 token，258 字节的消息报告 216 个 | 研时按「消息字节数 + 128」报价，短消息在 678 上必然超出上限而失败，只有消息较长时可用 |
| 隔离验收模型只能直接落库 | 模型 id 随机生成，隔离钱包只接受指定的 id | 只影响验收方式，不影响用户 |

### 复现命令与退出码

每家供应商单独启动一次后端，等待 `http://127.0.0.1:8000/health` 返回 200 后执行检查，结束后停止后端。

```bash
D=docs/ai-sprint/20261207/codex4/integration
export YANSHI_SUPPLIERS_FILE=<仓库之外的私有配置文件>
python $D/real_smoke.py
YANSHI_REAL_TAG=tencent python $D/real_harness.py &
YANSHI_REAL_PREFER='^deepseek-v4\.1-flash-1017$' SUPPLIER=tencent python $D/real_gateway_check.py
YANSHI_REAL_TAG=teleai python $D/real_harness.py &
SUPPLIER=teleai python $D/real_gateway_check.py
YANSHI_REAL_TAG=678 python $D/real_harness.py &
YANSHI_REAL_PROMPT='我正在准备考研，请用两句话说明做历年真题为什么重要。' SUPPLIER=678 python $D/real_gateway_check.py
```

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| `python $D/real_smoke.py` | 三家直连均 PASS | 0 |
| `SUPPLIER=tencent python $D/real_gateway_check.py` | 腾讯云 MaaS 汇总：13/13 通过 | 0 |
| `SUPPLIER=teleai python $D/real_gateway_check.py` | 天翼云 TeleAI 汇总：13/13 通过 | 0 |
| `SUPPLIER=678 python $D/real_gateway_check.py` | 678API 汇总：13/13 通过 | 0 |

日志 SHA-256 前 16 位：冒烟 `A8FF5880D4C5A6E1`，腾讯云 `69B5834DF1FE1F35`，天翼云 `31CC218A2A6E782E`，678 `C5DB9F52F86BBD60`。未通过的记录：腾讯云 `glm-5.4` `01E0E00DE97918E7`，天翼云超时 `9AEE03D5D9B3951C`，678 的 503 `BFC9078D81E8FFA7`、短消息 `0BE75FB739CDC990`、超时 `AA56ABE288492FD2`。日志与数据库保存在执行机的 `evidence/` 目录，未入库；数据库中保存了连接凭据。

## 2026-12-07 接续验收（第七轮：记录上游返回的模型标识）

所有者要求处理「678 响应中的模型标识与请求不一致」。这个不一致由 678 返回，研时无法改变供应商的返回内容。研时此前不读取这一字段，无法知道实际提供服务的模型。

本轮的最终行为由所有者确定：**标识不一致时照常使用，不拒绝；研时记录上游在回复中给出的模型标识。** 本轮曾提交「不一致即拒绝探测与运行」的版本（`e8b4679`），所有者否决后由本版本取代。本轮修改 6 个产品代码文件并新增 1 个迁移脚本，均为后端，不涉及界面。

### 改动

| 文件 | 改动 |
|---|---|
| `server/app/models/ai.py` | `ai_wallet_runs` 与 `ai_platform_attempts` 增加 `served_model` 列 |
| `server/alembic/versions/a1c7e3f5b9d2_ai_served_model.py` | 新增迁移，为两张表增加该列，可回滚 |
| `server/app/services/ai_providers.py` | `complete_text` 与 `probe` 返回上游在回复中给出的 `model`；保留 `_model_matches`，仅在不一致时写一条警告日志 |
| `server/app/services/ai_capability_probe.py` | 探测结果写入 `attempt.served_model` |
| `server/app/services/ai_wallet.py` | 运行记录写入 `served_model`；收据与对话历史中的助手消息带上该字段；删除 `provider_mismatch` 终态及其文案 |
| `server/app/services/ai_wallet_stream.py` | 删除 `upstream_model_mismatch` 的失败映射 |
| `server/app/services/ai_usage.py` | 用量视图增加 `served_model` |

### 行为

| 上游在回复中给出的标识 | 研时的处理 |
|---|---|
| 与请求一致，或是请求的模型加日期后缀 | 照常使用，记录该标识 |
| 另一个模型 | 照常使用、照常扣额度；记录该标识，并写一条警告日志 |
| 未给出标识，或标识不是字符串、包含密钥 | 照常使用，不记录 |

- 用户对话：收据的 `served_model` 与对话历史中助手消息的 `served_model` 给出实际回答的模型。
- 能力探测：`attempt.served_model` 给出探测时回答的模型。标识不一致不再影响模型能否上架。
- 前端尚未展示该字段，接口已提供。

### 678 各模型的标识情况

直接向 678 逐个发送最小请求（输出上限 16 token）所得。所有者的两把密钥现象相同，结论是这个现象与密钥无关。

| 密钥 | 模型总数 | 对话类 | 标识一致 | 带日期版本 | 返回另一个标识 | 请求失败 | 非对话类 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 旧密钥 | 41 | 35 | 13 | 2 | 9 | 11 | 6 |
| 新密钥 | 33 | 27 | 11 | 1 | 8 | 7 | 6 |

返回另一个标识的例子：请求 `glm-5.3`、`glm-5.4`、`deepseek-v4-pro`，返回 `gpt-6.2-sol`；请求 `kimi-k3`、`kimi-k3.1-pro`，返回 `gpt-6.2-astra`；请求 `qwen4-max`，返回 `sn-qwen4-max`；请求 `glm-5.3-flash`，返回 `z-ai/glm-5.3-flash`；请求 `deepseek-v4-flash`，返回 `deepseek-v4.1-flash-1017`。

- 顶替的模型会随时间变化：同一个 `glm-5.3` 先后返回过 `gpt-6.2-sol` 与 `gpt-6.1-sol`。
- 标识是 678 给出的标注。标注背后的真实模型，外部无法验证。
- 第六轮中 678 的 13/13 使用的正是 `glm-5.3`，回复上的标识为 `gpt-6.x-sol`。
- 腾讯云与天翼云的回复标识与请求一致，或只带日期后缀。

### 测试与回归

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| `pytest app/tests/test_migration_consistency.py app/tests/test_ai_model_identity.py -q`（server/） | 22 passed | 0 |
| `pytest app/tests/test_ai_platform_gateway.py app/tests/test_ai_isolated_wallet.py -k "names_without_refusing or sanitized_provider_failure" -q` | 8 passed, 49 deselected | 0 |
| `pytest app/tests -q --tb=short`（server/） | 476 passed, 19 warnings in 625.82s | 0 |
| `python docs/ai-sprint/20261207/codex4/integration/check.py` | 联调 60/60 通过 | 0 |

用例的变化：

- 钱包流的端到端用例改为：标识不一致的回复正常送达并扣额度，收据与对话历史记录上游给出的标识；重放返回同一收据；带日期后缀的回复同样记录。
- 探测用例改为：两种协议下，带日期后缀、同系列型号与另一个模型的回复都通过探测，记录标识，并且可以上架。

### 真实供应商复验

| 供应商 | 通过 | 请求的模型 | 回复上的标识 | 收据（token 与扣减） | 退出码 |
|---|---:|---|---|---|---:|
| 腾讯云 MaaS | 14/14 | `deepseek-v4.1-flash-1017` | `deepseek-v4.1-flash-1017` | — | 0 |
| 天翼云 TeleAI | 14/14 | `xing-vl2.0` | `xing-vl2.0` | — | 0 |
| 678API | 14/14 | `glm-5.3` | `gpt-6.2-sol` | 输入 175、输出 64，扣 239 | 0 |

678 上请求 `glm-5.3` 的这次运行正常完成并扣减额度，收据记录的模型为 `gpt-6.2-sol`。真实检查由 13 项增至 14 项，新增的一项确认收据记录了上游返回的模型。

### 部署须知

- 新增的 `served_model` 列依赖迁移 `a1c7e3f5b9d2`，部署时需要执行 `alembic upgrade head`。迁移后只有一个头。

### 复现命令与退出码

```bash
cd server
.venv312/bin/python -m pytest app/tests/test_ai_model_identity.py -q
.venv312/bin/python -m pytest app/tests -q --tb=short
```

真实供应商的复验命令与第六轮相同。日志 SHA-256 前 16 位：后端全量 `8A6FEC3D056A038B`，合成联调 `9C35E7D5AF8E3EC7`，腾讯云 `A80EC6A7E8771FF1`，天翼云 `4E418CC903E2E03E`，678 `6F0DA66CA163465B`。日志保存在执行机的 `evidence/` 目录，未入库。

## 2026-12-07 接续验收（第八轮：用户自选已开放的模型，正式环境开放对话）

所有者要求：后台接入供应商并拉取模型后，由所有者决定开放哪些模型；开放的用户才能使用，未开放的不能使用；不同模型不按同一套标准扣额度，价格由后台管理员设定。所有者同时确认正式环境也开放对话。

### 要求与现状

| 所有者的要求 | 研时原有的能力 | 本轮改动 |
|---|---|---|
| 决定开放或关闭哪些模型 | 已有。后台可将模型「发布」或「下架」；访问范围可选所有用户，或按用户逐一授权 | 无 |
| 用户在开放的模型中自选 | 界面已有模型选择按钮。但后端把对话限定为配置文件指定的一个模型，其余模型即使已发布并授权，用户选择后也会被拒绝（HTTP 403 / `40321`「该模型未加入隔离验收」） | 去掉这一限定 |
| 每个模型单独定价 | 已有。后台可为每个模型设置每百万输入、输出 token 各扣多少额度，价格草稿发布后生效。未单独定价的模型按默认标准扣额度：输入、输出各 1 个额度每 token | 无 |

### 改动

| 文件 | 改动 |
|---|---|
| `server/app/config.py` | 对话计量开关不再限定 `environment=test`，也不再要求配置指定模型；`ai_isolated_wallet_model_id` 改为可选，作为用户目录的默认模型 |
| `server/app/services/ai_gateway.py` | 用户目录列出全部已发布且授权给该用户的文本模型。默认模型依次取：后台设置的默认模型、配置文件指定的模型、目录中的第一个模型 |
| `server/app/services/ai_wallet.py` | 去掉「模型必须等于配置文件指定的模型」的检查；保留「模型已发布且已授权给该用户」的检查 |

本轮修改 3 个产品代码文件，均为后端。界面不需要改动：模型选择按钮在对话模式下原本就会显示，目录中有几个模型就列出几个。

### 行为

| 情形 | 结果 |
|---|---|
| 对话计量开关关闭 | 报价与运行一律返回 HTTP 409 / `40920`，管理员走普通用户入口结果相同；与环境无关，没有供应商出站 |
| 开关开启，模型已发布并授权 | 用户可以在目录中选择并用于对话；在同一个对话中可以换用另一个已开放的模型 |
| 模型未发布，或未授权给该用户 | 不出现在该用户的目录中；直接指定该模型会被拒绝（HTTP 403 / `40321`） |
| 模型没有文本能力 | 不出现在目录中。对话目前只支持纯文本 |
| 模型已单独定价 | 按该模型发布的价格扣额度 |
| 模型未单独定价 | 按默认标准扣额度：输入、输出各 1 个额度每 token |

### 测试与回归

新增用例 `test_user_chooses_among_open_models_and_each_debits_its_own_price`，覆盖以下行为：

- 用户目录列出全部已发布且授权的文本模型，未发布的模型不出现在目录中。
- 用户分别用单独定价的模型与未定价的模型对话：前者按发布的价格扣额度（每个输入 token 2 个额度，输出不计费），后者按默认标准扣额度。
- 在同一个对话中换用另一个已开放的模型，运行记录对应新的模型。
- 未发布的模型不能使用；「按用户授权」的模型只对被授权的用户可见、可用。
- 管理员在后台设置的默认模型优先于配置文件指定的模型。

原有用例「报价与运行在生产环境保持关闭」与所有者确认的规则相反，改写为「报价与运行在每种环境下都跟随对话计量开关」：开关关闭时返回 HTTP 409 / `40920`，开启后可以取得报价。用例总数由 476 增至 477。

| 命令 | 真实输出 | 退出码 |
|---|---|---:|
| `pytest app/tests/test_ai_isolated_wallet.py app/tests/test_ai_model_identity.py -q`（server/） | 47 passed in 65.60s | 0 |
| `pytest app/tests -q --tb=short`（server/，全部用例） | 477 passed, 19 warnings in 525.68s | 0 |
| `python docs/ai-sprint/20261207/codex4/integration/check.py` | 联调 60/60 通过 | 0 |
| `SUPPLIER=tencent python $D/real_gateway_check.py` | 腾讯云 MaaS 汇总：14/14 通过 | 0 |
| `SUPPLIER=teleai python $D/real_gateway_check.py` | 天翼云 TeleAI 汇总：14/14 通过 | 0 |
| `SUPPLIER=678 python $D/real_gateway_check.py` | 第一次 11/14；重跑 14/14 通过 | 1 / 0 |

678 的第一次检查中有 3 项未通过，来自同一次运行：请求 `glm-5.3` 时 678 返回错误，运行以 `provider_failed` 结束，没有扣额度，钱包余额保持 800。随后直接向 678 发送同一请求 3 次，均返回 HTTP 200；重跑检查为 14/14，真实运行正常完成，收据为输入 175、输出 64 个 token，扣 239，记录的模型为 `gpt-6.2-sol`。未通过的那次日志单独保留。

前端未改动。联调使用合成上游，真实供应商出站为 0。三家真实检查使用的模型与命令和第七轮相同。

### 部署须知

- 正式环境开放对话需要设置 `AI_ISOLATED_WALLET_ENABLED=true`。该开关关闭时对话不可用。
- `AI_ISOLATED_WALLET_MODEL_ID` 可以不填。填写后作为用户目录的默认模型；该模型未发布或未授权时不生效。管理员在后台设置的默认模型优先于它。
- 正式环境还必须设置 `JWT_SECRET` 与独立的 `AI_KEY_ENC_SECRET`（至少 32 字符，用于加密保存供应商密钥），供应商地址必须是公网 HTTPS。这些是原有要求。
- 用户的额度目前只能由管理员在后台发放，没有用户自助充值的入口。
- 未单独定价的模型会按默认标准扣额度。建议在开放每个模型之前，先在后台为它定价并发布价格。
- 部署时需要执行 `alembic upgrade head`，原因见第七轮。

### 复现命令与退出码

```bash
cd server
.venv312/bin/python -m pytest app/tests/test_ai_isolated_wallet.py -q
.venv312/bin/python -m pytest app/tests -q --tb=short
```

真实供应商的复验命令见第六轮。日志 SHA-256 前 16 位：后端全量 `B136E4288C083CF6`（结果记录文件），合成联调 `969D4B454E19EB1E`，腾讯云 `C644D8197E4EB493`，天翼云 `CD0DE086FD201821`，678 通过的一次 `1BFB00A79856DDAD`，678 未通过的一次 `E4F8DEA4C7D0FDC5`。日志保存在执行机的 `evidence/` 目录，未入库。
