# AI-GW-14 失败证据与探测上限：有限独立审计

- 审查仓库：`2667598938/yanshi`。
- 固定代码候选：`73bb76c1febd5fe4b5f3bb28e37b392b59ae4a2e`，继承功能提交 `b486107ad296a862d092f2a1f9a2a7fe961a8144`。
- 对照父基线：`c8853c9967f99ce832248a471361ae149b49a7e6`。
- 审计者只读审查上述候选的四个变更文件、既有钱包/预算/安全出口调用链及现场测试日志；没有修改仓库文件、读取进程/凭据或发起真实模型请求。此前父基线的纯离线合成缺口复现见 `failure-diagnostics-review.md`。
- 结论：**本次限定代码审查未发现新增 blocker/major**。非文本探测超限和严格错配时证据丢失已有对应整改及测试。真实供应商复核另行登记，本结论不代替真实账单、生产门禁或正式项目 reviewer 签署。

## 实际核对

### Provider诊断

- 非流式probe使用实际payload的 max_completion_tokens/max_tokens 判断已知输出是否超限，覆盖text/vision/tools/reasoning及OpenAI/Anthropic差异。超限保留真实reported Token，不裁剪、不扣除reasoning Token、不提高请求上限；结果为truncated，不新增能力授权。
- complete_text和probe的严格模型错配继续抛原ProviderError，safe请求ID由本地回调收集并在异常中保留，合法usage只作reported_usage。响应JSON确已通过HTTP200返回时附200，HTTP失败记录实际状态整数。缺失/非法usage保持None/空详情，不捏造为0。
- 新_failure_evidence只保留过滤后的完整请求ID、受限模型标识、_usage的白名单计数；HTTP400/422错误只从有界解析体提取固定词表，未把原始code/message/body/headers放进异常或结果。固定词表只能提示涉及的概念，不能证明供应商错误根因。
- BeforeSendError以同一异常继续抛出，未把已发送或状态不明的错误变成可安全重发。SSE正常解析、大小/期限限制及隐藏推理过滤没有改写；新增异常证据不为收集更多usage继续读取流。部分SSE错误的最终usage或HTTP200解析状态仍可能缺失，保持未知即可，不作全部失败证据完备的声明。

### 权限、钱包、预算和出口

本批没有修改HTTP管理员授权、普通用户能力边界、钱包finish/账本/幂等、供应商预算预留或failover条件。钱包仍把ProviderError送入失败结算，不把reported_usage作为成功result；模型不一致时不交付正文、用户扣减为0、供应商已出站成本仍保守预留，已有安全引用可供人工账单关联。

固定公网地址校验、数值IP连接/CONNECT、系统TLS验证、SDK离线请求转换保持现有实现。CLI显式proxy配置缺省时继承HTTPS_PROXY/https_proxy，并交给原Provider代理校验，不增加另一套HTTP客户端或SDK网络。

### 显式联调CLI

- stdin读取凭据，源码不含真实凭据，不要求命令行/文件输入密钥；可信PTY须由操作者关闭回显，脚本本身不替操作者证明该点。
- 每个生成作业均要求allow_generation严格为True，allowed_models为全字符串list，model为精确成员；错误类型、未授权模型及未知协议在构造Provider前拒绝。catalog只代表目录可读，不授予生成或免费资格。该通用CLI不自行核验腾讯账号权益，实际配置仍须符合当前授权。
- 每个合法作业调用一次既有probe/complete_text，没有失败重试、模型替换或参数自动调整。多行作业是显式独立作业，不会删除前次失败。
- 输出只含结果/计数/过滤模型/固定词表及请求ID的SHA-256；递归扫描原始对象的字符串和字典键，覆盖JSON引号/反斜杠转义后可能漏检的问题，检出则阻止该行秘密输出。
- 启动时冻结一次revision、关键源文件SHA-256和相关工作树dirty状态，整批复用。凭据输入前完成快照，避免作业间HEAD变化重标先前记录。
- 进程结束clear配置并打印discarded不等于内存安全擦除，本审计没有检查内存；没有因此宣称凭据已被逐字节清除。

## 现场日志与覆盖

审计者读取并核对了以下实际摘要；本轮未重复执行实施者整套测试：

| 日志 | 实际结果 | 边界 |
|---|---|---|
| before-fix.log | 16 failed、3 passed | 父基线暴露输出超限和异常证据缺口，保留原失败 |
| targeted.log | 92 passed | 初次整改定向集合 |
| final-new-tests.log | 1 failed、30 passed | 新CLI测试内NameError: allowed未定义，测试编写缺陷；原记录保留 |
| verified-new-tests.log | 31 passed | 修正测试后，失败证据与CLI新测试集合 |
| backend-full.log | 352 passed、3 skipped | AI扩展/迁移全量；实施者说明该轮后新增四个CLI反向用例，由31项集合覆盖，不能称这次全量已经含全部后加用例 |
| postgres.log | 43 passed | PostgreSQL相关集合；不声称整个AI集合均在PG重复 |
| final-cli.log | 9 passed | 最终代理继承修正后的CLI集合 |

