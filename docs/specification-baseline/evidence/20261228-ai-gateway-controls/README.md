# 网关协议评估、渠道生命周期与天翼实测

沿用 #254 的 f762c33a8197104588ac448e37f9eb3cd71533a4。规范基线 89aee4c75d0fcfc61aec987359e27d28b3112d67，增量接口合同见本分支 docs/ai-sprint/20261207/API-CONTRACT.md。候选待独立审计，未合并、未部署。

## 开源选型记录

2026-12-28 按仓库 HEAD 固定阅读。研时根许可保留全部权利。以下为工程兼容性评估，未进行第三方依赖的完整安全审计。

| 参考和许可 | 核对的实现 | 在研时的取舍 |
|---|---|---|
| [LiteLLM](https://github.com/BerriAI/litellm/blob/76997d2f1a1ff67a094b602d0d75670b2483eacd/LICENSE) 社区部分 MIT，根许可另列企业目录 | [Router](https://github.com/BerriAI/litellm/blob/76997d2f1a1ff67a094b602d0d75670b2483eacd/litellm/router.py) 分开检查备用部署的访问、预算、限流。[Anthropic 转换](https://github.com/BerriAI/litellm/blob/76997d2f1a1ff67a094b602d0d75670b2483eacd/litellm/llms/anthropic/chat/transformation.py) 还处理工具 schema 和远程媒体。 | Python 技术栈最接近，未来扩展新协议优先评估隔离使用纯转换函数。引入前须固定逐文件许可、依赖及哈希，验证无联网初始化、远程媒体抓取、回调泄漏或隐式重试。保留研时自己对钱包和出站的控制。 |
| [New API](https://github.com/QuantumNous/new-api/blob/5fde6b4f98f591dea6aa0c19eb27c9fb39d6e6e7/LICENSE) AGPLv3 | [Go 中继](https://github.com/QuantumNous/new-api/blob/5fde6b4f98f591dea6aa0c19eb27c9fb39d6e6e7/controller/relay.go) 与 [Claude 适配](https://github.com/QuantumNous/new-api/blob/5fde6b4f98f591dea6aa0c19eb27c9fb39d6e6e7/relay/channel/claude/adaptor.go) 分离，支持渠道选择和重试控制。 | 修改后通过网络提供服务涉及第 13 条源码提供义务。与本仓库许可和 Python 内嵌调用方式存在冲突风险，仅研究边界，不合入或移植源码。 |
| [Portkey Gateway](https://github.com/Portkey-AI/gateway/blob/669825cbe89ee51569918b8f78a9db486fd69dd4/LICENSE) MIT | [Anthropic 参数映射](https://github.com/Portkey-AI/gateway/blob/669825cbe89ee51569918b8f78a9db486fd69dd4/src/providers/anthropic/chatComplete.ts) 处理 tool_choice、tool_result 及 input_schema。 | 可用作工具调用互操作对照。引入 TypeScript 网关会增加服务和凭据边界，还需禁止客户端自选目标、转发任意头、重复请求和正文日志。 |

本批复用仓库中已实测的 Provider、固定 IP 的 HTTPS 客户端、SSE 解析、账单与预算模块，未复制外部代码或引入第三方网关。若以后分发 MIT 组件，须随附相应版权和许可文本。任何新适配器应先通过模型身份、终止标志、用量缺失、断流、密钥脱敏和限额合同测试。

## 天翼最小联调

使用专用进程环境变量、合成输入及目录动态选取的模型。通过现有 Provider 的公网地址校验、数字 IP CONNECT 代理、TLS 和实际协议解析。未经过生产网关或生产账户。只保留去敏的观测摘要，未记录原始请求、响应或凭据。未使用 678、腾讯，未查询或推断账户免费资格。此前 678 保守预留 45.948 元，实扣未核实。

| 协议与模型 | 场景 | 结果 | 输入 / 输出 Token |
|---|---|---|---|
| OpenAI 兼容 | 目录读取，两次 | 各 5 个，未推断全部可用 | 无生成 |
| OpenAI 兼容 xing4.1-preview | 文本，关闭默认思考 | 指定短答通过 | 9 / 1 |
| 同上 | 三条消息、合计 6524 字符，长填充后召回第一轮校验词 | 召回正确，未截断 | 2596 / 2 |
| 同上 | 原生 SSE | 短答、终止及用量通过 | 9 / 1 |
| 同上 | 工具调用 | 名称及 JSON 参数符合固定合成 schema，未执行外部工具 | 182 / 7 |
| OpenAI 兼容 xing-vl2.0 | 32 像素合成红图 | 颜色正确 | 79 / 2 |
| Anthropic xing4.1-preview | 默认 32 上限，文本和 SSE | 文本截断，流式无正文耗尽上限 | 10 / 34，流式用量未确认 |
| Anthropic xing4.0-29b-a4b | 默认 32 上限，文本和 SSE | 文本截断，流式无正文耗尽上限 | 11 / 32，流式用量未确认 |
| Anthropic xing4.1-preview | 显式 256 上限，文本和 SSE 各一次 | 均通过，返回模型匹配 | 10 / 20 和 10 / 21 |

共 11 次生成，7 次通过，4 次初测未通过。提高上限后的两次成功只代表这两次实测；未隔离模型随机性。未复测 A4B 大上限，未对全目录逐模型跑全矩阵，未测视频、工具结果回传、生产网络、供应商实扣及真实供应商故障切换。普通用户钱包仍限文本，生产结算门禁不变。

## 本批自测

- Python 3.12.14、仓库哈希锁，pytest -n 4 执行 test_ai_gateway_controls、test_ai_platform_gateway、test_ai_isolated_wallet、test_ai_model_identity、test_ai_history_branches、test_ai_stream_reliability、test_ai_context_budget，共 158 通过。另以 PostgreSQL 16.16 执行 test_ai_free_quota_postgres，1 通过。早期全库单进程运行中断，按组回归，此处不声称全库通过。
- SQLite、PostgreSQL 16.16 运行 alembic upgrade head、check、downgrade 62cd8e4af091、upgrade head、check 成功，head 为 3a2411b8df2c。SQLite integrity_check 和 foreign_key_check 通过。
- Node 24.22.3 执行 npm test，Vitest 830 通过、1 跳过，Node 测试通过。npm run build 成功。另以 AI_ADMIN_BROWSER=1 在 Chromium 1280px、390px 执行跳过的后台用例，1 通过。
- 本批文件 Ruff、Prettier 通过。全库检查有历史差异，Ruff SIM103 位于 alembic/env.py，另外两个旧文件需要 Ruff 格式化，Prettier 报告 63 个未改文件。未批量改写无关文件。
