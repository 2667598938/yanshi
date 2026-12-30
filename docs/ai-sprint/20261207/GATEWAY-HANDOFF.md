# 研时 Unbound 通用 AI 网关交接指令

## AI-GW-30 · 修复学习摘要最终字节预算与跨库记录查询

从 [#278](https://github.com/2667598938/yanshi/pull/278) 的 `4220b27b4f20427b2bd6cd5a0aa74b2e224162bf` 接续，分支 `integration/ai-summary-wire-budget-dec28`，代码候选 `077bd47dc508e5738f8ecb881c067d1847c9f524`。[复现与限制](../../specification-baseline/evidence/20261228-ai-summary-wire-budget/README.md)。四项超预算反例与 PostgreSQL 查询失败均已复现。最终七文件回归 45 通过、隔离 PostgreSQL 18 通过。前端构建与双宽度 Chromium 通过。

按用户最新指示先推进整体开发，余下模型兼容问题后置。保留独审、CI、Pillow 和账单门禁。 #259 及后继独审待定，Pillow 严格审计未通过。未授权合并、部署、代签或改变收费。

## AI-GW-29 · 缩短思考探测并验证答案和推理信号

从 [#277](https://github.com/2667598938/yanshi/pull/277) 的 `d02feba6478d4f2459c4bb24475443eadee2a778` 接续，分支 `integration/ai-bounded-reasoning-dec28`，代码候选 `8a7cf851d0759260694d901f4388e6f6b8504ed1`。[复现与限制](../../specification-baseline/evidence/20261228-ai-bounded-reasoning/README.md)。天翼显式思考探测在 256 限额内实测答对 38，总输出 56，推理 51。协议 194 通过，全量 AI 514 通过、4 条件跳过。

按用户最新指示先推进整体开发，余下模型兼容问题后置。保留独审、CI、Pillow 和账单门禁。 #259 及后继独审待定，Pillow 严格审计未通过。未授权合并、部署、代签或改变收费。

## AI-GW-28 · 单回答候选与结算

从 [#276](https://github.com/2667598938/yanshi/pull/276) 的 `dd456f1d86c784443f83c22751f31be2f6430612` 接续，分支 `integration/ai-single-choice-contract-dec28`，代码候选 `a3bff074d2970dc779483dd272f28f2cf427391b`。[复现与限制](../../specification-baseline/evidence/20261228-ai-single-choice/README.md)。合成钱包原版多回答扣 13 单位，修复后拒收且零扣。全量 AI 511 通过、4 条件跳过，隔离 PostgreSQL 48 通过。真实目录 2 项通过，生成 4/9 通过，678 三种请求均返回异名，天翼思考超限和 Messages 图片 400 仍在。

回读本批草稿和正式独审、完整 CI。继续核验模型身份与账单关联、天翼推理计数和 Messages 视觉支持。不得重发真实失败。 #259 及后继独审待定，Pillow 严格审计未通过。未授权合并、部署、代签或改变收费。

## AI-GW-27 · 调试前核对模型实际请求上限

从 [#275](https://github.com/2667598938/yanshi/pull/275) 的 `28654a3d72e5d0ed9b10eeca5073fc55a386b38d` 接续，分支 `integration/ai-verifier-output-bound-dec28`，代码候选 `e3f84f0d76adcd2d321d9b1a0edce403352ef387`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-verifier-output-bound/README.md)。原版 4 项失败、11 项通过。修正后定向 15 项通过，扩展至 29 项通过，最终 168 项通过、4 条警告。21 组请求参数离线核验，无实际供应商调用。

先回读本轮交付、#259 独审和完整手动 CI。按分册核对同一模型、协议与实际参数，继续验证单回答请求的候选数量和序号。保留天翼超限、图片支持、678 映射和实际账单门禁。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-26 · 统一管理员探测的 UTC 预算日和计数时刻

从 [#274](https://github.com/2667598938/yanshi/pull/274) 的 `411c684dc8455dabc6dca5cd3f93b9b01f22b8ae` 接续，分支 `integration/ai-probe-budget-clock-dec28`，代码候选 `8fa20e52f2f9ee6d9ada1d9db02525e4ef541819`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-probe-budget-clock/README.md)。原版 PostgreSQL 2 项失败、2 项通过。修复后 PostgreSQL 13 项通过、3 条警告，SQLite 48 项通过、4 条警告。

验证只请求一个回答时，上游返回多项或错误序号会否误结算。继续跟踪 #259 正式审查、完整手动 CI、Pillow 修复版和供应商实扣。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-25 · 拒绝供应商响应中重复的 JSON 字段

从 [#273](https://github.com/2667598938/yanshi/pull/273) 的 `90de64f915438a76336794623e9fad093cfec54f` 接续，分支 `integration/ai-provider-json-fields-dec28`，代码候选 `ac8db5f0ef1e3f42190841fcf3a321247ab82f16`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-provider-json-fields/README.md)。原版 7 项反例失败。修复后 SQLite 149 项通过、10 条警告，PostgreSQL 17 项通过、1 条警告。

复核管理员探测的预算时间、用量概览和渠道分钟计数，尤其 UTC 午夜。继续保留 #259 审查、Pillow 严格扫描和供应商实扣阻塞。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-24 · 阻止冲突请求 ID 关联供应商账单

从 [#272](https://github.com/2667598938/yanshi/pull/272) 的 `1e14fd5696601bee0381fb7588a3e7a28900f885` 接续，分支 `integration/ai-request-id-consistency-dec28`，代码候选 `6dba9d3d6741ea2262d3fdeca1e5016353821332`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-request-id-consistency/README.md)。原版 5 项失败、4 项通过。修复后 SQLite 84 项通过、2 项 PostgreSQL 条件跳过、8 条警告。PostgreSQL 17 项通过、5 条警告，覆盖上述两项。

检查上游返回重复字段时，用量、模型和账单能否被后出现的值覆盖。继续核查独审、完整手动 CI 和 Pillow 官方修复版。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-23 · 核验 Anthropic 流式累计用量

从 [#271](https://github.com/2667598938/yanshi/pull/271) 的 `4c7407b1d85fb1656261d9cb819e4c9c520722a7` 接续，分支 `integration/ai-stream-cumulative-usage-dec28`，代码候选 `0ecde845f7e9d8d60aaad9775bbcceacf3e2bc6e`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-stream-cumulative-usage/README.md)。原版 9 项反例失败。修正后 SQLite 97 项、PostgreSQL 29 项通过。合成备用渠道累计用量倒退时丢弃临时内容，保留待核 Token。后端 32 个 test_ai*.py 文件中 443 项通过、4 项按 PostgreSQL 条件跳过、15 条警告。跳过的四项在同一候选上分组使用 PostgreSQL 复测通过。

回读最新交付头、完整手动 CI 和正式审查，重点核查 #259。继续跟踪 Pillow 正式修复版、供应商脱敏账单、天翼超限说明和 678 映射。独审前仅继续已授权整改、回归或证据整理。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-22 · 阻止矛盾用量进入普通文本及流式结算

从 [#270](https://github.com/2667598938/yanshi/pull/270) 的 `97a209ccaad6bb9e665ced26146963647ec7b3af` 接续，分支 `integration/ai-usage-consistency-dec28`，代码候选 `55027129fb70799c99a545d00c29c648da509e6a`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-usage-consistency/README.md)。原版 13 个反例失败，首修补回已知超限优先级。最终 SQLite 138 项、PostgreSQL 16 项通过。天翼 258/256 离线回放保持截断。

回读最新草稿、独审与 workflow_dispatch。核对 Pillow 正式修复版及脱敏账单、模型映射和天翼说明。后续合成回归可检查 Anthropic 流式累计用量与首帧的相容性，勿推定跨协议计费规则。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-21 · 在配置锁内判定报价、排队期限和预算日

从 [#269](https://github.com/2667598938/yanshi/pull/269) 的 `3730c2647677fde653e6c0a01f47e26bda8b5067` 接续，分支 `integration/ai-dispatch-clock-dec28`，代码候选 `f5b53a0b8cda49cd56a3eaffa2cb23651664f9f6`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-dispatch-clock/README.md)。原版跨日、排队过期和报价过期等 6 项失败，修正后定向 6 项通过。最终 PostgreSQL 73 项通过，SQLite 28 项通过、1 项 PostgreSQL 专用条件跳过。

核对普通文本和流式的总用量与分项矛盾时能否误结算或释放预留。继续保留 Pillow 和供应商实扣等外部门禁。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-20 · 免费请求派发前复核当日限额

从 [#268](https://github.com/2667598938/yanshi/pull/268) 的 `e22d8f5fec0304ea18e7c79c86e4f8160b5fa8be` 接续，分支 `integration/ai-free-dispatch-limits-dec28`，代码候选 `b545bdf2d03a0dbb88b2f1e8cd3344be792a1979`。[复现、验证和限制](../../specification-baseline/evidence/20261228-ai-free-dispatch-limits/README.md)。原版 8 个策略收紧场景仍发送。修复后 SQLite 定向 9 项、相关回归 39 项通过，PostgreSQL 钱包及预算 141 项、独立额度并发 1 项通过。#268 严格扫描仅命中 Pillow，发布阻塞。

检查配置锁等待期间跨 UTC 日与过期时刻的派发行为。保留 Pillow 告警和供应商异名、超限、图片支持及实际成本阻塞。 正式审查需绑定候选 SHA。未取得独审签字或发布放行，禁止重发历史失败、腾讯生成、变更收费、合并或部署。

## AI-GW-19 · 后端审计独立运行与超时证据

从 [#267](https://github.com/2667598938/yanshi/pull/267) 的 `3846e60bda9c5cdeec38caf156f8a9fa318bef42` 接续，分支 `integration/ai-ci-audit-evidence-dec28`，代码 `1545b3a3f9be1450ac4152c874797959b6691849`。[证据与限制](../../specification-baseline/evidence/20261228-ai-ci-audit-evidence/README.md)。CI 724 后端日志 771 通过、3 跳过，作业超时取消，三项其他作业通过，迁移 85 通过。已隔离严格扫描和测试时限。原告警保留。

检查最新交付头的五个 CI 作业、扫描报告和分支保护，保留供应商账单及正式独审阻塞。 正式依赖、独立签字及发布门禁尚未通过。腾讯未生成，上轮供应商实扣未知。

## AI-GW-18 · 管理端测试依赖安全整改与网关复测

从 [#266](https://github.com/2667598938/yanshi/pull/266) 的 `2618eca89a811abe096a4a821a78b44097211656` 接续，分支 `integration/ai-admin-test-security-dec28`，代码 `21c8bae4278ccacc0567a6b07ea7f6251fb1fb09`。[证据与限制](../../specification-baseline/evidence/20261228-ai-admin-test-security/README.md)。开发依赖原有 6 项中危，更新后 npm 全量和生产依赖审计均为 0 项。Node 5 和 Vitest 834 通过，1 项浏览器条件跳过后单独通过，构建成功。最终 PostgreSQL 84 通过，清理退出 0。

回读最新草稿与手动工作流，先核对正式审查和 Pillow 严格审计，继续收集已授权的模型与实扣凭据。 正式依赖、独立签字及发布门禁尚未通过。腾讯未生成，上轮供应商实扣未知。

## AI-GW-17 · 678 模型身份与账单证据分离

从 [#265](https://github.com/2667598938/yanshi/pull/265) 的 `69ed3dc58e1a5883a5f03d42ad9e2d457dc29b80` 接续，分支 `integration/ai-model-billing-evidence-dec28`，代码 `e7e35ffef18400efe1dcbfe86b09780e86e50d4b`。[证据与限制](../../specification-baseline/evidence/20261228-ai-model-billing-evidence/README.md)。公开报价与上轮账号目录的 44 个 ID 一致，错配型号无等价证明，真实账单未知。保存请求快照，管理端区分未核实与零实扣。新增用量、后缀及错配保护。

继续隔离核验管理端 npm 测试依赖链中危告警。保留供应商实扣和正式独审门禁。 正式依赖、独立签字及发布门禁尚未通过。腾讯未生成，上轮供应商实扣未知。

## AI-GW-16 · 天翼总输出合同、视觉分流与错误响应

从 [#264](https://github.com/2667598938/yanshi/pull/264) 的 `fb960cd92d69e01b50238b9cf644d03140fd5fab` 接续，分支 `integration/ai-teleai-contract-dec28`，代码 `979cef9b88bef2c7705d10c40df4d0321fe99b9c`。[证据与限制](../../specification-baseline/evidence/20261228-ai-teleai-contract/README.md)。天翼合同已核，三个配置的离线实际发送体均为 256 上限，258/256 仍超限。视觉保留 OpenAI 兼容路径，Anthropic 400 未通过。修复错误体和结束状态漏判，122 项通过。

核对678官方价目目录、模型映射、账单和未知支出预留。 正式依赖、独立签字及发布门禁尚未通过。腾讯未生成，上轮供应商实扣未知。

## AI-GW-15 · Pillow 13.0.0 官方修复回补与 native 验证

从 [#263](https://github.com/2667598938/yanshi/pull/263) 的 `72ac5ca9e1e9fde38ce339e6d4e12bcf6260640c` 接续，分支 `integration/ai-pillow-backport-dec28`，代码 `bbd66197856bb3bac26c64b0f50e24dc86cb2fa9`。[证据与限制](../../specification-baseline/evidence/20261228-ai-pillow-backport/README.md)。两次独立构建同哈希，上游26、项目23及负向3通过。原版与修复版版本号相同，严格审计仍命中 CVE-2026-137940，发布阻塞。

核天翼推理总上限及视觉协议、678模型标识和账单。 正式依赖、独立签字及发布门禁尚未通过。腾讯未生成，上轮供应商实扣未知。

AI-GW-14 整改分支 `integration/ai-provider-failure-evidence-dec28` 从 #262 的 `c8853c9967f99ce832248a471361ae149b49a7e6` 继续。先看 [AI-GW-14 失败诊断与用量边界](../../specification-baseline/evidence/20261228-ai-provider-failure-evidence/README.md)，再读 [AI-GW-13 原始联调](../../specification-baseline/evidence/20261228-ai-sdk-live-validation/README.md)和 [AI-GW-12 预算与回归](../../specification-baseline/evidence/20261228-ai-supplier-budgets/README.md)。

## 可直接交给下一位执行者

在 [2667598938/yanshi](https://github.com/2667598938/yanshi) 继续串行研发。先读仓库 AGENTS.md、工程索引、单执行者协议、NEXT-TASK.md、授权台账、任务队列、交接登记和[接口合同](API-CONTRACT.md)。从 [中央队列](../../specification-baseline/management/FOUR-CODEX-QUEUE.json) 的 `single_writer.target_branch` 及[交接记录](../../specification-baseline/management/HANDOFF-REGISTER.json) 核对最新 PR、实际 head、工作树、依赖、CI 和独立审计。核对远端是否有后续批次，再从最后一个已核实的开发提交新建分支。main 只核查规范。保留 #245–254 登录、迁移、同步、订单、长消息、历史、额度、SSE 和协议修复，以及 #255–257 的渠道管理、协议转换、流量控制和报价约束。

先用本表核查功能和真实证据。逐项区分已实现、本地测试、真实供应商实测、未验证和失败。对照用户当前需求和现场代码选下一批。优先解决会错扣、越权、改投或丢失成本证据的问题。能直接替换重复逻辑的成熟能力优先采用。每次接入都要核对许可证、数据流、维护成本和测试。每批完成相关回归、更新证据和台账、推送独立分支、建草稿 PR 指向直接父分支、回读 SHA 与摘要，随即继续下一项已授权工作。独立审计另记。不得自行合并、变更生产开关或部署。

## 原始需求核对

下表从 [#257](https://github.com/2667598938/yanshi/pull/257) 的 `801ad200c0f4d90f83c1225d59ae84e9ab46a093` 核查起，规范基线为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。后续批次更新相应行。

| 原始需求 | 已实现与本地证据 | 仍需核验或补齐 |
|---|---|---|
| 增删供应商、地址和密钥 | 管理员可添加、更新、轮换、停用和删除。删除时清除密文并保留历史外键。用户个人写入被拦截。见 ai_platform_connections 和 test_ai_gateway_controls | 生产密钥管理、出站代理、TLS 和网络连通性尚未联合验收 |
| 发现、识别、可用性 | 管理员触发目录读取、自动建草稿。只采信明确的目录能力提示。人工声明后可探测文本、流式、工具、视觉、推理，受运维预算限制。见 ai_model_registry、ai_capability_probe | 目录可读无法证明具备生成权限或免费资格。未做全目录生成扫描，不自动发布或触发付费探测 |
| 协议与复用 | LiteLLM 1.115.1 离线转换 OpenAI 兼容和 Anthropic 请求。研时固定公网 IP、校验 TLS、解析 SSE。New API 与 Portkey 只作架构和协议对照 | 依赖升级需复测离线、日志、许可、冷启动。私有路由接口试接已撤下，见 [#257 的取舍](../../specification-baseline/evidence/20261228-ai-gateway-route-safety/README.md) |
| 默认、备用、故障切换 | 单主单备，UUID 锁定，只有 auto 可切换。核对报价版本、授权、费率、预算和能力。明确未发出时至多切换一次。见 test_ai_gateway_failover | 真实供应商故障切换、线上多实例尚未验证。无需为此制造真实故障 |
| 限流、熔断 | 账户限额和渠道 UTC 自然分钟限流，半开独占试发，跨进程数据库共享，管理员探测和钱包共用。SQLite 与 PostgreSQL 有本地证据 | 管理员需按实际合同填上限和阈值，默认 0 关闭相应策略。尚未验证生产负载 |
| 预算、钱包、幂等 | 探测有单次和日预算。免费模式有用户额度及平台、渠道、模型预算。钱包按报价预占、结算、失败释放，同键回放。见 ai_free_budget、ai_wallet | AI-GW-12 已补独立的三级供应商支出上限，需管理员显式配置，未配置时概览会提示。未知已出站成本持续预留，账单替换实付。钱包开关对所有环境生效，未发布价目仍回退固定费率并显示缺口；正式启用前需核实价目策略与生产容量 |
| 成本、对账、审计 | 探测和免费请求支持合并账单行。额度扣减请求可按费率快照估算。渠道、路由、切换、熔断、账单变更有审计。AI-GW-09 补齐错误请求 ID 和模型核对提示。AI-GW-17 新运行保存请求模型，明确显示匹配、错配、未知和账单状态 | AI-GW-10 已补额度扣减请求的手工账单匹配，未核真实账单。估算仅按输入输出两档，缓存、阶梯及分组价目未自动用于实扣 |
| 普通用户入口 | 文本、多轮、上下文预算、长消息及收据。免费模式在能力验证后可原生 SSE，额度扣减模式先结算再分段返回 | 工具和图片限管理员合成探测。未向普通用户开放工具执行或图片输入。付费实时交付仍需要取消与部分结算设计 |

## 真实联调矩阵

| 供应商 | 已有成功证据 | 失败、未测或限制 |
|---|---|---|
| 天翼 | [#255](../../specification-baseline/evidence/20261228-ai-gateway-controls/README.md) 的 OpenAI 兼容短答、三消息长输入召回、SSE、固定工具参数和合成红图通过。[#256](../../specification-baseline/evidence/20261228-ai-gateway-failover/README.md) 在 SDK 接入后复测 Anthropic 256 上限文本和 SSE 通过 | 历史 Anthropic 默认 32 上限四次未通过；A4B 高上限已在本轮补测。AI-GW-13 已验证当前 SDK 的 OpenAI 文本/SSE/6751 Token 上下文/工具/视觉，Anthropic 文本/SSE/6752 Token 上下文/工具及 A4B 高上限文本/SSE。3 次发送前 DNS 失败在网络确认恢复后另测通过，原失败保留。AI-GW-16 核实总输出包括推理，258 超过 256。Xing-VL2.0 专用接口与已测 OpenAI 兼容路径分别记证，Anthropic 图片 HTTP 400 未通过。早期视频下载未重测 |
| 678 | [#254](../../specification-baseline/evidence/20261228-ai-provider-live/README.md) 目录 44 条，代表性检查 8/9 通过，涵盖文本、SSE、工具、视觉及 Anthropic 文本 | AI-GW-13 代表性 8 项中 7 通过，长上下文因返回模型标识不一致被拦；不改投或放宽核对。历史保守预留 45.948 元只属于旧批次，不是当前实扣。AI-GW-17 公开报价和历史目录 44 项吻合。未查到异名映射和对应账单，不重发真实失败 |
| 腾讯 TokenHub | 同一记录确认目录 174 条 | AI-GW-13 再读目录 174 项成功，未调用生成。公开免费规则已核，账号余额/到期日/后付费开关未核。已有推理 Key 不能替代 DescribeEndpoint 所需的腾讯云 API 3.0 身份。禁止根据目录推断免费 |

只在有授权的安全环境中通过关闭回显的安全 stdin、独立进程环境变量或后台凭据管理使用天翼做必要联调。先确认模型和协议，限制输出及请求次数，使用合成输入，失败不自动重试。禁止把凭据放进代码、命令行参数、日志、报告、交接或 Git。真实账单只能来自供应商记录，未核实的保留待核。生产全链路、实扣及发布级独立审计尚未通过；本批代码与证据的有限独立审查见各批报告。不要以历史实测或本地 TLS 模拟代替当前版本真实验证。

## 进入 AI-GW-14 之前的回归记录

1. AI-GW-11/12 本地回归已完成：后端 AI 扩展及迁移 325 通过、3 条件跳过（PostgreSQL 另测覆盖），前端全量 834 通过，浏览器双宽度另测通过。独立审查绑定准确代码候选，原失败与重跑均保留。禁止账单反向修改用户额度。
2. AI-GW-13 已补当前 SDK 的代表性真实证据，24 次生成检查尝试 18 通过、6 失败。当前未通过项保持失败；腾讯账号权益、真实账单和生产环境门禁仍待外部证据。不重发已发送或发送状态不明的失败请求。
3. AI-GW-12 已补管理员价目诊断和额度扣减模式三级供应商预算，未配置仍保留旧行为并明确提示。生产需核对真实价目、预算、JSON 聚合负载与账单。缓存、阶梯和分组实扣仍未自动采用；不要为扩大覆盖率改变正式计费规则。

## 当前剩余项及边界

| 项目 | 当前状态与可恢复条件 |
|---|---|
| 腾讯免费生成 | 已核公开规则及非生成权益 API；需要账号控制台权益或授权云身份，推理 Key 不足。权益未核前不生成 |
| 供应商真实实扣和账单 | 所有本轮实际金额待供应商记录；缺失请求 ID、返回模型不一致及用量未知如实保留，不补造 |
| 当前供应商失败能力 | 天翼推理超上限、Anthropic 视觉 HTTP 错误、678 长上下文模型不一致。保留保护，不自动授予能力 |
| 普通用户工具、图片及付费实时流式 | 当前接口合同仍限用户文本，工具/图仅管理员合成探测；需相应权限/工具执行和取消部分结算合同后才扩展，不能以测试代替计费决策 |
| 缓存、阶梯和分组实扣 | 当前仍为两档用户价目和独立供应商账单，缺少已核合同价目及正式扣减规则，不从供应商估算反推用户扣费 |
| 生产网络、多实例和真实容量 | 本轮 Cloud 固定 IP/TLS 真实出站已执行；没有生产部署授权，不能代替生产代理、密钥、负载和发布联合验收 |
| Pillow 告警 | 当前精确锁版本 13.0.0 仍有 GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940，PyPI 未列修复版本；AI-GW-15 已验证 Linux x86_64、CPython 3.12 的回补制品和 native 边界。公开版本告警未关闭，未经发布放行 |

下一位先核对目标分支对应草稿 PR 的实际 head/CI、独立审计与本轮证据摘要；不回退 main，不自行合并或部署。

正式队列依赖与本地候选交付分开登记：AI-GW-11 至 AI-GW-17 的实现、测试和草稿已保留，有限子任务审查不冒充注册项目 reviewer。父卡尚未 done 且审计绑定当前候选，正式状态为 blocked；不得据此伪造依赖通过。原管理校验器与 28 项管理测试已通过，未削弱门禁。

## AI-GW-14 历史增量

已修非文本探测在正常 stop 下漏查输出超限，以及模型不一致异常丢诊断的缺口。352 项 AI 扩展、31 项最终专项、43 项 PostgreSQL 集合等各次实际结果见证据，不叠加。当前三个供应商检查各另做一次有界诊断，仍失败：推理258>256；Anthropic视觉HTTP400未明原因；678返回deepseek-v4-1-flash-1017，与请求deepseek-v4.1-flash未获得官方等价证明，严格拦截，供应商报告6868/13但不是成功确认用量。无腾讯生成、实际实扣未知，旧记录未知不回填。

Pillow最新正式版仍13.0.0，但官方修复f1d7ae17507a9131ee5f7599dd045a6ef4d40e08的最小补丁可在13.0.0应用。AI-GW-15 已采用可复现回补，不整份替换main源码、不伪造13.0.1、不裸ignore。保持公开基线扫描、来源/补丁/制品哈希、实际native扩展和图片处理回归。
