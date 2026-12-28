# 研时 AI Gateway 首批接口合同

基线 `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935`。路由以下省略 `/api/v1`。成功使用既有 `{code: 0, data: …}` 信封，错误使用既有 API 错误信封。管理路由采用仓库现有管理员认证；目录采用普通会话认证。时间为 UTC，模型 ID 为平台生成的稳定 UUID 字符串。

| 方法与路径 | 请求 | `data` |
|---|---|---|
| GET `/ai/catalog` | 当前用户会话 | `{models, default_model_id, fallback_model_id, chat_available, blocked_code, personal_api_enabled}`；模型项 `{id, name, capabilities}` |
| GET `/admin/ai/overview` | 管理员会话 | `{connections, models, routing, billing_ready, probe_budget, probe_metrics}`；连接数与模型数为整数 |
| GET `/admin/ai/connections` | 管理员会话 | `{items}` |
| POST `/admin/ai/connections` | `{name, protocol, base_url, api_key, enabled?, request_profile?}` | 连接对象 |
| PATCH `/admin/ai/connections/{id}` | `{name?, protocol?, base_url?, enabled?, api_key?, request_profile?}` | 连接对象；更换出站目标或协议时须提交对应凭据 |
| POST `/admin/ai/connections/{id}/rotate` | `{api_key}` | 连接对象 |
| POST `/admin/ai/connections/{id}/test` | 无请求体 | `{connection_id, status: "reachable", catalog_count}` |
| POST `/admin/ai/connections/{id}/discover` | 无请求体 | `{items}`；创建草稿，重复发现保留平台 ID 和人工配置 |
| GET `/admin/ai/models` | 管理员会话 | `{items}` |
| POST `/admin/ai/models` | `{connection_id, provider_model_id, name, capabilities?, supplier_rates?, supplier_pricing_draft?, probe_max_cost_minor?}` | 模型对象 |
| PATCH `/admin/ai/models/{id}` | `{name?, capabilities?, status?, access?, supplier_rates?, supplier_pricing_draft?, probe_max_cost_minor?}` | 模型对象 |
| PUT `/admin/ai/models/{id}/grants/{user_id}` | `{allowed}` | `{allowed}` |
| POST `/admin/ai/models/{id}/probe` | `{capability}` | 调用观测对象；固定合成输入，由管理员主动触发 |
| POST `/ai/quotes` | `{model_id, scene?, content, conversation_id?}` | 隔离报价 `{quote_id, model_id, expires_at, maximum_units, available_units, policy_version}` |
| POST `/ai/runs` | `{model_id, request_id?, quote_id?, scene?, content, conversation_id?}` | 启用隔离钱包时返回 SSE，开关关闭时返回 HTTP 409 / `40920` |
| PUT `/admin/ai/routing` | `{default_model_id, fallback_model_id}`；字段可为 `null` | 路由对象 |
| GET `/admin/ai/usage` | `model_id?`、`limit?`、`before_id?` | `{items, next_before_id}`，每项为调用观测 |
| GET `/admin/ai/logs` | `model_id?`、`limit?`、`before_id?` | `{items, next_before_id}`，每项为脱敏调用观测 |
| GET `/admin/ai/audit` | `limit?`、`before_id?` | `{items, next_before_id}`，每项为配置变更审计 |

连接含 `id, name, protocol, base_url, enabled, key_configured`。首发 `openai_compatible` 和 `anthropic`，配置的 URL 为 API 前缀（通常以 `/v1` 结尾），仅允许 HTTPS 公网主机。供应商 Key 仅出现在管理写操作。模型含 `id, connection_id, provider_model_id, name, capabilities, verified_capabilities, status, access`。能力取值 `text`、`vision`、`tools`、`reasoning`。状态 `draft`、`published`、`unlisted`、`disabled`。访问 `restricted`（默认，需用户授权）或 `all`。发布须有验证通过的文本能力。目录只返回已发布、连接启用且当前用户获准的模型，默认和备用也经相同过滤。下架、停用和权限变更即时影响目录。轮换凭据清除该连接的已验证能力，已上架模型回到草稿并清除对应路由。模型与连接的编辑记录在配置审计。

连接测试使用保存的协议、地址和服务端凭据读取供应商模型目录。`reachable` 表示目录可读取，合法空目录返回 `catalog_count: 0`。实际生成权限、模型能力和额度由后续探测验证。测试无模型写入、生成调用或探测预算预占。停用或测试期间变更配置返回 HTTP 409 / `40921`，目录无法读取返回 HTTP 502 / `50221`。响应只包含状态和目录数量，不包含上游错误原文和凭据。

观测含 `id, model_id, capability, status, usage_quality, input_tokens, output_tokens, usage_details, provider_request_id, latency_ms, cost_minor, estimated_cost_minor, currency, reserved_cost_minor, reserved_currency, statement_entry_id, created_at`。用量未知或供应商账单缺失时相应字段为 `null`。供应商成本、原始用量和研时 Token 分开。`usage_details` 保留协议明确返回的缓存和推理计数。成本估算以归一后的输入和输出总量计算，不重复加入细分量。`statement_entry_id` 标明已匹配的管理员账单记录，估算仍保留。探测状态可为 `dispatching`、`succeeded`、`failed`、`truncated`、`canceled`、`unknown`、`superseded`。失败也保留观测，无自动重发。

