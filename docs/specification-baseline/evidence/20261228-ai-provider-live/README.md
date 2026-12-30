# 2026-12-28 真实供应商联调与动态兼容配置

代码父基线：PR #253，`bdf3f24c71a51b906c48cf8d98879141223c6d59`，tree `d750f16f6b194190b4b261adfb02a2c61a3280b5`。Owner 已授权独立分支逐批开发推送；此次使用 Owner 提供的测试凭据、合成输入，未写入凭据、真实账户记录、原始接口日志或生产配置。生产数据库、主分支及部署均未变更。测试日志仅本地去敏摘要，本文不包含密钥、签名资源链接或用户资料。

## 供应商实测

| 供应商 | 目录 | 实际验证 |
|---|---:|---|
| [天翼AI开放平台](https://www.teleai.com.cn/doc/cQo5DXMRNoHECdaPasOv/hjQ3zhABy0YZFlT3o42b) | 5 | 初轮33个检查点（含视频受理、查询、下载和准备检查），27通过；默认探测两个失败已用等价新请求配置与实际原生解析器复验成功。Preview 文本、上下文、60行长答、4958输入Token召回、JSON Schema、工具回传、推理、流式、Responses 通过；A4B 文本/JSON/工具/流式/Responses 通过，但一次 Anthropic 生成偏离指令；Intent 正确抽取30分钟专注意图，单独工具参数一次不符；视觉用合成红图识别成功（标准与专用路径）。视频异步真实完成5.17秒/480P/24fps，下载HTTP400，首/尾帧因公共合成图URL不可达未执行。 |
| [678API](https://www.678api.ai/docs/tokenrouter/manual/token-api-config.html) | 44 | 9项代表性生成检查8通过：DeepSeek 短文及流式长答、GPT-6.2-Sol 流式/JSON/工具、GPT-6.3-Astra 文本、Gemini 视觉、Claude Anthropic 文本。GLM Flash 一次正常HTTP响应却拒绝简单指定回复，未自动重试。额外2次窄流式检查复现末尾choice携带usage的协议问题；已捕获去敏响应、修复解析并离线重放成功。目录不是44款都已推理验证。 |
| [腾讯 TokenHub](https://cloud.tencent.com/document/product/1823/130078) | 174条 | HTTPS GET /v1/models 成功；包含 online、pre-offline、discontinued，不能将目录当全部真实在线/免费。未发生成请求，未知套餐资格。 |

### 费用边界

678用户授权本轮上限50人民币。按该站公开实时价格和最大分组倍率、人民币换算、输入UTF-8字节保守计数、输出上限及安全余量，首轮9次累计预算预留估计34.448元，两个额外极小流式诊断分别额外按6元、5.5元保守预留，合计45.948元；未再发678请求。不等于实际扣款。供应商令牌账单查询不可用，实际金额须由Owner查看后台账单，不将估算当账单。天翼视频费用以供应商实际账单为准；腾讯仅目录。

## 实测发现与实现

1. Text/stream 的32 Token 探测在天翼默认思考时有一次输出33 Token（成功文本但违反预留）、一次耗尽32 Token而无正文。使用官方文档中的 `max_completion_tokens` 且普通文本关闭默认思考，两个模型真实回复分别消耗1/2输出Token，并经研时原生SSE解析器确认。现实现管理员可选请求兼容配置（standard / completion_tokens / completion_tokens_no_thinking），不硬编码任何模型、服务商地址或密钥。Anthropic保留标准模式，明确的推理探测才开启思考。历史连接默认standard；兼容配置变化使已验证模型退回草稿及清理路由，尚未派发的旧连接请求失效。
2. 678实际流末尾一个选择同时携带 finish_reason=stop 和 usage，旧解析器拒绝此合法兼容形状。现允许一次终止choice内用量，仍拒绝未完成阶段的用量、重复用量，仍需 [DONE]、合法结束原因及严格Token结算。实际去敏样本（161输入、5输出）重放准确。
3. 公共地址固定IP的安全连接在当前云沙箱存在DNS失败；实际供应商调用通过环境已有HTTPS代理，未绕过研时生产安全网络保护。真实解析器和请求体在此环境验证，不等于完整网关部署或生产数据库验收。

### 开源参考与边界

[LiteLLM](https://github.com/BerriAI/litellm)、[New API](https://github.com/QuantumNous/new-api)、[Portkey Gateway](https://github.com/Portkey-ai/gateway) 已有统一协议、路由和成本能力。下一阶段优先评估可复用的独立供应商调用层，避免逐厂商重复建设；研时的用户授权、学习领域、原子额度与独立账本仍保留为业务权威。本轮未引入第三方依赖、没有复制其源码；实际引入前需核对当前许可证、供应链安全、权限隔离、部署和失败计费行为。

## 本轮验收

- 新兼容配置、SSE终止用量形状、原生流及旧请求拒绝派发定向后端27项通过。
- 全量前端：829项通过，1项跳过；Vite构建成功。
- SQLite迁移在旧连接记录上验证 upgrade / downgrade / upgrade、默认配置、密文未变、alembic check、完整性/外键检查通过。
- 真实外部provider与原生SSE解析器的请求参数兼容测试及去敏重放通过；云DNS制约下尚未测试固定公网IP生产连接、完整真实数据库网关、上线CI/生产部署。独立审计pending。
