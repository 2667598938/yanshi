# 研时网关模型调用核对

2026-12-28 核对。代码候选 `e3f84f0d76adcd2d321d9b1a0edce403352ef387`。以下结论区分历史真实调用、本机 TLS 合成测试和离线请求转换。没有调用商业服务或读取账号。历史通过不能代表当前权益或线上可用性。

## 哪些路径已有成功记录

| 渠道 | 请求模型 | 协议 | 历史真实通过 | 仍有问题或缺证据 |
|---|---|---|---|---|
| 天翼 | xing4.1-preview | OpenAI 兼容 | 文本、流式、四消息长上下文、固定工具参数 | 显式思考 258 超过 256 |
| 天翼 | xing4.1-preview | Anthropic Messages | 文本、流式、四消息长上下文、工具 | 长上下文与工具各曾有发送前 DNS 失败，后续单独成功 |
| 天翼 | xing4.0-29b-a4b | Anthropic Messages | 文本、流式 | 不从文本推定其他能力 |
| 天翼 | xing-vl2.0 | OpenAI 兼容 | 红图识别 79 输入、2 输出，首次曾有发送前 DNS 失败 | 独立视觉专用接口未据此验证 |
| 天翼 | xing-vl2.0 | Anthropic Messages | 无图片成功记录 | HTTP 400，缺失有效请求 ID 和具体原因 |
| 678 | deepseek-v4.1-flash | OpenAI 兼容 | 普通文本、流式，返回 deepseek-v4.1-flash:1214 | 长上下文返回 deepseek-v4-1-flash-1017，HTTP 200 后被网关拒收 |
| 678 | gpt-6.2-sol | OpenAI 兼容 | 文本、工具 | 未由此验证全部能力 |
| 678 | gemini-4-carbon | OpenAI 兼容 | 红图识别 85 输入、2 输出 | 未由此验证其他能力 |
| 678 | claude-sonnet-5-6 | Anthropic Messages | 文本、流式 | 部分响应缺有效请求 ID |
| 腾讯 | 账号目录 | OpenAI 兼容 | 只读取过目录 | 免费权益、期限、后付费开关未核实，未做生成 |

依据为 [AI-GW-13 历史实测](../20261228-ai-sdk-live-validation/results.json) 与 [AI-GW-14 失败证据](../20261228-ai-provider-failure-evidence/live-results.json)。后者单独提供的请求字段不回填到前者。未测能力保持未知，探测通过不开放普通用户工具、图片或收费。

## 三个失败发生在哪一步

1. **天翼推理在核对输出数量时被截断。** 现有转换对普通聊天使用 `completion_tokens_no_thinking` 时，`chat_template_kwargs.enable_thinking=false`。显式推理为 true。两者都用 `max_completion_tokens=256`。历史返回 258 个总输出，已包含 256 个推理 Token。相同模板的合成响应分别给出 256 和 258，前者通过，后者截断。没有将推理再加一次。天翼手册未解释该次超限。工具生成的 1152 上限问题属于另一条 Anthropic 推理模板，与这次 OpenAI 兼容 258/256 独立。
2. **天翼图片在 HTTP 阶段失败。** 同一 xing-vl2.0，历史成功请求用 `/v1/chat/completions`，失败请求用 `/v1/messages`。后者的合成 400 仅复验路径、错误归类和禁止重发。文档未证实该协议的图片支持。历史失败原因仍待回执，不自动换路或改用独立视觉端点。
3. **678 的长上下文在研时本地核对模型名时被拒收。** 本机 TLS 对照中两次都请求 deepseek-v4.1-flash，消息、正确的合成标记、状态码和用量相同。仅改变返回模型名。带 :1214 的快照通过，另一标识返回 upstream_model_mismatch。这个实验确定了拒收条件，未证明真实上游如何路由，也未证明两个标识或其计费相同。仍需渠道、时间段及计费模型的正式映射。

## 配置如何对照

678 的 [Trae 配置手册](https://www.678api.ai/docs/tokenrouter/manual/trae.html) 于 10:34 UTC 读取，页面 SHA-256 为 `4f2bceb9fecb51a3e378d1134cbfbb7adb05ecffb781e75603e92732d496640f`。手册允许两种协议。比较时以最终路径为准。

| 协议 | Trae 手册所填地址 | 研时应填 API 前缀 | 两边的目标路径 |
|---|---|---|---|
| OpenAI Chat Completions | https://www.678api.ai/v1 | https://www.678api.ai/v1 | /v1/chat/completions |
| Anthropic Messages | https://www.678api.ai | https://www.678api.ai/v1 | /v1/messages |

Trae 的 Messages 配置追加 /v1/messages，研时只追加 /messages。不能直接照搬前缀。这个差别不能解释已得到 HTTP 200 的 678 错配。没有收到其他客户端的逐次请求配置，不能推断它们实际采用的协议、请求上限、开关或模型核对方式。

## 本轮复现范围

[离线抓取脚本](capture_models.py) 只允许合成主机，替换发送函数并阻断 DNS 与套接字连接。按历史 18 条通过记录及三条后续诊断选择输入，使用当前 SDK 生成 [21 组路径与参数](models.json)。表中历史字段来自原分册，offline_profile 和参数来自本轮转换。天翼 xing4.1-preview 的 OpenAI 兼容检查选用已记录的关闭普通思考配置，其余用标准配置，任务上限统一设 256。视觉、工具模板分别实际为 32、96。没有推定历史原始请求体、返回正文或金额。

运行说明见[同册验证记录](README.md)。成本仍需逐笔账单、请求 ID、金额、币种和计费模型，预留和本机模拟均不能用于实付。
