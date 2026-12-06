# AI Provider Governance 补充合同 v0.1
状态：Proposed／Personal 独立审计草案；2026-12-05。基线 main `09e48c99d36a0751942c2e17d1e9bcd209fa4572`，Specification Baseline v2.7 及其已批准增量。本文不修改 AI-D02 原批准内容，不冻结 F2/F3 候选表或价格。Owner 本轮授权规范补充和独立验证，不等同于批准所有候选计费细节或开放功能。

## 0 决策与角色
- 原 AI-D02（Approved）：Owner 统一接入模型、动态目录、逐能力验证，BYOK 非首发主链。原 BILL-D01 继续有效。
- **AI-D13（Proposed，待明确批准及发布）**：平台模型为首发主路径；保留用户 BYOK 作为可选扩展，由 Owner 控制开放范围，默认关闭；不改变既有平台模型管理原则。
- Personal 只负责合同、独立测试和审查；Business 负责业务实施。任何已有实现／原测试报告都不是独立验收通过证据。
- 以下字段、状态和 API 是行为合同建议，不是新建整套数据库的授权。不建设第二套 Runtime、第二套账户或权威钱包。实现应映射现有 FastAPI/Vue3/数据库与部署。

## 1 平台连接合同
平台连接拥有稳定 connection_id、provider_id、协议族、审查过的 HTTPS origin、区域、密钥引用及版本、状态、限额、超时、路由版本与审计。Owner 凭据写入走专用命令；读取只返回掩码、指纹、版本、更新时间和健康状态。禁止通用站点配置接口读写凭据。环境加密主密钥属于启动秘密，不能由网页读回。
同一供应商多个连接独立；密钥轮换或禁用必须可追溯，不通过修改用户连接建立平台连接。未知协议／未注册供应商拒绝，注册不等于健康或能力验证通过。

## 2 用户个人连接合同
个人连接绑定不可由请求体指定的 authenticated user_id；建议字段 connection_id、provider_id、display_name、endpoint、encrypted_credential、key_mask、credential_version、model_catalog、capability_status、health_status、created_at、updated_at。
一个用户可有多个连接，同名供应商不覆盖其他连接。连接下的模型、缓存、调用与导出均按用户＋连接＋凭据版本隔离；前端不能用另一个账号的 connection_id 引用密钥。
旧 UserAIKey 作为“旧版默认连接”兼容来源，不能丢弃原密文、掩码、用户归属或已保存会话。此合同不宣称多连接已经实现。

## 3 Owner 权限矩阵（候选细分权限，不自动替代现有身份体系）
| 动作 | 主体／要求 | 明确禁止 |
|---|---|---|
| 平台连接元数据读取 | 独立 Owner 会话＋ai.connection.read | 读回 Key 明文 |
| 创建／轮换／禁用平台 Key | 独立 Owner＋专用写权限＋近期 MFA＋原版本＋原因＋回执 | 通用 config 写入；用户凭据转平台 |
| BYOK 全局／资格／白名单发布 | 独立 Owner＋策略写权限＋MFA＋预览／审计／版本 | 普通用户／User.role=admin 自动等同独立 Owner |
| 个人连接列表／掩码 | 本人用户；Owner 仅获必要脱敏运营元数据 | Owner 默认读取个人明文、私聊或代用户调用 |
| 个人 Key 新增／更换 | 本人、当前身份复核、策略允许；高风险端点变化重新确认 | 前端隐藏代替鉴权 |
| 个人 Key 删除 | 本人；即使 BYOK 关闭仍允许 | 用关闭功能阻断数据权利 |
| 平台模型发布／退役／回滚 | Owner 模型权限、能力证据、依赖和预算检查 | 未验证能力标 verified；回滚复活已撤销秘密 |
| 用户选择模型 | 平台已发布且本人有权的模型／本人获准 BYOK 连接 | 用户修改平台权限、猜连接ID越权 |
权限名为候选映射，Business 必须绑定到实际操作、对象及主体；不能仅靠权限字符串存在宣称实现。

## 4 凭据所有权与命名空间
platform 与 user_byok 使用不同 ownership、授权路径、密钥管理命名空间和 AAD 域。新密文建议绑定所有权、user_id（个人）、connection_id、credential_version、aad_version；实现须保证轮换时不可变标识可用。
原密文按原 user_id AAD 读取，不得直接换 AAD 后宣称迁移完成。迁移保存原字节／原 AAD 和 key-version 引用，解密后重加密、读回比对，并用合成协议调用验证。没有旧密钥不得覆盖旧密文。
平台 Key 不下发浏览器，个人 Key 不提供给 Owner。两者禁止出现在日志、异常、导出、AI上下文、报价或缓存明文。掩码／指纹不能泄露短密钥。

