# Personal 原项目 AI 独立审计 R1
日期：2026-12-05。审计基线／被审查业务源码 SHA：`09e48c99d36a0751942c2e17d1e9bcd209fa4572`。规范：Specification Baseline v2.7、已批准增量与本轮 Provider Governance v0.1 Proposed。
审查方：Codex Personal；实施方：Codex Business。当前未取得可明确归属本轮 Business 交付的新增候选 SHA，因此本报告审查 main，不把旧修复分支或以前自己参与开发的提交冒充独立审计通过。

## 范围、取证与限制
通过 GitHub 固定SHA读取文件；在独立审计分支仅修改规范、独立测试与审计CI，不修改 server/app 核心业务、web 业务、数据库迁移或 main。不恢复旧 Cloud 工作区/持续任务，不使用 dev、glm-c5、rebuild 作为实现源。未访问生产数据或真实API Key。
本文件创建时为静态审计及独立测试准备阶段；运行结果以本分支 Personal AI Independent Audit 的实际 head SHA、JUnit、results.json、pytest.log和SHA256SUMS为准。未跑不能叫pass；skipped是blocked依赖。CI绿也不代表所有功能已验收。
全部新增工程细则不自动Approved。AI-D02原文不变；AI-D13仅Proposed，BYOK服务费率、权限合并及F2/F3字段未冻结。禁止整体生成候选DDL、重建Runtime/账户/钱包。

## 要求→现有代码→差距→独立验收依据
所有源码链接均以基线SHA为准；下列是功能/契约映射，不是仅按文件存在判完成。
| 范围／规范 | 现有真实行为 | 实际差距／状态 | 验收依据 |
|---|---|---|---|
| Provider；AI-D02、39.4 | services/ai.py有17项注册表；AiSettingsView.vue另有手工目录；schemas/ai.py只允许10项 | 部分实现；7项已注册供应商被参数层拒绝，前后端无单一目录 | PG-T01动态比较两DTO；PG-T02非法项必须拒绝 |
| AI Key；SEC-01 | ai_key.py AES-256-GCM、随机nonce、user_id AAD；routers/ai.py自取认证uid、返回掩码 | 本人密文/掩码有实现；无平台/个人密钥命名空间或版本化主密钥轮换；生产仍可JWT回退 | PG-T07 API/AAD；SEC生产密钥启动测试；PG-T18完整轮换blocked |
| Catalog；39.4、42 AI10-T06/07/08 | /models真实获取、部分分页、5000去重上限、缓存含uid/provider/base/key | 目录能力缺证据等级、连接身份与版本；交替游标可无限拉；无总字节/页/时间预算 | PG-T10跨账号缓存；PG-T11验证工作流缺失blocked；补充CAT测试候选 |
| Gateway；AI-D01/03、39.2 | chat、stream、识题共用prepare_chat；Agent另HTTP调用，maintenance另刷新 | 未具备统一source/mode/模型权限/报价路由/Run；不能宣称已有平台Gateway | PG-T12/13受控来源回退、PG-T16/17待实际Business契约 |
| Owner AI；OWN-06、AI-D11 | AdminView有原站点管理，用户Key端点按学习User归属 | 独立平台连接、Owner模型发布/能力证据/预算及专用命令未见闭环 | PG-T08/09/20当前blocked，不拿普通admin模拟独立Owner |
| BYOK；原AI-D02与ProposedAI-D13 | 配置本人Key、读掩码/删Key和历史会话保留；require_ai_setup直接放行 | 无byok_enabled及资格/白名单/并发治理；UserAIKey以user_id为PK，仅单连接 | PG-T03/05新治理差距；PG-T04/06待Business实现，关闭仍须读历史/删Key |
| 计量预算；BILL-D01、05、41.4 | AIUsageDaily请求预占/成功失败数；billing.py按免费/授权/VIP次数档 | 不是Token钱包；VIP分支limit=None；finish可重复累加，无Run唯一结算；unknown汇总成0风险 | 不声称发生真实资金重复扣款；PG-T16/17blocked，待权威账本及Run对账 |
| 流；AI-D09、41 | SSE delta/done/error，异常保存interrupted，conversation busy/request_token互斥 | 无持久seq/run事件订阅重放、重连不重发的证据；终态与结算未分离为权威事实 | 复用前须独立UTF8/断流/双端/取消测试；本轮不承接Business既有测试报告 |
| Agent；AI-D04/05/06、39/40 | 已有本人只读工具、schema、3轮/6工具/120秒、草稿不直接写库 | 应保留；没有统一连接/源授权/逐attempt预算，HTTP出口仍普通hostname | PG-T15跨入口后续扩展；不能把有限轮数当完整Gateway |
| 权限与SSRF；10 SEC-01、81 | 逐用户Key/会话；生产HTTPS/443；DNS任一非公网拒绝；trust_env=False、默认不跟跳转 | DNS检查未绑定实际连接，async路由中同步getaddrinfo；平台/个人/Owner新权限矩阵未实现 | PG-T14私网/混合DNS/重定向；PG-T15网络backend观察，不连接内网 |

## 缺陷与修复交接
### PER-F01／High：DNS校验与实际连接分离
证据：services/outbound.py L10–48解析后返回原URL；services/ai.py L733–743、ai_agent.py L377–383及maintenance.py L94–105又按hostname交给HTTPX。检查到的IP未传给拨号层。
独立复现：用假resolver给公网分类地址，在HTTPcore网络backend记录拨号参数并在开socket前抛ConnectError；断言拨号目标应是获准地址。若仍收到hostname则证明二次目的地选择未绑定。**不是生产DNS重绑定成功、元数据读取或Key泄漏的演示**。
建议Business统一pinning transport／受控egress proxy，保留TLS SNI与证书hostname、每次连接与逐跳策略；覆盖目录、聊天、流、Agent及维护。当前复测：待实际CI结果。