管理员探测响应及用量、请求日志包含 `requested_model`、`served_model` 和 `model_matches`。同名及兼容快照为 true，回报不同模型为 false，缺少可核对标识时为 null。探测仍展示能力结果，后台提示管理员检查映射。钱包遇到明确替换仍拒绝交付。普通及流式探测收到错误响应头后保留通过格式及凭据过滤的请求 ID，供账单匹配。缺少有效标识时不推断。

`POST /admin/ai/connections/{id}/statement-entries` 接受 `{statement_ref, line_ref, provider_request_id, currency, amount_minor}`，支持金额为零。输入来自管理员核对后的脱敏供应商明细，每个请求仅支持一条合并后的扣费行。连接内同账单同明细幂等，重复键内容改变返回 `40924`。按连接和完整供应商请求 ID 唯一匹配已结束的探测、免费运行或额度钱包运行。缺失、重复请求 ID、币种冲突和重复对账分别记录为 `unmatched`、`ambiguous`、`currency_mismatch` 和 `already_reconciled`，不产生实际成本。探测匹配后状态为 `matched`、`matched_no_estimate` 或 `amount_difference`，免费运行匹配后为 `matched_no_estimate` 或 `ceiling_exceeded`。`GET /admin/ai/connections/{id}/statement-entries` 使用 `before_id` 分页。匹配的账单金额高于探测预留时，按首次成功匹配的 UTC 日设置 `statement_exceeded`，关闭该日后续探测。较早的探测或录入日期与幂等重放不改变暂停日期。接口不采集用户支付，不调用供应商账单 API。

管理员启用生成型探测前，运行环境配置 `AI_PROBE_DAILY_LIMIT`、`AI_PROBE_DAILY_BUDGET_MINOR`、`AI_PROBE_CURRENCY` 和可选的 `AI_PROBE_MAX_CONCURRENCY`。预算按 UTC 日累计。运营人员为模型录入 `supplier_rates: {currency, input_minor_per_million, output_minor_per_million}` 和经供应商规则核定的 `probe_max_cost_minor`。费率与当日预算币种一致时才能占用独立运维预算。系统按最大额度保守占用，未知失败继续计预算，估算超过已预留额度时阻止当日后续探测。以上均指供应商成本最小货币单位。生产启动需要独立的 `AI_KEY_ENC_SECRET`。

模型的 `supplier_pricing_draft` 供管理员录入候选价目。省略字段时原值保留，发送 `null` 可清除。修改前后写入模型审计。`basis` 为 `per_million_tokens` 或 `per_request`，`unit` 为币种三字母代码或 `platform_credit`。`tiers` 接受 1 到 12 条，多档需分别填写不同的 `condition`。按量档填写 `input`、`output`，可填 `cache_read`、`cache_write`、`cache_write_1h`。按次档填写 `per_request`。可选填 `group`、`group_multiplier`、`source`。站内额度可以同时填写 `credit_conversion: {currency, currency_per_credit}`。价格、换算值和倍率都使用非负十进制字符串，保留最多八位小数。模型列表返回保存的草稿。探测仍读取已配置的 `supplier_rates`。正式收费须走后续报价和结算准入。

正式聊天使用目录中的稳定 `model_id`，由服务器解析连接和密钥。目录返回 `chat_available: false`、`blocked_code: 40920` 时，已登录用户调用报价和生成接口收到 HTTP 409、业务码 `40920`，且无供应商出站。即使账户同时拥有管理员身份，普通用户入口也走同一个门。请求中的 `use_learning_records` 当前默认关闭，目录暂未公布正式执行中的上下文退出能力。供应商原生模型 ID 仅用于后台发现和管理。目录返回 `personal_api_enabled: false` 供客户端移除个人供应商配置入口。旧 `PUT /ai/key` 返回 HTTP 403，旧 `POST /ai/models`、`POST /ai/chat`、`POST /ai/chat/stream` 及 `POST /ai/mistake-extract` 在结算关闭期间返回 HTTP 409 / `40920`。历史读取、历史会话操作和凭据删除保留。

收费入口开放前须完成 BILL-D01 / BILL-05–07 / R0-12 的版本化报价、按范围和有效期原子预占钱包桶、唯一计量事件、实际用量结算和释放、不可变账本、收据及对账，并通过真实并发验收。此切片不发布价格、赠额或倍率。Codex 4 负责旧聊天路由和执行层的接线，Codex 1 负责 Gateway、共享后端、管理接口及中央协调。

`POST /ai/quotes` 和 `POST /ai/runs` 先校验登录，再检查隔离钱包是否启用。计量关闭时，已登录客户端提交缺少 `model_id` 的旧版 JSON 请求也会收到 HTTP 409 / `40920`。隔离钱包启用后，按各自的请求体合同校验参数。

## 部署出站

