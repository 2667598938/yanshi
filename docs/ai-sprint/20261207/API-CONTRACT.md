# 研时 AI Gateway 首批接口合同

基线 `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935`。路由以下省略 `/api/v1`。成功使用既有 `{code: 0, data: …}` 信封，错误使用既有 API 错误信封。管理路由采用仓库现有管理员认证；目录采用普通会话认证。时间为 UTC，模型 ID 为平台生成的稳定 UUID 字符串。

| 方法与路径 | 请求 | `data` |
|---|---|---|
| GET `/ai/catalog` | 当前用户会话 | `{models, default_model_id, fallback_model_id, chat_available, blocked_code}`；模型项 `{id, name, capabilities}` |
| GET `/admin/ai/overview` | 管理员会话 | `{connections, models, routing, billing_ready}`；两个计数为整数 |
| GET `/admin/ai/connections` | 管理员会话 | `{items}` |
| POST `/admin/ai/connections` | `{name, protocol, base_url, api_key, enabled?}` | 连接对象 |
| PATCH `/admin/ai/connections/{id}` | `{name?, protocol?, base_url?, enabled?, api_key?}` | 连接对象；更换出站目标或协议时须提交对应凭据 |
| POST `/admin/ai/connections/{id}/rotate` | `{api_key}` | 连接对象 |
| POST `/admin/ai/connections/{id}/discover` | 无请求体 | `{items}`；创建草稿，重复发现保留平台 ID 和人工配置 |
| GET `/admin/ai/models` | 管理员会话 | `{items}` |
| POST `/admin/ai/models` | `{connection_id, provider_model_id, name, capabilities?}` | 模型对象 |
| PATCH `/admin/ai/models/{id}` | `{name?, capabilities?, status?, access?}` | 模型对象 |
| PUT `/admin/ai/models/{id}/grants/{user_id}` | `{allowed}` | `{allowed}` |
| POST `/admin/ai/models/{id}/probe` | `{capability}` | 调用观测对象；固定合成输入，由管理员主动触发 |
| PUT `/admin/ai/routing` | `{default_model_id, fallback_model_id}`；字段可为 `null` | 路由对象 |
| GET `/admin/ai/usage` | `model_id?`、`limit?`、`before_id?` | `{items, next_before_id}`，每项为调用观测 |
| GET `/admin/ai/logs` | `model_id?`、`limit?`、`before_id?` | `{items, next_before_id}`，每项为脱敏调用观测 |
| GET `/admin/ai/audit` | `limit?`、`before_id?` | `{items, next_before_id}`，每项为配置变更审计 |

连接含 `id, name, protocol, base_url, enabled, key_configured`。首发 `openai_compatible` 和 `anthropic`，配置的 URL 为 API 前缀（通常以 `/v1` 结尾），仅允许 HTTPS 公网主机。供应商 Key 仅出现在管理写操作。模型含 `id, connection_id, provider_model_id, name, capabilities, verified_capabilities, status, access`。能力取值 `text`、`vision`、`tools`、`reasoning`。状态 `draft`、`published`、`unlisted`、`disabled`。访问 `restricted`（默认，需用户授权）或 `all`。发布须有验证通过的文本能力。目录只返回已发布、连接启用且当前用户获准的模型，默认和备用也经相同过滤。下架、停用和权限变更即时影响目录。

观测含 `id, model_id, capability, status, usage_quality, input_tokens, output_tokens, provider_request_id, latency_ms, cost_minor, currency, created_at`。用量未知或供应商响应没有可核实成本时相应字段为 `null`。供应商成本、原始用量和研时 Token 分开。探测失败也保留观测，无自动重发。管理员探测由独立运维限额控制。

正式聊天使用目录中的稳定 `model_id`，由服务器解析连接和密钥。当前目录的 `chat_available: false`、`blocked_code: 40920` 表示正式平台聊天尚未开放。普通用户发起正式平台调用应收到 HTTP 409、业务码 `40920`，且无供应商出站。即使账户同时拥有管理员身份，普通用户入口也走同一个门。供应商原生模型 ID 仅用于后台发现和管理。

开放前须完成 BILL-D01 / BILL-05–07 / R0-12 的版本化报价、按范围和有效期原子预占钱包桶、唯一计量事件、实际用量结算和释放、不可变账本、收据及对账，并通过真实并发验收。此切片不发布价格、赠额或倍率。Codex 4 负责旧聊天路由和执行层的接线，Codex 1 负责 Gateway、共享后端、管理接口及中央协调。
