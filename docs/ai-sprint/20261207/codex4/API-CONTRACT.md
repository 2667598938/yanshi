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