默认使用固定公网 IP 的直接连接。只能经受信任的部署 HTTP CONNECT 代理访问外网时，可由运维设置 `AI_EGRESS_PROXY_URL`。供应商配置无法指定代理。Gateway 校验全部 DNS 结果后，仅将所选的数字 IP 与 443 端口发送到 CONNECT，随后以原始供应商域名执行 TLS 主机名和证书校验。供应商 Key 在 TLS 握手完成后才进入供应商请求。代理配置留空时不读取通用代理环境变量。

## 普通文本隔离钱包

所有环境均以 `AI_ISOLATED_WALLET_ENABLED` 控制钱包入口，默认关闭。`AI_ISOLATED_WALLET_MODEL_ID` 只参与授权目录的默认选择，不是开关。启动前执行 `alembic upgrade head`。测试模型需要已上架、连接启用、通过文本探测并向普通测试用户授权。测试额度由管理员发放，使用独立测试库和测试账号。隔离费率 `isolated-text-v1` 为每输入及输出 Token 消耗 1 单位合成额度。该配置不生成支付记录或用户账单。

- `POST /ai/quotes` 不预占、不拨出供应商请求。报价绑定用户、模型、文本、有效对话上下文与费率快照，2 分钟内有效。提交 `/ai/runs` 可携带同一 `quote_id`。接受时原子校验并预占，已变化、到期或已由另一个请求兑换的报价返回 `40923`。余额在提交时重新检查。相同请求键的已完成运行仍可重取收据。携带报价的收据含 `quote_id`。隔离环境老客户端可继续省略 `quote_id`。开关关闭时生产环境的 `/ai/quotes` 同样受 `40920` 限制。

- `POST /admin/ai/wallet/grants` 接受 `{user_id, grant_key, units, expires_at, scope?}`，`scope` 为 `general`（默认）或 `local_only`。到期时间须带时区，`grant_key` 在用户内幂等，重用时参数须一致。普通用户以 `GET /ai/wallet` 查询外部文本模型可用和预占数量。外部模型只能使用 `general` 桶，现有隔离额度迁移为 `general`。
- `GET /admin/ai/wallet/reconciliation?user_id=…&after_id=0&limit=50` 逐桶返回余额快照、从事件重建的余额及 `consistent`。按 `next_after_id` 获取下一页。`GET /admin/ai/wallet/reconciliation/runs/{run_id}` 对比单次预占、核验扣减和未释放额度。`provider_usage_quality` 为 `exact`、`unknown` 或 `not_dispatched`。`supplier_cost_minor` 来自已匹配的账单，账单缺失时为 `null`。两项接口仅管理员可读取，发现差异时保留原账本与快照。
- `GET /ai/wallet` 的 `next_expiry` 返回最近一批仍可用通用额度的 `expires_at`（UTC）与同一时刻到期的可用点数 `available`。排除仅本地、已过期、已预占和无固定到期日的点数。没有符合条件的额度时返回 `null`，无固定期限的可用通用点数仍计入总余额。
- 隔离钱包发放表单使用 UTC 输入并预览本地时间。按用户核对时，每个批次增加 `expires_at` 和 `expired`。到期未清理的原始快照用于账本核对，不能据此判断可消费点数。按请求核对时，`ledger_released_units` 只计回到可用余额的点数，`ledger_expired_units` 只计从该请求预占中到期作废的点数。两者不包含普通余额到期清理或退款解冻。
- `POST /ai/runs` 支持请求头 `Idempotency-Key` 或请求体 UUID `request_id`。使用同一键重试同一请求时，完成后重放原结果和收据，运行中返回 HTTP 409。将同一键用于不同请求会返回 HTTP 409。未传键时会创建新请求键。Codex 3 可使用 `request_id` 对接浏览器重试，无需修改通用 SSE 传输。
- 额度不足返回 HTTP 402 / `40220`，供应商无出站。钱包锁内按额度桶到期顺序预占并创建生成记录，网络调用在事务外执行。成功时持久化消息和收据，以实际输入输出 Token 结算并释放差额，使用真实钱包事务和追加式账本。
- 试算和余额只反映查询当时的状态。另一个请求可能同时申请退款或预占。钱包取得用户锁后核对当前可用点数、原报价的使用记录与会话占用状态。退款冻结的点数不能用于模型请求。报价已经使用时，即使首次请求随后取消，也不能用新请求键再次使用该报价。
- 发送、切换渠道和结算均需核对会话当前归属。较早请求的结果不得覆盖后续请求或解除其占用。取消请求等待用户锁期间若赠额已到期，释放时将该批未用点数记为到期，用户余额不增加。
- `POST /ai/messages/{message_id}/cancel` 接受 `{run_id}`。仅消息所有者可取消。取消、失败、暂无可核实用量和无交付中断释放全部预占。若生成与取消竞争，先完成的终态事务生效。到期预约由定期任务回收，过期桶中的释放量直接过期。供应商在取消后仍可能返回结果，已取消的记录不会再次扣减。
- 取消时用户赠额与供应商成本分别处理。赠额到期后取消，原预占中尚未使用的过期点数不退回。启用供应商预算时，未派发即可解除成本预留。已经派发且成本不明时保留预留，待原请求的账单匹配后按实列账。迟到的供应商账单、重复账单和请求重放均不得重新扣减或恢复用户额度。
- `GET /ai/runs/{run_id}/receipt` 返回 `{run_id, state, reason, quote_units, debited_units, input_tokens, output_tokens, policy_version}`，仅生成记录所属用户可见。隔离 SSE 复用 `status`、`delta`、`done` 与 `error`。供应商结果先完整接收并核对，再将文本以 SSE 返回。达到输出上限且交付可用内容时，按核验用量结算，收据标记 `reason=output_limit`，`done` 和历史消息含 `truncated=true`。隔离范围暂只含普通文本，图片、学习记录、工具和搜索关闭。

