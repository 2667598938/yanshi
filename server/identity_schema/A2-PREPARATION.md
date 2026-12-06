# R1-01A A2 验证渠道及注册前置实施准备

本记录覆盖五个候选接口和 R1-01A-T01 至 T21。A2 业务代码待实施，21 项运行验收均为 `not_run`。A1 已交付隔离物理迁移，完整数据库规则、跨行守卫及独立验收仍待完成，A2 依赖门保留。合同中的合成环境限于隔离 PostgreSQL、合成身份与进程内邮件交付。Owner 授权见[授权记录](../../docs/specification-baseline/management/AUTHORIZATION-LEDGER.json)，技术依赖及验收门仍适用。

## 合同来源

准入归档和开发交接归档以核对时的实现分支 `7d0c16ffa9bab94322ac44650f41ee0983fb09cd` 为基准。以下路径和 blob 均来自该提交。

| 归档文件 | Git blob |
|---|---|
| [R1-01A-admission/spec/01-implementation-contract.md](../../docs/specification-baseline/review-archives/R1-01A-admission/spec/01-implementation-contract.md) | `423f4872499ba91fa30ef0fc4e1fae062eb88636` |
| [R1-01A-admission/contracts/ten-operation-contracts.candidate.json](../../docs/specification-baseline/review-archives/R1-01A-admission/contracts/ten-operation-contracts.candidate.json) | `7e35ef2d7ffd3c0ef72d22c1a494748d8294354f` |
| [R1-01A-admission/contracts/runtime-acceptance.candidate.json](../../docs/specification-baseline/review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json) | `23d87df2e29ec1544e40f91722f4cb64a4473e84` |
| [R1-01A-admission/contracts/transaction-lock-plan.candidate.json](../../docs/specification-baseline/review-archives/R1-01A-admission/contracts/transaction-lock-plan.candidate.json) | `94a61e14eb1d368dfb0310dac1e665220b066046` |
| [R1-01A-admission/contracts/approved-parameters.json](../../docs/specification-baseline/review-archives/R1-01A-admission/contracts/approved-parameters.json) | `bebbfd925afe75fd3d99e6b14da2bd48baf671e2` |
| [R1-01A-admission/contracts/data-authority.candidate.json](../../docs/specification-baseline/review-archives/R1-01A-admission/contracts/data-authority.candidate.json) | `fb7e4dc82fd58b6293be62822b1267fa2e91639b` |
| [R1-01A-handoff/contracts/development-worklist.json](../../docs/specification-baseline/review-archives/R1-01A-handoff/contracts/development-worklist.json) | `2bb6701f2157de0ac674217e33a84a9c5079792a` |
| [R1-01A-handoff/contracts/database-field-contract.candidate.json](../../docs/specification-baseline/review-archives/R1-01A-handoff/contracts/database-field-contract.candidate.json) | `3a4be4c79f4ccb5d22297c1faaf6f328d0c057cf` |

原始规范引用 `48944773788c6272a5b5b9af120f000d91b87b1f`。通过 GitHub 读取该提交的下列文件并核对其 blob。归档[源索引](../../docs/specification-baseline/review-archives/R1-01A-admission/contracts/source-index.json)登记了其中九项。

