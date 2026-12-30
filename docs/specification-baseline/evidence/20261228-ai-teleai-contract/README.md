# AI-GW-16 · 天翼推理和视觉合同

直接父 #264 的 fb960cd92d69e01b50238b9cf644d03140fd5fab。规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。上一批本机镜像在临时挂载信任证书后已构建完成，使用 --network none 在独立容器中验证 native 通过，原构建证书失败与版本审计阻塞均保留。

## 1. 推理

三篇公开官方资料已重新读取，见 [URL、时间及页面摘要](official.json)。[Chat Completions 文档](https://www.teleai.com.cn/doc/cQo5DXMRNoHECdaPasOv/hjQ3zhABy0YZFlT3o42b) 3.1、3.2 规定 max_completion_tokens 含推理，优先于旧 max_tokens。completion_tokens_details.reasoning_tokens 已计入 completion_tokens。Xing4.1-Preview 的 text_tokens 也可能等于含推理的总输出，不相加、不作正文差额。

[前批真实证据](../20261228-ai-provider-failure-evidence/live-results.json) 记录 xing4.1-preview 输入 30、输出 258、推理 256、上限 256。此次没有向供应商发生成请求。[适配器输出及合成回放](offline.json) 在实际 transport 入口截取三种配置的 POST /chat/completions 与请求体。均用 max_completion_tokens=256，各一次，无旧 max_tokens；普通文本关闭思考的配置对显式推理传 enable_thinking=true。合成 stop、正文和历史计数组合仍判 truncated，不构造历史原始报文。命令在 server 目录执行：

```sh
PYTHONPATH=. python ../docs/specification-baseline/evidence/20261228-ai-teleai-contract/verify_contract.py
python -m pytest -q app/tests/test_ai_{protocol_contract,provider_failure_evidence,provider_verifier,litellm,platform_gateway}.py
```

总量缺失、分项大于总数、布尔计数、显式算术矛盾、未完成及内容过滤均不能授予推理能力。JSON 与 SSE 拒绝混合错误体、success=false、REQUEST_REJECTED 和 InvalidParameter。非 200 沿用受限诊断，400 平铺只取固定词，不泄露自由正文。保留旧端省略结束字段的兼容，显式 null 不作成功。

## 2. 视觉

- [Xing-VL2.0 文档](https://www.teleai.com.cn/doc/V8kLnfmnH1DhV1X4lhpK/vo495VKWgXyTR4WoeD5q) 列出专用 POST https://api-maas.teleai.com.cn/aipaas/mllm/v1/telemm30b/completions 。支持 text、image_url 与内嵌数据。没有自动改投该路径。
- [此前通过的 OpenAI 兼容检查](../20261228-ai-sdk-live-validation/README.md) 使用 xing-vl2.0，79/2。本地 TLS 验证 /v1/chat/completions，检查实际 PNG 数据、32×32 红图、响应内容。
- [Anthropic 兼容页](https://www.teleai.com.cn/doc/AKxJsPoX7N11msPFN7UM/R5HZSEjwFqL7M0XismLR) 的 /v1/messages 正文只列文本模型及 text、tool_use、tool_result 等。页面导航提到视觉模型，不能证明该协议有图片能力。此前 HTTP 400 原因未明，历史失败保留。仅用本地 TLS 夹具模拟独立失败，不重试、不换路由。未重测任何真实生成，实际账单未知。

## 3. 实测和回退

父头任务快照 1945 成功。首批回归 8 失败、7 通过，初修后分组 101 通过。独立审查补充结束态反例，11 失败、4 通过。修复后上述五文件 122 通过、7 警告，重放两次输出逐字一致。Ruff 和格式检查通过。各组重叠，不累计。无数据迁移和新计费逻辑。回退前停用受影响探测，以免旧版错误授予能力。