## 正式用户计量单位与价目版本

Owner 已确认，普通用户的余额、报价、预占、扣减、释放和收据统一使用「研时额度」。供应商原始用量、供应商估算成本及已核账单独立记录。固定费率用于隔离验收。目前实现中，未发布用户价目的模型会回退到固定费率，代码未按环境区分。上线前必须核对正式价目与默认费率策略。

- 管理员按平台模型维护输入和输出额度费率、最大输出量及生效时间。供应商成本价和用户额度价分别配置。价目先保存草稿，再显式发布。已发布版本不可编辑，调价通过发布新版本生效。
- 新请求使用当前生效版本。报价保存价目版本及计算字段，在报价有效期内沿用原价。实际结算基于原报价和已核实用量，释放多余预占。重放返回同一运行及收据。正式放行前应保证有生效价目，不能依靠环境名自动禁用。
- 账本存整数额度，计算使用精确值。正式启用前验证预占、结算、失败释放、幂等和账本并发。首发费率由管理员录入。供应商账单样本用于核对成本，价目配置开发可先推进。
 
## 第一阶段发布范围（Owner 已确认）

首批为免费 AI。用户无需个人 Key、充值或购买套餐，使用管理员授权模型。个人钱包、收费价目、会员权益、充值、套餐和订单属于后续阶段，不作为首批放行条件。

管理员策略 API 为 /admin/ai/free-ai/policies/{scope}/{target}。用户策略包含每日 Token 上限、可选的每日调用次数和暂停状态。用户范围的 default 配置全局默认额度，独立于平台范围的 default 预算。专属用户策略覆盖默认策略中的对应字段。没有专属策略时，用户采用默认额度。平台、渠道和模型继续分别记录日预算、币种、预警百分比及暂停。策略编辑会记录审计。

正式发送前须将这些策略接入跨进程原子预占。请求必须同时满足用户 Token 限制、平台／渠道／模型预算和启停状态。预占覆盖调用可能消耗的上限，实际用量确认后释放差额。无法核实供应商费用时保留待核记录，不能把估算当成账单。后台需要显示按用户的使用量、已核对成本及达到预警阈值的范围。配置接口交付期间，普通用户生成入口保持关闭，直到这些运行约束通过验收。

免费 AI 调用次数按 UTC 日和用户统计。新请求持有配置锁，在一个事务内预占次数、Token 和成本。重复请求回读原记录；派发前释放的请求归还次数，已派发的请求继续占用。旧策略缺少次数字段时使用已经配置的默认次数，没有默认次数时沿用原 Token、预算及暂停约束。具体用户用量返回 active_requests 和生效的 user_limits。默认策略是配置模板，其用量查询仅支持具体用户。

免费文本的隔离验收显式启用 `AI_ISOLATED_FREE_ENABLED=true`，同时满足现有隔离钱包条件。模型策略额外填写经管理员核对的 `max_request_minor`，覆盖单次文本调用供应商费用上限。平台、渠道和模型预算必须同币种，用户必须有个人 Token 策略。调用前原子预占 UTC 当日用户 Token 和三层成本预算，已核实 Token 结算后返还差额，未发出的调用释放全部。出站后账单未匹配时继续计入保守预算。费用预留不代表供应商实际扣费，免费请求无钱包扣减。任一策略缺失或暂停返回 `40925`；Token 或供应商预算不足分别返回 `42925` 和 `42926`。

`GET /admin/ai/free-ai/usage/{scope}/{target}` 返回当日请求计数、已核实 Token、预留 Token、待账单数量，以及同币种范围的未结预留 `held_minor`、已匹配账单 `matched_statement_minor` 和 `warning`。尚无匹配账单时金额为 `null`，已匹配的零金额返回 `0`。预警基于已匹配金额与未结预留的合计。

管理员将免费请求明细录入现有 `/admin/ai/connections/{id}/statement-entries`。供应商响应头的请求 ID 在脱敏校验后关联免费运行，包括用户先取消、响应随后抵达的情况。匹配时跨探测与免费请求检查唯一性，歧义时留待核对。匹配成功返回 `free_run_id`，独立记录在管理员对账接口，普通用户收据不包含供应商请求 ID。已匹配金额替换运行所属 UTC 日的预算预留。高于单次上限时返回 `ceiling_exceeded`，在首次成功匹配的 UTC 日停止后续免费发送，发出前再验证一次。幂等重放不延长暂停。真实用量缺失仍单独保留待核用量。钱包开关关闭时返回 `40920`。

## 管理员探测概览