### PER-F02／High（缺配置时）：生产加密可回退JWT
证据：routers/ai.py L150–151；main.py L42–51只强制JWT secret。原AAD仅user_id，密文格式无key版本。
独立复现：临时SQLite、production设置、合成JWT、空AI_KEY_ENC_SECRET，调用create_app（不启动lifespan/任何真实服务）；要求启动拒绝。建议明确独立主密钥、版本化keyring、保留旧AAD/密文，再逐条重加密及回读；不能先轮换JWT损坏旧Key。
复测：新主密钥配置和实际轮换/旧会话工作流另行验收，不能用AES原语往返当作完整轮换通过。

### PER-F03／Medium：供应商注册/schema不一致
证据：services/ai.py注册集合与schemas/ai.py Provider Literal比较。缺失项由独立测试自动给出，不写死供应商数量。
建议Business让注册表、DTO及UI派生自同一权威源，未知项继续拒绝。当前非“供应商API已真实可用”的结论。

### PER-F04／Medium：模型目录无界分页和同步DNS
证据：services/ai.py L737–769只比较上一个cursor，去重模型数不增长时不能触发5000上限；routers/ai.py L320–342持有目录锁，DNS在用户限速前执行。
建议Business限制总页/时间/响应字节、记所有cursor，异步有界解析。若已有候选修复，直接给实际SHA进行复测，不重复开发。

### PER-G01／Release blocker：新双通道治理与计量尚未完成
这部分是按批准平台主路径及新AI-D13提案识别的能力缺口，不能冒充原软件已发生经济损失或已违反新增获批费率。需Business提交平台/个人连接、权限、Run/报价/预算/结算的实际版本；普通付费模型不得在权威结算缺失时开放。
旧Key和历史会话不可因此删除。有限Owner内部测试也有预算，不用无限VIP例外绕过。

## 已发现的正向边界（静态，仍需CI）
密文按用户AAD认证；个人Key读写取当前认证UID；返回掩码，不返回key_cipher。更换provider/base要求新Key。缓存摘要含用户及Key，未发现这条路径可跨账号直接读取。生产非公网校验与redirects默认关闭有真实代码。以上不等于平台凭据、所有对象、日志/导出或轮换已全面通过。

## 20项用例与缺失依赖
PG-T01/02/03/05/07/10/14/15有独立可运行基线测试；PG-T18仅加密原语有可运行子测试。PG-T04/06/08/09/11/12/13/16/17/18-full/19/20明确blocked，等待实际业务/迁移SHA，不造端点或模拟成功。
原子测试数不等于20功能通过数；通过子项记passed_scoped，任何完整项有未验依赖不升级为通过。真实模型能力、真实收费、数据库迁移、完整Key轮换和真实设备均未完成本轮验收。

实际命令：`cd server && python -m pytest app/tests/personal_ai -q -ra --junitxml=personal-ai-junit.xml`。执行位置：独立GitHub Actions runner，使用requirements.lock、临时合成库和MockTransport/截断socket调用。最终退出码、计数和逐项结果由record_results.py读取真实JUnit生成，不由报告作者填写猜值。

## 审查文件与证据
规范12份：ENGINEERING-INDEX、README、04、05、06、10、16、39、41、42、72、81；补充保留旧PRD、implementation-status和13-handoff历史冲突。
代码重点：services/ai.py、routers/ai.py、models/ai.py、schemas/ai.py、ai_key.py、outbound.py、ai_usage.py、ai_agent.py、billing.py、config.py、main.py、errors.py；前端AiSettingsView/AdminView/api接口。每份基线blob SHA见SOURCE-REVIEW.json；执行产物内SHA-256另固定本分支变更清单和测试日志/XML/结果。
未声称整仓或所有前端交互完整读审、全套契约/迁移/并发已运行。架构/钱包/Key/DNS需关键复核完成方可建议发布，当前建议不进入下一发布阶段。

## Business交叉审计协议
提交需提供实际head SHA、base SHA、变更清单/迁移/API合同/配置依赖。Personal读取全部变更并对比任务范围，单独跑独立测试，把失败挂到缺陷ID；修复后用新SHA复测，不继承旧报告pass。超范围改动单列，不擅自替Business修核心业务或默许main合并。当前未取得本轮Business新增提交，不把个人旧修复成果当Business交付。

## 模型调度与实际消耗
| task_id | 执行配置 | 类型／选择理由 | 升级 | 实际消耗 |
|---|---|---|---|---|
| PER-CONTROL | 当前用户选择的主模型；具体运行ID未由接口暴露 | 架构、最终风险判断与集成 | 无手动换模型 | 未提供 |
| PER-CONTRACT-01 | 工具接受gpt-6.2-sol覆盖配置；未提供额外运行证明 | 常规规范/API/计量合同对账 | 无 | 未提供 |
| PER-SEC-01 | 工具接受gpt-6.2-astra覆盖配置；未提供额外运行证明 | 核心安全独立复核、网络backend测试设计 | 直接按高风险选用 | 未提供 |
| PER-LEGACY-01 | 工具接受gpt-6-luna覆盖配置；未提供额外运行证明 | 文件/历史描述对账，低风险经济模型 | 无 | 未提供 |
同一代理只领取不同的顺序子任务，不为省额度反复复制相同审计。模型覆盖接口可用；未编造后端模型证明、token数量、费用或折扣。刚才错误Business角色的旧Cloud只读子任务已中断，其结果不作为本轮独立审计证据。