## 5 模型目录归属
服务端 Provider Registry 为唯一供应商目录；schema 校验、适配器和前端从同一注册结果派生。不得两端手工维护，数量不写死；旧17项是基线事实，不是永久数量承诺。
模型身份为 connection_id＋upstream_model_id＋版本／别名版本语义；名称相同不得合并。目录真实拉取、分页／去重／页数／数量／响应字节／总时限受限；时间、协议版本、凭据版本和状态可见。
状态 discovered／verified／published／degraded／disabled／retired；过期加 stale，失败与权限不足／余额不足／限流／超时／接口不存在区分。缓存含用户（个人）、连接、凭据版本、权限／策略版本。平台公共已发布元数据可共享，私人 Key 结果不能跨用户共享。

## 6 能力验证
text、vision、file、image、audio、video、tools、structured_output、streaming、usage、cache、reasoning、context_limit 逐项区分声明／验证／未知／失败／过期，证据绑定连接、上游模型版本、适配器／探测版本及时间。
供应商名、目录声明或管理员手填仅是声明，不能显示已验证。用合成／明确授权样本探测，费用记 Owner 专用测试预算。能力过期／不明时阻止需要该能力的正式路由，不把猜测布尔值当认证。

## 7 双通道路由
mode=auto／local_only／model_required；source=platform／user_byok 显式记录。顺序：认证→资格→管理员有效策略→数据权限→通道授权→模型权限→能力验证→预算→路由→执行。
local_only 不外发或接入模型；auto 仅在已授权来源／预算／数据／能力范围内选择；model_required 保留指定连接和模型。默认平台路径不读取用户 Key；旧 BYOK 请求不会被静默改为平台。
发生部分输出后不能换供应商拼成同一完整回答；续写／分支明示来源和新增报价。未知上游结果先核对，不盲重发。通道之间回退必须事先明确允许，否则拒绝并给出可选择路径。

## 8 BYOK 授权策略（AI-D13 待批准）
候选注册项：byok_enabled、byok_user_allowlist、byok_role_allowlist、byok_membership_allowlist、byok_provider_allowlist、byok_model_allowlist、byok_custom_endpoint_enabled、byok_daily_limit、byok_concurrency_limit。
默认关闭；空资格／供应商／模型清单不表示无限开放。建议资格为显式用户／角色／会员许可的并集，其后与供应商、完整模型身份、端点许可及计量安全条件取交集；最终合并语义须在批准版本中冻结，不能隐含通配符。
关闭时保留密文、会话、掩码读取与本人删除；拒绝新增上游调用、目录刷新、连接探测和旧API旁路。缓存只读不触发外发。Owner 开启全局不替代用户资格或本人连接所有权。
策略撤销在执行入口和后续工具／外发前复核；接受快照不保留已撤销的数据权限。

## 9 预算、计量与成本
原始供应商usage、研时Token、平台采购成本、BYOK用户直接供应商费用分别记录，unknown不填精确0。个人供应商余额不是平台钱包，UserAIKey与AIUsageDaily不能变成第二个权威钱包。
平台调用采购费归平台；BYOK上游直接费归用户供应商账号，不冒充平台采购。Yanshi Runtime 服务收费须遵循 BILL-D01，并在报价分别展示预计研时Token上限、上游费用承担方和已知／未知估计。没有批准的 BYOK 服务计费细则不得私设费率或称免费、不得隐藏双重收费。
报价绑定source、连接／模型、能力、数据范围、price/billing_policy_version、预算上限、有效期和确认；先预占后dispatch。Run、provider_attempt、usage_event、settlement_state、provider_cost、billing_policy_version、idempotency_key 需可追踪，但不直接照搬F2候选DDL。
同run结算唯一，累计usage取可靠最终值而非每个delta相加。失败／取消／部分交付与未知usage须有可核对状态，不把预占当实际消费。重连只订阅已有run，不重发上游或重扣。Owner只记量、不扣用户钱包，仍受独立预算及并发熔断。
权威计量／结算未实现前不得正式开放普通用户付费模型。可执行受限合成测试或明确的Owner内部预算测试，不能通过“VIP不限量”绕过安全边界。

## 10 数据库迁移
原库增量 expand/contract，先盘点 UserAIKey／会话／消息／缓存及原 AAD／加密主密钥。提供正向迁移、旧应用兼容期、原密文保留、连接唯一性、对账、并发幂等、备份恢复和前向修复方案。
成功证明至少含原行数／密文哈希／owner映射、解密一致性、合成协议调用、会话内容与归属、切换重试、失败回滚。禁止只验证新增表存在。不得复制生产数据测试或无审查落地295候选表。
密钥换版与连接迁移分开验证；不可降级复活禁用连接／凭据。旧端点兼容适配必须经过同一准入链，而不是保留无门禁旁路。