概览的 `probe_metrics.source` 为 `admin_probes`。统计按探测创建时间覆盖 UTC 当日，含 `period_start`，不含 `period_end`。`requests` 和 `by_status` 包含进行中的探测，达到两分钟的 `dispatching` 按 `unknown` 归类，和调用记录一致。`terminal_requests` 统计除进行中以外的探测，`success_rate` 为成功数除以终态数，没有终态时返回 `null`。`average_latency_ms` 和 `latency_samples` 仅使用有实测延迟的终态。`input_tokens`、`output_tokens` 各自累加终态中已知的值，`usage_pending` 统计任一 Token 值未知的终态。`actual_costs` 按币种返回 `{currency, amount_minor}`，使用匹配的账单金额或探测中已记录的实际成本，零金额计入，估算金额单独保留在调用记录。`cost_pending` 为缺少已核实成本或币种的终态数。

## 2026-12-28 增量候选：免费文本原生流式（待独立验收）

基于 PR #252 的隔离钱包，不改变生产放行条件。管理员在模型声明能力中选择 `stream_text`，以现有受预算约束的探测确认短文本回复、完整终止和正数用量；只有通过探测的已发布、已授权模型，在免费模式下目录才增加 `native_stream: true`。既有模型仍走已结算后分段交付；付费模式也保留原行为，避免在确认扣费前交付可通过取消而免扣费的完整答案。模型、渠道和凭据变更导致已预占原生流式请求失效时，不派发。

- 上游使用原有公网地址校验、IP 固定、TLS 校验、出站超时和响应大小限制。OpenAI 兼容协议请求 `stream: true` 与 `stream_options.include_usage: true`，要求完成原因及终止标记；Anthropic 协议要求 message_start、文本内容块、终止原因、累计用量与 message_stop。隐藏推理和工具片段不转为正文。每次仅发出一个上游请求，失败后不自动重发。
- SSE status 增加 `delivery_mode: native_stream`；实时 delta 增加 `provisional: true`，表示正文尚未确认与保存。成功仍由既有事务核实用量、写入唯一消息、确认收据，再发送 done。失败时 error 增加 `discard_provisional: true`；前端清空暂存文本，断线或停止也不保留未确认片段。已完成的幂等重放从持久化消息读取。
- 已出站但用量未知的免费请求继续占用保守 Token 额度；供应商成本预留待真实账单核对后替换，不能以账单反推 Token；未出站才全额释放。供应商响应头的安全请求 ID 由后台持久记录，不能泄露给普通用户。不会为流式模式放宽日额度、单次成本或钱包结算规则。
- 本候选仅文本。真实外部供应商、PostgreSQL 并发、付费流式结算协议、可恢复流式及生产安全门禁尚未通过最终验收。不是生产部署或独立审计结论。