| 原始规范路径 | Git blob |
|---|---|
| [docs/specification-baseline/contracts/openapi-core.json](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/contracts/openapi-core.json) | `f15c5f6bc0daca9c1cf1a05d84484b03a883b569` |
| [docs/specification-baseline/contracts/openapi-f3-supplement.json](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/contracts/openapi-f3-supplement.json) | `9651cf01ed13901c134793585891ed42cf9357ed` |
| [docs/specification-baseline/spec/14-r0-01-auth.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/14-r0-01-auth.md) | `636d68d0284e2aad2bd5a401c87f40958676fe00` |
| [docs/specification-baseline/spec/70-f2-identity-profile-catalog.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/70-f2-identity-profile-catalog.md) | `b8a135c13cf6a203a3e0aae660fdf27162514637` |
| [docs/specification-baseline/spec/76-f2-transactions-constraints.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/76-f2-transactions-constraints.md) | `15a166eef08741c76b664fd0a6af0ab3599cf97c` |
| [docs/specification-baseline/spec/82-f3-error-catalog.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/82-f3-error-catalog.md) | `b4a46547778e777605e5206427932ca991daaf18` |
| [docs/specification-baseline/spec/83-f3-idempotency-transactions.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/83-f3-idempotency-transactions.md) | `55dfec537338fc79bd365d5e0849edbe9b613a71` |
| [docs/specification-baseline/spec/84-f3-events.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/84-f3-events.md) | `5b8406402cfe6a6a96800740b86bb37498643349` |
| [docs/specification-baseline/spec/91-f3-p0-binding-contracts.md](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/spec/91-f3-p0-binding-contracts.md) | `9b8567c314a7df5b60dfad030ff6feede2e6555f` |
| [docs/specification-baseline/contracts/domain-events.schema.json](https://github.com/2667598938/yanshi/blob/48944773788c6272a5b5b9af120f000d91b87b1f/docs/specification-baseline/contracts/domain-events.schema.json) | `62fe5c98a4673fd30e88c129d0287909aebfe91d` |

## 候选接口

原始 core 和 F3 supplement 的 `servers[0].url` 均为 `/api/v1`，A2 归档中的 `/auth/*` 为相对路径。成功响应使用直接 JSON 对象。候选对象拒绝未声明字段。三个 POST 要求 JSON 和精确同源 `Origin`，issue 另要求 `Idempotency-Key`。三个 POST 的响应带 `Cache-Control: no-store`，并以已配置的同源 HTTPS 与 Referrer-Policy 保护浏览器链路。此处记录候选细化，正式 OpenAPI 变更另行验收。

| 操作与完整路径 | 候选输入与 200 响应 | 候选操作错误码 |
|---|---|---|
| `identity.providers.list` · `GET /api/v1/auth/providers` | 公开查询。返回 `items`，逐项仅含 `provider_key`、`readiness`。 | 503 `FEATURE_NOT_READY`、`SERVICE_UNAVAILABLE` |
| `identity.challenge.issue` · `POST /api/v1/auth/challenges` | `purpose` 为 `registration` 或 `login`，`channel` 固定为 `email`，`target` 长度 3–254。A2 仅允许合成注册用途。返回 UUID `challenge_id`、`state`、`expires_at`。状态候选为 `issued`、`delivery_pending`、`delivered`、`delivery_unknown`。 | 422 `VALIDATION_FAILED`，429 `RATE_LIMITED`，409 `IDEMPOTENCY_MISMATCH`，503 `FEATURE_NOT_READY`、`UPSTREAM_UNKNOWN` |
| `identity.challenge.verify` · `POST /api/v1/auth/challenges/{challenge_id}/verify` | UUID 路径参数，JSON `proof` 是六位 ASCII 数字字符串。返回 `verification_ticket`、`expires_at`。 | 401 `AUTH_REQUIRED`，410 `PROOF_EXPIRED`，409 `STATE_CONFLICT`，429 `RATE_LIMITED`，422 `VALIDATION_FAILED` |
| `identity.registration.intent` · `POST /api/v1/auth/registration-intents` | JSON `verification_ticket`。返回 UUID `intent_id`、固定 `state: challenge_verified`、`expires_at`、`intent_ticket`。两类票据的候选 JSON Schema 接受 43–128 字符的 base64url 字符串。 | 401 `AUTH_REQUIRED`，410 `PROOF_EXPIRED`，409 `STATE_CONFLICT`，503 `FEATURE_NOT_READY`，429 `RATE_LIMITED` |
| `identity.legal.list` · `GET /api/v1/auth/legal-documents` | 可选 `cursor` 和 `limit`（1–100）。返回 `items` 和 `next_cursor`，末页游标为 `null`。每项含 UUID `id`、`document_key`、十进制字符串 `version`、`content_ref`、`published_at`。Schema 容许 `published_at` 为 `null`，业务列表只返回实际已发布的记录。 | 422 `VALIDATION_FAILED`，503 `FEATURE_NOT_READY`、`SERVICE_UNAVAILABLE` |

错误采用 RFC 9457 `application/problem+json`。82 及原始 OpenAPI 要求 `type`、`title`、`status`、`code`、`trace_id`、`retryable`，`detail`、`current_revision`、`receipt_id`、`field_errors` 可选。限流响应附 `Retry-After`。不可知对象使用统一的拒绝外观，错误和日志均去除邮箱、验证码、票据与敏感引用。原始平台错误族另含 `PERMISSION_DENIED` 403、`RESOURCE_NOT_FOUND` 404、`REQUEST_TOO_LARGE` 413 和 `UNSUPPORTED_MEDIA_TYPE` 415。A2 操作清单未逐项确定 Origin 拒绝、未知挑战及当次到达错误预算上限的映射，实施评审时记录选择。`UPSTREAM_UNKNOWN` 引导核对状态，客户端保留原命令键。

## 事务与安全边界

- **列渠道。** 联接 `auth_providers.active_version` 与对应的 `auth_provider_versions`，同时核对启用、已验证、健康和环境。公开 `readiness` 候选值为 `planned`、`disabled`、`unverified`、`test_ready`、`ready`、`degraded`。两项合成能力为邮箱密码和注册邮箱验证，普通 OTP 登录仍独立关闭。生产投影无 `test_ready`，合成运行时在生产配置下拒绝启动。正式 13 项规划为邮箱验证码、邮箱密码、手机号验证码、手机号密码、微信、QQ、抖音、Google、Microsoft、Apple、GitHub、微博与 Passkey。A2 的公开夹具明确了 `email_password`，其余机器键待核。
- **签发挑战。** 去除邮箱外层空白，域名按 IDNA 和小写规范化，保留 local-part 的大小写、点及 `+`。规范化版本和分域的目标 keyed digest 在身份与预算中共享。按规范目标和用途锁定守卫，先取 `purpose='__all__'` 全局行，再取用途行。当前渠道与策略生效后，才按 `(target_digest, purpose, idempotency_key)` 查回执及绑定的规范请求摘要。同键同摘要返回原安全投影，同作用域异摘要 409。原子提交挑战、首个发送预算事件、投递意图、预认证回执并更新用途 active 指针。全局守卫无 active 指针。仅锁新挑战涉及的行，旧挑战通过指针判失效。
- **预算。** 验证码有效期 300 秒，同目标用途重发间隔 60 秒。每挑战最多五次错误，同目标用途任意 900 秒最多五次错误，同目标跨用途任意 3600 秒最多五次发送、86400 秒最多十次发送。使用锁后可信 UTC，滚动窗口为 `(now-window, now]`。PostgreSQL 时间可取加锁后的 `clock_timestamp()`，测试注入等价时钟以稳定验证边界。重试不增加发送预算，新的验证码猜测计入错误预算，合法新挑战不重置目标预算。
- **交付。** 用 CSPRNG 生成六位十进制验证码，保留前导零。持久化使用独立密钥 HMAC 将验证码绑定挑战、目标、用途、策略等上下文，按恒定时间比较。邮箱和验证码在事务提交后向进程内合成适配器瞬时传递。`verification_deliveries` 保存投递意图与结果，接收意图和真实送达分别记录。未知或中断时保留可查意图，同键重试不调用适配器第二次。验证码与票据仅按合同通过相应测试适配器或成功响应传递，日志、回执及 Outbox 均不持有明文秘密。84 没有 A2 投递领域事件，A3 和 A4 的 `AccountCreated`、`SessionRevoked` 各有自己的已登记事件结构。
- **核验挑战。** 先按 UUID 定位挑战，再锁挑战及其目标守卫并重读归属，核对 active 指针、状态、目标、用途、版本与锁后时间。到达 `expires_at` 即失效。错误更新挑战的 `attempts`、目标用途事件及第五次锁定状态，先提交后构造 HTTP 错误。成功原子标记已验证并签发唯一 `registration_verify` 票据，不产生账户。票据由 32 个随机字节编码为无填充 base64url，服务端保存摘要及绑定的用途、目标、挑战、可选意图、audience、版本和有效期。同一个挑战的同一用途最多一个票据。
- **创建注册意图。** 无锁定位所需记录，再按统一顺序锁 proof 与 challenge、全局目标及用途守卫、注册策略守卫。锁后重核 `registration_verify` 的归属、active lineage、有效期、消费与显式撤销、策略和已有效存在的同邮箱身份。仅支持合成开放策略。有效新邮箱时原子消费 verification ticket、创建该挑战唯一的意图及 `registration_confirm` 票据。二者期限分别受 300 秒、600 秒上限限制，并且都不能超过原挑战截止。前序正常消费保留已授权转换的语义，重放不给第二个秘密。注册确认、建号和已建号后的安全回执属于 A3。
- **列协议。** 以策略守卫的 `active_legal_ids` 和集合版本确定适用集合，读取不可变且实际已发布的 `legal_documents`，生成受控公开 `content_ref`。按固定集合分页，筛除草稿和空发布事实。A3 确认时仍在相同策略守卫下复核当前完整版本集合。

## 验收方案

建议由独立 FastAPI 工厂挂载 `/api/v1`，为 PostgreSQL 连接、时间源、密钥和合成适配器显式注入依赖。应用和测试以确认为隔离的 PostgreSQL 及 `yanshi_identity` schema 为运行目标。[旧应用](../app/main.py)的维护任务、JWT 配置和 CORS 配置属于旧业务，[旧测试夹具](../app/tests/conftest.py)使用 SQLite 并通过文件读取邮箱验证码。新夹具应采用 [A1 的 PostgreSQL 校验入口](test_schema.py)和[独立 CI 服务配置](../../.github/workflows/identity-schema.yml)，应用测试需显式引入 PostgreSQL 驱动并核验所用库、角色及服务器地址。

通过 HTTP 执行正常入口，通过参数化 SQL 初始化合成场景、使用已提交事务核验副作用。T03、T16 使用真实的独立后端连接和屏障，保留不同 `pg_backend_pid()`、脱敏锁轨迹和最终行数。用有界 `lock_timeout`、`statement_timeout` 和线程退出时间保证故障可观察。A2 API 测试断言 Origin 校验、响应头和错误体，真实浏览器的请求、缓存和错误显示纳入 A5 联调。下表全体是计划和预期证据，当前尚未运行。

| 验收 | 计划与所需证据 | 状态 |
|---|---|---|
| R1-01A-T01 | 写入 13 项规划及两项合成能力夹具，确认所有公开投影均无 `secret_ref`，生产投影无 `test_ready`，另验生产配置拒绝合成运行时启动。 | `not_run` |
| R1-01A-T02 | 分别置活跃版本对应配置为关闭、健康为未知，查询渠道并签发挑战。留存版本、就绪投影、拒绝和适配器零次调用。 | `not_run` |
| R1-01A-T03 | 两独立连接同时提交规范化后同目标、用途、键的命令。断言相同 challenge ID，挑战、首个预算事件、回执及投递意图各一条，仅调用适配器一次。 | `not_run` |
| R1-01A-T04 | 重用命令键并改变规范请求或目标。按作用域断言同作用域异摘要 409、跨目标隔离，且不能取其他目标的回执。 | `not_run` |
| R1-01A-T05 | 先签发，再测同用途 `t0+59s` 拒绝、`t0+60s` 在预算足够时准许，保留注入时间及计数。 | `not_run` |
| R1-01A-T06 | 播种同目标跨用途的历史预算，测试 3600 秒内第五条已计入，下一次拒绝。等最早事件移出窗口后允许，用同一目标的预算事件核对。 | `not_run` |
| R1-01A-T07 | 播种 86400 秒内十次、最近一小时未触发上限的发送，证实第十一次拒绝，适配器调用不增加。 | `not_run` |
| R1-01A-T08 | 两个合成邮箱使用同一校园网地址均可合法签发。注入有界的合成 IP 风险测试配置，压到阈值检查降速及恢复，保留目标/IP 独立分桶和脱敏日志。 | `not_run` |
| R1-01A-T09 | 用相同启用策略比较已注册和未注册合成邮箱，核对验证前状态码、响应结构与耗时样本。语法非法单测 422。 | `not_run` |
| R1-01A-T10 | 注入适配器在投递意图提交后中断，重试原命令键。断言意图保留、状态未宣称已送达，且不再次调用适配器。 | `not_run` |
| R1-01A-T11 | 使用前导零的正确验证码，在 `expires_at−1ms` 核验成功。核对票据唯一摘要、有效上界及账户行数不变。 | `not_run` |
| R1-01A-T12 | 用独立挑战在准确 `expires_at` 核验。断言 `PROOF_EXPIRED`、无票据，并核对锁后采样时间。 | `not_run` |
| R1-01A-T13 | 建立四次错误后提交第五次错误，再提交正确值。验证错误事件随拒绝提交、挑战锁定和正确值仍被拒绝。 | `not_run` |
| R1-01A-T14 | 两个挑战累计提交五次错误，再创建新挑战并核验。核对 15 分钟失败预算与 active 指针，拒绝通过重发重置失败预算。 | `not_run` |
| R1-01A-T15 | 在旧挑战未到期时签发新的 active 挑战。旧验证码不得产生票据，记录两条挑战和 active 指针。 | `not_run` |
| R1-01A-T16 | 两条独立连接同时提交同一正确验证码。核对至多一次返回秘密、仅一条票据摘要，失败一路无法取得原秘密。 | `not_run` |
| R1-01A-T17 | 使用受控夹具变造目标、用途或策略绑定。公开 verify 请求只允许 `proof`，可另验附带上下文字段被拒。绑定错误不得签票或建号。 | `not_run` |
| R1-01A-T18 | 提交有效注册票据并重放。核对原票据消费、唯一意图及确认票据原子落地，仅首次取到秘密。 | `not_run` |
| R1-01A-T19 | 分别构造已注册邮箱的合法证明及非注册用途票据。均不得新增意图或账户，已注册的安全引导只在有效证明后出现。 | `not_run` |
| R1-01A-T20 | 分别在源挑战到期、新挑战替代源挑战后提交未消费票据。核对拒绝和上游期限，禁止延长或继续旧证明链。 | `not_run` |
| R1-01A-T21 | 建立两个适用已发布版本及一个草稿，分页检验版本、`next_cursor`、无重复或漏项、草稿过滤及公开引用中无裸存储路径。 | `not_run` |

## 未冻结事项

下列实施选择如在合成夹具使用，应标明版本和范围，并作为工程选择接受评审。夹具选择不构成正式产品决策。

| 类别 | 需核定或按合成范围限制的事项 |
|---|---|
| A1 数据依赖 | 单例策略守卫、不可变版本、跨行归属和绑定、时间与尝试次数约束、指针及锁序、实际双连接竞态证据。当前 A1 验证范围见[迁移说明](README.md)。 |
| A2 候选配置和接口 | 13 种方式除 `email_password` 外的机器键、内部状态及健康到公开 `readiness` 的完整映射、绑定 audience 与摘要的精确规范编码、Origin 等边界错误映射、Problem `type` 稳定 URI、幂等键规范。签发在锁图中只取目标及回执相关锁，仍须明确它读取策略版本和当前渠道资格的方式，注册意图和确认路径继续使用策略守卫。 |
| 预认证幂等和外部结果 | 回执保留期及清理规则未冻结，旧键过期后仍须避免变为新的发送命令。适配器中断的投递状态和查询行为应明确区分可证已受理与未知结果，合成适配器仅在进程内传输。 |
| 公开协议分页 | 游标签名、编码、排序、默认页长、版本失配处理和历史快照策略未冻结。固定合成版本可验证基本分页，跨版本续页需要明确失配拒绝或已获批准的历史快照方案。 |
| 风控及生产参数 | T08 的独立 IP 桶阈值、窗口、代理来源可信边界及容量待实测。真实邮件的供应商资格、非 ASCII local-part 接受规则、异步安全投递、密钥轮换、加密目标及预算事件保留期限仍待真实准入。 |
| JSONB 字段形状 | `auth_registration_policy_guard.active_legal_ids` 只明确了 UUID 集合语义，需要验证去重、集合完整与发布状态。`auth_provider_versions.config` 缺注册的字段级结构。`auth_credentials.metadata` 约定仅登记 KDF 版本，键名和版本格式待冻结。`command_receipts.receipt_payload` 只约定安全投影，持久化 schema 待按命令登记。`domain_outbox.payload` 的 `AccountCreated` 与 `SessionRevoked` 有源 schema，通用完整注册合同仍待核。任意 `{}` 与其他占位内容只适用于显式物理测试夹具。 |
