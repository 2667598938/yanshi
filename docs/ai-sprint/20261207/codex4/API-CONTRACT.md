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

- `/ai/runs`、`/ai/quotes`、`/ai/catalog`、`/ai/wallet` 现由 #131 网关路由提供；本卡只保留旧聊天入口的 40920 门禁。隔离钱包仅在 `environment=test`、`ai_isolated_wallet_enabled=true` 且配置单模型时可用；生产 `BILLING_READY=False`，普通用户继续 40920。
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