## 11 API与权限
API路径和DTO为待Business差异核验的候选；当前 /api/v1/ai/key、/models、/chat、/chat/stream、/mistake-extract 以及工具／维护调用均须登记到同一门禁。
平台连接命令独立Owner audience/MFA；个人连接命令只取authenticated owner，不信请求体user_id。普通查询永不返回encrypted_credential或明文。缓存身份由服务端构造，用户不能提交任意cache key。
模型 ID 引用服务端已发布的复合身份；不能让浏览器传平台endpoint/API Key来选择平台能力。高风险写走版本、幂等、原因和审计，普通配置接口不能绕过。

## 12 错误与故障
明确policy_disabled、not_eligible、provider_not_allowed、model_not_allowed、capability_unverified、budget_unavailable、credential_unavailable、upstream_timeout、upstream_unknown等稳定机器语义；不依赖中文文案分支。
错误不含Key、Authorization、完整敏感URL、上游原始私密响应。故障提示手工／合法替代路线，不静默跨通道。流EOF无终态是中断；恢复不得伪造完成或精确usage。

## 13 密钥生命周期与出口
生产强制独立 AI_KEY_ENC_SECRET 或安全KMS，不能依赖JWT Secret默认加密。为旧密文保留版本化解密能力，密钥轮换有审计、CAS、可恢复和重加密读回证明；JWT轮换不能顺带损坏BYOK。
平台优先审查过的HTTPS域名白名单。自定义端点检查IPv4/IPv6、全部DNS答案、元数据／非公网、端口、userinfo／query／fragment与IDNA／尾点；DNS检查必须绑定实际连接IP，保留原主机SNI/证书验证。每次新连接按有效策略，不只保存时检查。
重定向默认关闭；支持时逐跳重验目标与凭据转发规则，不跨origin泄密。DNS、响应字节、分页、总时间、并发与速率均有预算；异步入口不做无界阻塞解析。

## 14 历史兼容与文档冲突
保留原会话、BYOK加密／掩码／删除、协议、流式、Agent工具、任务草稿与安全撤销。旧PRD的BYOK唯一路径和VIP不限量是历史实现，不覆盖平台首发批准原则；AI-D13也不把删除旧密钥当整改。
旧Owner身份、F2/F3候选字段、旧重建分支进度不被自动迁入本合同。现有正常功能是否通过由独立同SHA测试决定，不能引用Business自测数量替代验收。

## 15 独立验收矩阵
每个ID保留规范状态、被测SHA、命令、退出码、测试用例、结果、证据sha256、风险、修复及复测。blocked/not_run/failed不升级为pass；skip明确依赖，不能抵消失败。
| ID | 验证目标 | 最低独立证据 |
|---|---|---|
| PG-T01 | 当前供应商与后端参数一致 | 动态枚举注册项，两个DTO均可接受，未知项另拒绝 |
| PG-T02 | 未授权／未知供应商拒绝 | schema反例与策略调用无dispatch |
| PG-T03 | BYOK默认关闭 | 实际默认配置与旧API无外发 |
| PG-T04 | 全局开启仍检查用户 | 未授权普通用户拒绝，合法授予可用 |
| PG-T05 | 禁用后旧API不能旁路 | 聊天/流/识题/目录/Agent/维护均无新上游 |
| PG-T06 | 本人多连接 | 并发创建/改名/切换/删除与其他连接保留 |
| PG-T07 | 用户Key跨账号隔离 | 两账号API、AAD、密文/明文不可读 |
| PG-T08 | Owner不读用户明文 | 独立Owner接口字段及越权反例 |
| PG-T09 | 平台Key不下发 | 普通/Owner读接口、错误/日志/导出脱敏 |
| PG-T10 | 缓存归属隔离 | 同provider/key/model的两用户/连接结果独立 |
| PG-T11 | 未知能力不伪验证 | 状态/证据版本与路由反例 |
| PG-T12 | BYOK不静默回平台 | 来源锁定，上游spy与用户报价一致 |
| PG-T13 | 平台不静默回BYOK | 同上，用户密文未解密 |
| PG-T14 | SSRF恶意地址拒绝 | IPv4/IPv6/混合DNS/元数据/重定向隔离测试 |
| PG-T15 | DNS检查与连接一致 | 记录网络backend拨号目标、假resolver、TLS身份；无真实内网请求 |
| PG-T16 | 同run不重复结算 | 独立并发与重放，权威账本前后对账 |
| PG-T17 | 重连不重发上游 | 同run事件重放和dispatch计数 |
| PG-T18 | 轮换保留会话 | 版本化解密/原AAD/旧会话/API和失败恢复 |
| PG-T19 | 迁移不丢数据 | 迁移前后哈希、归属、恢复与并发验证 |
| PG-T20 | Owner变更有审计 | 真实敏感命令、MFA/版本/回执/日志无秘密 |

目前本文仅补充合同，全部新增工程能力是否存在及真实验收结果以独立审计报告为准；不能凭本文或文件存在建议发布。