新测试覆盖每种非流式能力已知输出limit+1、严格错配且引用合法/密钥/非法/超长、非法usage、原BeforeSend子类型、同步/SSE HTTP400仅固定诊断词、管理员超限不授能力、钱包错配零扣与账单关联、严格bool/白名单类型及字符串子串拒绝、嵌套转义密钥阻止输出和单次源码快照。测试使用合成数据与本地TLS，不能替代供应商实扣或线上容量证据。

三处初稿CLI问题（白名单类型、转义后密钥漏检、每次作业重新绑定HEAD）已按上述候选逐项修复。Provider核心错误证据仍不应被用于按请求模型费率确认不同实际模型的真实成本。

## 真实联调结果

已追加本批去敏结果 `live-results.json`。审计者只读核实3条记录全部为failed、只有tianyi/678；结果冻结候选为 `73bb76c1febd5fe4b5f3bb28e37b392b59ae4a2e`，source_worktree_dirty=false，四个源码SHA-256均与审查时实际文件一致。没有重发模型请求。

| 本次单次有界复核 | 已观察事实 | 保持的结论 |
|---|---|---|
| 天翼OpenAI推理 xing4.1-preview | input30/output258，其中reasoning256；effective_output_limit256；provider_outcome=truncated；usage_confirmed=false；served_model匹配；有请求ID摘要 | 当前上限下未通过。保留258总量，不减reasoning、不增限、不变成成功 |
| 天翼Anthropic视觉 xing-vl2.0 | upstream_http_error，实际HTTP400，failure_phase=sent_or_unknown，diagnostic_terms为空，served_model和可用请求ID摘要均null | 根因仍未知；不能由400推断参数/权限/协议支持，也不能由空词表推断不存在具体错误正文 |
| 678长上下文 deepseek-v4.1-flash | HTTP200，但返回deepseek-v4-1-flash-1017；原严格匹配规则复核为false；reported_input6868/output13，usage_confirmed=false；可用请求ID摘要null | 模型不一致被正确拒绝，未交付正文；报告数值仅为供应商报告的诊断，不作为成功钱包用量、请求模型费率下的实扣或别名授权 |

三次均保留失败，没有自动改投、重试或放宽一致性规则。HTTP400可提供进一步诊断的状态证据，但没有具体供应商原因证据；新一次678返回模型已记录，不回填历史AI-GW-13那次未观察的标识或引用。历史24次尝试及未知字段保持原状。缺失请求ID摘要只表示本轮没有可用安全引用，不证明供应商不会计费。

本批仍是Provider层检查，不是管理员认证、预算/限流、钱包HTTP/SSE结算或生产全链路。actual_supplier_charges仍为null，所有实际费用待供应商账单，腾讯没有结果行；实施者报告本次未配置腾讯。无main合并或生产部署授权。

实施者随后poll确认进程77302已完成exit0，先前已观察到CREDENTIALS_DISCARDED；本审计据该实际执行回执更新退出状态，没有访问凭据或进程内存。源码容器clear、结束打印及进程退出不被表述为内存逐字节擦除。

## 固定源码SHA-256

- `server/app/services/ai_providers.py`: `7cc33c2941c81cd68d802498aa7bd63441f6e86f009af649e5e337631920c4f0`
- `server/scripts/verify_ai_provider.py`: `120f471d6cceeddd6a5ba10ae9cd6178e9b137e7e7eabd70fe08f7468ff540d3`
- `server/app/tests/test_ai_provider_failure_evidence.py`: `fbe07e0e7f9b3e3296c7da463825248caafdb5a543437c0cdff38b8ba0b77a72`
- `server/app/tests/test_ai_provider_verifier.py`: `888bc9ec5e040286d441c9bcd933181a3fec163d354975d981a5fda17edfd96a`

## 现场日志SHA-256

- `before-fix.log`: `7b5540dfab45dd68e5847d12cd14e951d2c03a2a4d6e4bc7912f4e8ba6eec826`
- `targeted.log`: `99efcc80f0a89f8b80fc2aeafcd3c403d1673679d613aa5ec4a2ded813ece191`
- `final-new-tests.log`: `9cee335a0c480ef93b76d1169e016bf16870972f842e509553c8b9615268e715`
- `verified-new-tests.log`: `126b40345f383d5c043cfc76e44aa1965143ad2076c34a722b3a6ba977256596`
- `backend-full.log`: `9fecd25405609b54095c03e07cffec3f41ad6897160d49def65ee5a91e38ee6c`
- `postgres.log`: `89319d1748ad2dfd0a0cd3e79f35550f6aa43df29265b94a4274ac49caba6f9c`
- `final-cli.log`: `bbbf07ddce7ef164a5af5b286301700c0f4cf09bf0ab0aa473ece4a8a07f0071`

## 本批真实结果SHA-256

- `live-results.json`: `97625be4187234de43a32556f4bc644503c121f195507020589c76a1e7e94810`

## 官方资料后续边界

实施者告知另有官方资料核查：天翼Anthropic文档列出的模型/内容类型未覆盖本次xing-vl/image，而视觉专用/OpenAI文档允许本次32×32尺寸。该官方证据将独立入库，本记录尚未直接核对其URL及固定原件，不据转述签署具体文档结论。当前HTTP400的供应商确切原因仍未知，不能称图片尺寸错误、SDK缺陷已修复或Anthropic视觉已通过。
