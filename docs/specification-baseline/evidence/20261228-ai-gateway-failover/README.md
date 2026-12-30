# 自动路由与渠道流量控制验收记录

代码父提交 15208faf57cd75081374c2688f5dc44a19050f42（#255），规范基线 89aee4c75d0fcfc61aec987359e27d28b3112d67。钱包与故障注入使用合成账户和本地 TLS 供应商。另以授权的天翼凭据复测两次生成。未合并 main、未部署生产。独立审计待完成。

## 从开源研究到实际复用

上批[三项目选型及联调记录](../20261228-ai-gateway-controls/README.md)固定了研究时的源码版本。本批直接安装 [LiteLLM 1.115.1](https://pypi.org/project/litellm/1.115.1/)，不把研究时的 Git HEAD 视为发行包。依赖和分发包哈希锁在 server/requirements.txt 与 server/requirements.lock。实际 wheel 的 LICENSE 将企业目录单列，其余为 Berri AI 的 MIT 许可。本次环境的 wheel 中未发现 litellm/enterprise/ 文件。分发时保留 wheel 内的版权和许可证。本次核对范围仅覆盖下列组件及已知依赖告警。

| 安装包中核对的文件 | SHA-256 |
|---|---|
| litellm-1.115.1.dist-info/licenses/LICENSE | 4a5f5d029fb0fa6410cc3d416093d1f41571f0911f04b518088a54ea335bab30 |
| litellm/llms/anthropic/chat/transformation.py | 93abd2747f4d936eb2a30d935bd8edc17a2df03616c7fb084c458374b1b380a3 |
| litellm/llms/openai/chat/gpt_transformation.py | a9900b23c231c24e29ed3cc609dfc1faafc4fdda2199a7f29f87c3d1e099242a |

- server/app/services/ai_litellm.py 调用 OpenAIGPTConfig.transform_request、AnthropicConfig.map_openai_params 和 AnthropicConfig.transform_request。聊天、原生流式请求、管理员文本、工具和合成图片探测走同一入口。移除平台 Provider 里原来的 Anthropic 系统消息拆分、工具参数和图片格式拼装分支。OpenAI 兼容的三个参数档位与 #255 逐一比对，每档 12 组 JSON 对象完全相同，包含 4 种探测和系统提示、历史、流式的 8 种组合。
- 仅将消息、模型 ID 和平台构造的选项传给转换器。冷启动前强制本地价目和离线模式，不启用 SDK 请求日志、Router、Proxy、计费、重试或客户端 HTTP。服务端拒绝用户结构化媒体及额外字段。SDK 报错只对外提供固定错误码。模型、输出上限、流式开关和额外顶层参数有二次校验。钱包启用时启动预热，部署前需核实镜像大小、内存和冷启动时长。
- server/app/tests/test_ai_litellm.py 以子进程审计钩子检查首次加载和两种协议转换。覆盖实际 SDK 调用、长上下文、工具、合成图片、拒绝用户远程媒体、参数改写和异常脱敏。在这些用例中未观察到 SDK 的 DNS、建连、发包或启动子进程行为。测试未覆盖 SDK 的其他入口。升级须重跑这些测试并复核许可、联网和消息日志。
- 全锁安装与依赖一致性检查通过。pip-audit 全锁返回一项原有 [Pillow 13.0.0 告警](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)，CVE-2026-137940，查询时未列修复版本。后端代码未发现 ImageMath 相关调用，图片探测仅用本地创建的固定红色 PNG。保留安全门禁，待适用修复版本发布后复查。

## 接入 SDK 后的天翼复测

使用独立临时进程环境变量、动态目录和合成短答。目录读取一次返回 5 项。对目录中的 xing4.1-preview 使用 Anthropic 协议，显式上限 256，文本通过（输入 10、输出 24），原生 SSE 通过（输入 10、输出 75），两次返回的模型标识均与请求一致。经原有固定 IP 出口，未通过生产环境。未测试该供应商的真实故障切换。OpenAI 兼容的长文本、多轮、工具、图片、原生流式实测发生在 SDK 接入前，本批对应的转换和协议回归在本地进行。

## 已实现和验收口径

1. 复用原管理员路由、用户目录、钱包、预占和探测。手动 UUID 不变；自动选择在报价与运行中保留 auto，前端收据展示实际模型。模型身份冲突拒付并保留返回模型，未声明身份的响应仍无法证明底层模型。
2. 每个连接可配置每分钟请求数、连续错误阈值、冷却时长。管理员探测与钱包派发共享数据库计数。默认兼容旧渠道，不额外限流或熔断，管理员需按实际合同配置。熔断状态按渠道共享，使用固定 UTC 自然分钟，非滚动窗口。
3. 单次切换仅由明确未发送的传输错误触发。已有 HTTP 响应、流式部分交付和不明超时均不重发。后续新请求可在主渠道熔断期间选用备用。未跨渠道传递密钥，保留公网 IP 固定与 TLS。
4. 复核的用例包括 DNS 首次失败、付费和免费预留、流式与非流式、实发次数和重放、拒绝不同价目、拒绝暂停的免费策略、拒绝撤销授权、半开独占与迟到回写、管理员文本探测与钱包共享限流、模型替换、模式和报价绑定。详情见 server/app/tests/test_ai_gateway_failover.py 与 API-CONTRACT.md。

## 回归与复现

- Python 3.12.14，按锁以 uv pip install --require-hashes 安装，uv pip check 通过。SDK 加入 38 个安装项。此 Cloud 机器另起 Python 进程，在其他测试同时运行时测得首次加载适配器约 4.63 秒，进程峰值 RSS 增量约 214.7 MiB，随后两种协议交替做 200 次短文本请求转换共约 0.09 秒。只测本机转换，未含供应商网络延迟，也未测线上多进程内存。
- 接入 SDK 前后分别验收。接入前，后端全库 638 项通过。接入后设置 YANSHI_TEST_POSTGRES_URL 指向已迁移的专用合成库，运行 python -m pytest -q -n 4 --tb=short，采集的 647 项全部通过，29 项警告，耗时 453.18 秒。运行中补充的跨协议用例另测，最终 python -m pytest --collect-only -q 采集 648 项。接入后 test_ai_platform_gateway、test_ai_gateway_failover、test_ai_isolated_wallet 共 127 项通过，test_ai_litellm 9 项通过。另补的跨协议切换用例在 SQLite 及 PostgreSQL 各成功一次，检查 DNS 失败后仅向备用发出一个 POST，带备用渠道认证头、系统提示及 Anthropic SSE 参数，复用同一收据。PostgreSQL 16.16 另跑原 11 项切换与并发控制用例全部通过。各次测试存在覆盖重叠，数量不相加。
- SQLite 与 PostgreSQL 16.16 分别在合成库运行 alembic upgrade head、check、downgrade 62cd8e4af091、upgrade head、check，均到 6b2f53ce84bd。SQLite integrity_check、foreign_key_check 通过。开发中迁移文件与已加载 ORM 不同步的两项失败在进程重启后复测通过。
- web 下 npm test 的 5 项 Node 用例通过，Vitest 832 通过、1 个需要 Chromium 的用例默认跳过。npm run build 通过。加入 SDK 后指定 AI_ADMIN_BROWSER=1、AI_ADMIN_CHROMIUM 和 AI_ADMIN_PYTHON 单独跑 tests/ai-admin-browser.test.js。阻止探测时原定位器找不到底部关闭按钮，改用带可访问名称的关闭控件后，1280 和 390 像素的渠道策略编辑、探测、账单和删除确认均通过。
- 独立本地 Chromium 检查覆盖 256 上限与删除取消。登录合成用户后先完成新手引导跳过操作，再从用户端自动选择、报价并发送。模拟主渠道 DNS 失败，备用供应商收到唯一一次原生 SSE 请求，两种宽度均展示切换提示、备用名和免费收据。浏览器仅可访问本机服务。
- 队列工具的 28 项测试通过。变更的 Python 文件通过 Ruff 检查与格式核验，变更的前端文件通过 Prettier。项目未配置 ESLint，额外尝试无法执行。全仓既有格式和 Ruff 问题见上批交接，未做无关改写。

## 未验证及边界

其余真实供应商协议结果见[上批记录](../20261228-ai-gateway-controls/README.md)。故障注入只使用本地 TLS，未使真实供应商发生故障。未验证真实生产网络、生产实际扣款、全目录全部模态或线上多实例压测。管理员探测的工具和图片能力未开放给普通用户钱包。成本估算不能替代账单；678 预留数未变，腾讯免费权限未知。