协议参考：[OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)、[Anthropic Streaming Messages](https://platform.claude.com/docs/en/build-with-claude/streaming)、[LiteLLM 开源网关文档](https://docs.litellm.ai/docs/)。沿用研时认证、预算与网络安全边界。LiteLLM 的使用范围见下文「协议适配」。

## 2026-12-28 真实供应商兼容增量候选

管理员渠道配置可选 `request_profile`：`standard`（旧默认），`completion_tokens`（OpenAI兼容输出上限字段），`completion_tokens_no_thinking`（同上，普通文本显式关闭默认思考，推理探测仍可开启）。Anthropic 只允许标准配置；旧渠道迁移默认为 standard。修改兼容配置不需要重新录入现有加密密钥，但清除旧能力验证、发布状态及关联路由，阻止已预占未派发的旧配置运行。字段、Base URL、凭据与模型均由管理员配置/动态发现，不在源码绑定供应商或模型。

兼容流式用量允许两种终止形状：独立空 choices 用量帧，或带合法结束原因的最后一条 choice 同时附用量。依然拒绝中途用量、重复用量、缺少终止标记及超过预留的用量。详见[真实联调证据](../../specification-baseline/evidence/20261228-ai-provider-live/README.md)。

## 渠道删除、目录提示和探测上限

- 管理员可调用 `DELETE /admin/ai/connections/{id}`，返回 `{id, deleted: true}`。事务中清空密文、停用连接和模型、解除路由、更新版本及审计。重复删除幂等。已删除渠道和模型从管理列表及用户目录隐藏，保留账单、审计、运行外键及按原 ID 对账的能力。已出站请求无法撤回。降级时已清空的密钥不会恢复。
- 管理端模型新增 `reported_capabilities`。仅从目录的显式能力、输入和输出类型提取白名单提示。管理员声明、主动实测、上架和授权各自独立，目录不自动触发生成、授予能力或决定免费权益。
- 管理员模型探测的 `text` 与 `stream_text` 可选 `max_output_tokens` 整数 32–256，默认 32。超过 32 时以 128 个输入 Token 和所选输出上限按录入费率做额外预检，记录审计。预检为估计，原单次预留、日预算和超支停用仍生效。返回用量超过上限的文本不会新获验证。详见[开源评估及实测结果](../../specification-baseline/evidence/20261228-ai-gateway-controls/README.md)。

## 安全自动路由、限流和熔断

### 管理端

- 连接创建与修改可带 `traffic_policy`，允许分别设置 `requests_per_minute`（0–1000000）、`failure_threshold`（0–100）、`cooldown_seconds`（1–86400）。前两项默认 0，分别表示不增加渠道限流、不开启自动熔断。冷却默认 60 秒。修改时未提交的子字段保留。渠道目标、凭据、兼容配置、启用状态或流量策略变化会刷新版本和渠道计数，历史运行和预算保留。
- 管理员连接列表另返回 `traffic`，包括 UTC 自然分钟内请求数、是否限流、连续异常数、熔断状态和剩余秒数。用户生成与管理员生成型探测共享渠道计数。目录读取、报价和已完成请求的幂等回放不消耗生成名额。账户级限流、账单超支暂停、运维探测预算、免费预算及钱包规则继续独立生效。
- 达到阈值进入 `open`，冷却结束进入 `half_open`，下一个请求取得独占试发资格。成功后恢复 `closed`，失败重新冷却。试发租约按请求超时加 30 秒回收。数据库事务通过配置单例串行化，跨进程共享。旧试发的迟到结果不能关闭新熔断。所有网络 I/O 均在事务外执行。
- 审计记录 `routing.fallback`、`circuit.open`、`circuit.close` 及策略编辑。管理端钱包单笔核对增加 `estimated_supplier_cost_minor` 和 `estimated_supplier_currency`，按实际选中模型的费率快照和已确认总 Token 计算，向上取整到最小货币单位，缺失用量或费率时留空。实付仍使用独立供应商账单字段。额度扣减请求的账单关联见下文。

### 协议适配

- 平台生成和能力探测经 LiteLLM 1.115.1 的 OpenAI、Anthropic 请求转换器。用户只提交文本，图片与工具参数仅来自后台的固定合成探测。上游模型 ID 直接来自平台目录或管理员配置。转换不得改写模型、输出上限或流式模式。
- 不向转换器传入密钥、主机地址或请求头。离线加载 SDK，禁用在线价目获取，不启动 LiteLLM Proxy、Router 或客户端。实际 HTTP 和 SSE 仍走研时的公网 IP 固定、TLS 校验、响应限制和计量核对。切换协议时使用备用连接自己的凭据与参数配置，重新转换原始上下文。

### 用户端

- 隔离钱包目录返回 `automatic_routing: true`，列出所有已授权的文本模型，默认与备用 ID 也受授权过滤。报价和运行时 `model_id` 传平台 UUID 即锁定该模型；仅明确传入 `"auto"` 才自动路由。旧客户端继续按 UUID 锁定。已完成的相同请求键优先回放，切换选择模式会改变请求指纹。自动报价、收据返回实际 `model_id`、`model_name`、`routing_mode: "auto"` 及 `fallback_used`。
- 自动选择会跳过已限流或熔断的主渠道。无可用候选时返回 HTTP 429 / 42927，报价后选中模型变化会使报价失效（40923）。排队期间渠道限制发生变化时，派发前再检查，禁止超发。用户手动指定的模型不参与故障切换。供应商明确返回其他模型时停止交付，无钱包扣款，收据记录 `provider_model_mismatch`。仍兼容同名日期快照，供应商不返回模型标识时不能确认实际模型。
- 对原连接明确发生在 HTTP 请求发送前的 DNS 或建连失败，自动请求最多转移一次。必须仍是原主备路由、原运行和对话，备用模型在不同连接、已验证且仍有权限；原生流式需备用也已验证流式。用户单位费率一致、输出上限容纳原报价才可切换。付费沿用同一预占；免费在同一事务重算当前策略、供应商和模型预算，转移唯一预留。无需额外扣费或重复写消息。
- 供应商已收到或可能收到请求时，包括 HTTP 429/5xx、超时、断流、用量未知和取消，均不自动重发。已出站的免费用量继续待核。无法安全切换的确定未发送请求释放预占。生产开关和 40920 门禁保持原状。

### 自动报价与备用配置变更

- 明确选择 `model_id="auto"` 且报价选中主模型时，报价策略在服务端保存当时的主备 ID，并在有授权备用时记录其模型和渠道版本。带报价发起运行时仍检查当前选择，选中 ID 变化沿用 40923。备用信息沿用原报价，客户端参数和响应字段不变。
- 主模型仍可用时，移除或改动备用不影响正常派发。主模型确认未发出请求时，切换前从同一份最新授权目录核对两个模型，再核对主备路由、版本、价格、额度和限流条件。新增、替换或改版的备用都需要重新报价。升级前缺少备用版本记录的报价也不能在运行中切换。
- 若无法安全切换，按确认未发送处理，释放预占。已发送或发送状态不明时仍禁止重发。无报价请求在创建运行时记录路由。指定模型继续锁定原选择。

### 额度钱包的供应商账单

AI-GW-10 复用管理员账单入口。返回的 `wallet_run_id` 与 `attempt_id`、`free_run_id` 互斥。仅匹配实际渠道及过滤后的完整请求 ID。跨类型候选重复为 ambiguous，运行未结束保持 unmatched，运行时缺少币种为 currency_unverified。匹配后按估算差异标记 matched、amount_difference 或 matched_no_estimate。管理员单笔核对显示供应商请求 ID、账单 ID、币种和实付。用户收据、额度和扣减不受影响。无请求 ID 的旧记录不回填。

### 额度扣减模式的供应商支出预算（AI-GW-12）

- 管理员使用 `GET/PUT /admin/ai/supplier-budgets/policies/{scope}/{target}`，scope 为 platform/providers/models，平台 target 为 default。字段复用免费预算的 currency、daily_minor、warning_percent、paused；max_request_minor 必须且只能设置在模型策略。`GET /admin/ai/supplier-budgets/usage/{scope}/{target}` 返回该范围的 UTC 日预留、已匹配实付、待账单及未知成本数。权限、审计与免费模式分别保留。
- 没有任何供应商支出政策时，保持既有行为；首次保存任一政策后，所有新额度扣减请求都要求平台、渠道、模型三级同币种预算完整且未暂停。模型单次上限是管理员核对后的保守预留，不是实际账单。已知输入/输出两档费率的最大用量估算也必须容纳于该上限；不推断缓存、阶梯或分组价目。
- 复用运行 policy.supplier_budget 保存 UTC 日、实际渠道、币种、保守上限和状态，不新增重复运行/账单表，不变更用户价目。派发前复核暂停、预算降额、币种、未知成本及超额账单；跨日排队或新启用政策下缺快照的旧排队请求不能发送。各用户和 worker 经既有配置单例锁共同预留，JSON 整体赋值，取消按用户锁 → 配置锁 → 运行修改的顺序。
- 仅确认未发送才释放供应商成本预留；已发出的失败、取消、未知用量继续占用。安全备用切换在同一事务转移原唯一预留，失败回滚后按确定未发送释放。免费请求不消耗此额度扣减预算。
- 账单以运行时费率币种或供应商预算币种核对；缺费率但预算币种已知可匹配 matched_no_estimate。实付替换预留，包括零金额。超过该运行保守上限时标记 ceiling_exceeded，并按首次成功关联审计的 UTC 日暂停该模式后续出站；幂等回放不会延长暂停。
- 首次启用不能将当天已出站、无预算快照且未核账的旧钱包请求算作零。已核账者计入实付，其余阻止新增预留；不能臆造币种、账单或费率。无币种的历史运行可能只能在核清历史风险后次日启用。
- 概览增加独立 wallet_configuration，显示当前钱包开关、模式、已发布且文本验证模型的价目/费率/预算缺口。已发布零费率有效，草稿不代表生效。旧 billing_ready 门禁及所有环境的固定价目回退保持原合同；诊断本身不发布价目或改变开关。
- 本地双库及合成并发证据不等于生产负载验收。当前 JSON 聚合需扫描相关运行并持短配置锁，规模扩大前需测量并决定索引或专门聚合。旧应用代码不识别新预算快照，回退旧应用不能声称继续执行此预算控制。

### Provider 失败证据与探测输出边界（AI-GW-14）

Provider 内部异常可携带过滤后的 request_id、served_model、实际 http_status 及 reported_usage。后者是供应商报告的白名单整数诊断，不能作为钱包成功 result、模型一致性证明或真实实付。HTTP 错误仅抽取固定诊断词，不传递自由错误正文。保持 BeforeSendError 类型与同一请求的安全回调，不新增重试或模型替换。

非流式文本、视觉、工具和推理探测统一核对实际请求 payload 的 max_tokens/max_completion_tokens，已知输出超过实际上限即 truncated，不授予新验证能力；不夹断计数或增加原有上限。SSE、用户额度预占结算、管理员运维预算和真实账单各自保留原有权威。

### AI-GW-16 探测和异常响应

推理总输出上限包含推理用量。只按供应商报告的总输出与实际 payload 比较，分项不叠加。探测失败、超限和异常结束不能授予能力。旧接口可省略结束字段，显式未完成或过滤不接受。HTTP 200 携带明确错误的目录、生成和流式帧按错误处理。天翼 OpenAI 兼容视觉保留原路径，专用端点和 Anthropic 能力分别核验，不自动转换。

### AI-GW-17 管理员逐笔对账

管理员单次钱包核对增加 requested_model、model_matches 和 supplier_statement_status。请求模型来自该运行的策略，确定未发送的备用切换同步更新；旧记录不倒推。模型标识不一致、用户额度账本平衡、供应商实扣分别展示。错配不授予等价别名，账单实付仍须精确请求引用与渠道匹配。超长标识不截取前缀。兼容数字快照须以短横线、冒号、点或 @ 分隔，不把直接拼接的新数字判为同一模型。非空文本输入或输出用量为零时拒绝结算并保留待核成本，合同零单价及已核零金额账单仍可用。

### AI-GW-20 免费请求排队期间的额度与预算变更

工作线程取得派发权前，在配置锁内复核当前用户的 UTC 当日次数和 Token、平台／渠道／模型日预算、三级币种、模型单次上限和超支暂停。按原预留计算本次请求一次，其他运行已匹配的账单按实付计，未匹配成本继续预留。上调单次上限不扩大旧预留。上限降至预留以下、被移除或策略不再满足时不派发，沿用 interrupted 终态和同键回放，归还本次未发出的预留。安全切换仍须确认未发送，再按备用渠道和模型重新核算。

### AI-GW-21 报价和派发的取时顺序

报价、创建新运行与工作线程领取派发权时，依次获取用户锁和配置锁，再读取本次判定的 UTC 时间。等待期间已到期的报价返回 40923，不兑换或预占。排队期限已到、免费预留或已配置的供应商预留跨日时，工作线程不得派发。渠道按取得配置锁后的自然分钟检查流量。期限长度不变，已完成的同键回放仍在重新选择模型之前处理。

### AI-GW-22 OpenAI 兼容文本的用量一致性

普通文本和原生 SSE 共用一致性规则。若提供 total_tokens，必须是与 prompt_tokens 加 completion_tokens 相等的整数。明确给出的 cached_tokens 和 reasoning_tokens 分别是输入和输出的一部分，须为非负整数且不超过对应总量，不重复计入。总计及分项可省略，不从正文或其他分项补算。矛盾的计数按 usage_unverified 处理，不交付已确认消息或扣减用户额度。已出站成本仍待账单，免费 Token 持续预留。账单不能替代用量确认。

非流式管理员探测已知超限优先保留 truncated 和原始计数。其他矛盾响应不授予新能力。Anthropic 沿用独立缓存和累计用量语义。该变化不新增用户价目、计费类别或模型别名。

### AI-GW-23 Anthropic Messages 流式累计计数

在 message_start 与 message_delta 都出现的 input_tokens、output_tokens、cache_read_input_tokens 和 cache_creation_input_tokens 必须是非负整数，后值不得小于前值。沿用已有协议对结束事件和必填字段的检查。合法的最终累计值覆盖首帧值，只计算一次。尾帧省略的可选计数沿用首帧值。

重复字段矛盾时，免费原生流式返回 usage_unverified 并要求客户端丢弃临时内容。保留实际发送渠道和待核的 Token 预留。同键重放不再次发送。匹配供应商金额只解决该笔实付的对账，不能补全未知用量。

### AI-GW-24 阻止冲突请求 ID 关联供应商账单

普通 JSON 和原生 SSE 在响应头回调前共同核对 request-id 与 x-request-id。只提供一项时按既有规则过滤。两项同时提供时须逐字符一致，区分大小写。若不一致，成功和失败响应都不记录供应商请求 ID，不从正文补取。账单保持未匹配，已发送的成本仍待核实。用量核验、用户收据与原有扣减规则不变。

### AI-GW-25 拒绝供应商响应中重复的 JSON 字段

普通响应、模型目录与流式事件的单个 JSON 对象若有重复字段，视为无法解析，沿用协议错误路径。嵌套对象及转义后相同的键同样处理。不同对象或事件可重复使用字段名。管理员工具探测不接受同一参数对象内的重复键。错误正文有重复字段时只保留通用 HTTP 错误及可核实的响应头，不把原文写入诊断。受影响请求不结算、不自动重发，已发送成本继续待核。

### AI-GW-26 统一管理员探测的 UTC 预算日和计数时刻

管理员探测在持有配置锁时取得一个 UTC 准入时刻，渠道分钟计数、预算核查和探测记录创建时间共用该时刻。探测次数、预留、币种差异及估算超额按当日零点至次日零点前统计。账单超额仍按首次匹配审计的 UTC 日计算。并发中的请求继续跨日占用并发名额，响应完成时的渠道健康记录使用完成时刻。

### AI-GW-27 调试前核对模型实际请求上限

显式调试脚本对生成类任务按实际渲染的 max_tokens 或 max_completion_tokens 校验任务上限。固定模板超过授权上限时输出 not_run、not_sent、probe_limit_exceeded，并分别留存 requested_output_limit 与 rendered_output_limit，不发送、不抬高限额、不静默换模型。已渲染并进入正常请求流程时，HTTP 或模型核对失败也可记录 effective_output_limit。管理员和普通用户业务 API 不变。

### AI-GW-28 单回答候选

OpenAI 兼容单回答 JSON 和流式回答帧只接受一个对象。省略 index 仍兼容，显式值必须是整数 0。保留流式结束后的空 choices 用量帧与 Anthropic 多内容块。歧义结果按 upstream_protocol_error 拒收，不交付第一项，不据汇总用量扣费。已出站成本待核，临时正文丢弃。模型身份门禁及管理员已知超限诊断优先级不变。

### AI-GW-29 显式思考合成探测

OpenAI 兼容 completion_tokens_no_thinking 配置的 reasoning 探测使用原配对题的算式，要求可见答案去除首尾空白后等于 38，同时保留推理信号、有效用量、结束原因与上限检查。显式开启思考，max_completion_tokens 仍为 256。普通用户文本、其他配置和历史失败记录不变。短探测成功不证明任意复杂问题均能在相同上限内完成。

### AI-GW-30 本人学习摘要预算

无工具复盘与计划请求对最终注入的本人摘要消息计量。原 600 至 12000 字节边界不变。说明、紧凑 JSON、科目和省略提示一同计入 UTF-8 字节数。omitted 中 subjects 表示科目未列全，details 表示预算不足以逐一说明省略字段。缺失明细不能视为没有学习记录。保留本人读取、共享权限与软删除过滤。用户输入与附件不属于这一条摘要消息的预算。
