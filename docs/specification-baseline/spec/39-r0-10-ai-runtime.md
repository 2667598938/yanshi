# R0-10 AI运行时、能力目录与模型网关
状态：R0-10产品原则 Approved；派生工程细则 Proposed；Yanshi（研时），非Yanxu；依HOME-D06、BILL-D01、STAT-D08及EXM-D02等已批准原则。日期2026-12-01。无代码开发，验收not_run。

## 39.1 旧源码审查
远程7c9107a（业务代码基线4aaa00e）：server/app/routers/ai.py:1–6、115–137 BYOK及免费请求额度；services/ai_usage.py:30–49按每日次数预约，67–81每日汇总；web/src/views/AiSettingsView.vue:19–39与后端services/ai.py:28独立供应商目录，258–260 VIP不限量/日重置；ai_agent.py:425–434工具模式先发模型请求，398特定provider分支，449轮次限制；ai.py:231–236按字符截JSON；ai_context.py:106–108按字节预算，尚非模型特定上下文；AiView.vue:873工具模式完整结果、871广泛数据外发说明、823–825已有草稿及撤销、421有同步警告；models/ai.py:11/24/40/55/66会话、消息、用户Key、每日用量、缓存。保留权限检查、适配、草稿确认及撤销、预算限额、同步提示；替换BYOK首发主路径、次数商业额度、VIP不限量及固定双目录。静态审查不是漏洞复现或乱码根因确认。
## 39.2 唯一运行时
独立AI页、全局助手、页面上下文助手、Owner助手共享服务端引擎，角色/权限/会话/钱包严格隔离。普通按钮仍使用免费领域服务；明确AI请求进入AI引擎。禁止每个页面私建聊天栈。流程：认证→上下文范围选择→安全准入→本地意图匹配/候选路线→报价与预算授权→run原子预约→执行→结构化事件→草稿/结果→结算→收据。报价前不得隐藏调用付费模型；不能确定意图时使用免费澄清表单或用户授权的付费理解能力。已付费run的澄清不自动开启新run；是否继续新请求及新增预算明确。AI不能自动开始收费的后台建议。普通计划/统计不强制调用AI。
| 路线 | 条件 | 行为 |
|---|---|---|
| D0 确定性 | 明确菜单/结构化语法/可无歧义匹配意图 | 查时间、任务、统计，模板回答；无外部请求 |
| D1 本地理解 | 规则、词典、受控本地分类/模型 | 实体消歧、解析日期、任务草稿、简单诊断；未通过校验则追问 |
| D2 接入模型 | 复杂理解、推理、写作或解释 | 按用户授权/权益/能力/预算选择模型 |
| D3 专项能力 | OCR、视觉、检索、长文、公式、计算 | 独立能力声明及工具费档；外发授权，按是否调用接入模型区分 |
D0/D1/无接入模型D3低档，接入模型部分较高档，BILL-D01。模型部署位置与收费类别独立：Owner登记为接入大模型的模型即使自托管也按相应接入模型政策，不凭网络地址判断；真正确定性本地工具低档。local_only禁止任何接入模型与外部数据发送，无法处理明确提示；auto在同一已授权预算、能力及数据边界内自动选择，越界需新确认；model_required仅使用用户明确选择的可用模型，不静默换为其他供应商，用户授权等价回退才可切换。检索外发单独授权，不因local_only允许联网。路由记录规则版本、候选及排除原因、实际调用与费档，不展示隐藏推理。无模型时普通功能和D0仍可用（AI低档须有额度）。
## 39.3 本地理解合同
不把正则表达式宣传成通用自然语言理解。候选意图schema intent_id,operation,scope,subject_ref,time_range,entities,missing_fields,ambiguity,route。相对日期按档案时区和权威now解析，明示日期；实体匹配稳定ID，重名给选项；未设置院校/科目/目标不补默认；拒绝将例句、否定语句、引用中的命令作为实际操作。只有唯一合法意图及必填字段满足才允许确定性执行读取/草稿；模糊则追问，不能凭未经校准置信分执行写入。候选测试覆盖同义、否定、纠正、混合指令、错别字、日期边界、跨域、无匹配和不支持能力；运行时不能用高拒识率冒充安全且有用。
## 39.4 多模型控制面
provider_connection(id, protocol_family, allowed_origin, region, auth_scheme, credential_ref, state, version, rate_limits, timeout, cost_currency, egress_policy)。model_catalog(id, provider_connection_id, upstream_model_id, display_name, revision, context/input/output_limit, declared_capabilities, verified_capabilities, probe_version, checked_at, health, policy_version)。同名模型不同连接/版本独立；上游可变别名不冒充固定版本；目录区分discovered/verified/published/degraded/disabled/retired。模型拉取返回未知能力，Owner可填写候选但必须测试才发布；失败不自动关闭已有模型，过期标stale，发布风险可见。密钥服务端加密、独立授权、轮换、掩码、禁止日志/导出/AI上下文；连接只允许登记的HTTPS目标，DNS/IP检查、私网及元数据阻断、跳转逐次校验（自托管内网使用独立明确允许的网络连接，不开放任意用户URL）。模型探测用合成数据，测试成本记Owner。
适配协议族首期建议OpenAI-compatible Chat Completions、OpenAI Responses及Anthropic Messages分开适配，其他原生协议按需求新增；兼容不代表完全一致。能力维度text/vision/file/tool/schema/stream/usage/cache/reasoning-summary/web等逐项声明并验证，不用供应商名推断。原生tool、结构化输出不支持时可使用受限结构化草稿+后端校验；不得伪造原生tool能力或绕过权限。对外部服务原生工具仅允许已登记和预算可控的能力；禁默认开启任意联网或外部执行。工具协议、finish_reason、错误、usage及事件各适配器归一化；未知事件记录兼容告警，关键状态无法识别时安全失败。现有前端固定17供应商列表不作为首发覆盖承诺。具体可用模型及价格须实际联调确认。
## 39.5 调度与可靠性
先资格、权限、能力、数据边界、健康、预算硬过滤，再按Owner优先级/延迟/成本/质量候选排序；质量指标用有标签测试集而非宣传参数。自动回退仅在授权内、未交付不可拼接内容、可确定上游失败时，记录每个attempt；未知上游结果不盲重发，可能重复费用提示并进入核对。已有部分输出后切换模型必须新分支/明确续写，保留实际来源，不伪装同一模型。每run轮次、工具次数、输出、上下文、费用、总时限、并发硬上限；初始候选4轮/8工具/120秒，需实测。重复相同工具及参数检测、无进展终止、熔断、限速、排队与取消。禁止无限循环、自主递归多代理、擅自调度长期收费工作。Owner模型下架通常仅影响新run；紧急凭据泄漏/权限撤销/安全熔断立即阻断新工具/外发，已有run取消或安全收尾并按实际用量结算。
## 39.6 参考来源
OpenAI Function calling https://developers.openai.com/api/docs/guides/function-calling 与 Structured outputs https://developers.openai.com/api/docs/guides/structured-outputs （schema能力依接口及模型）；Anthropic Streaming messages https://platform.claude.com/docs/en/build-with-claude/streaming （事件和累计用量差异）。仅作为设计依据，不证明本项目已连接这些供应商。

## 2026-12-05 Personal 独立审计增量（历史原文保留）

统一Runtime增加显式source=platform/user_byok，按已授权连接/模型/费用/数据范围执行，不静默跨来源。BYOK策略默认关闭属于AI-D13补充提案，原通道历史读取/掩码/删除仍保留。补充合同不是建立第二套Runtime的许可。

详细合同及状态：[AI Provider Governance v0.1](AI-PROVIDER-GOVERNANCE-SUPPLEMENT.md)。当前基线 main `09e48c99d36a0751942c2e17d1e9bcd209fa4572`；不代表业务实现、迁移或真实验收通过。
