# R0-10 工具注册、受控执行、上下文及记忆
状态：R0-10产品原则 Approved；派生工程细则 Proposed；已批准HOME-D06、BILL-D01、STAT-D08、EXM-D02保持不变。
## 40.1 工具不是裸CRUD
工具登记 tool_id/version,domain,actor_type,scope,permission,read_or_proposal,risk,input/output_schema,required_context,max_rows,egress,sensitivity,meter_key,timeout,idempotency,confirmation_policy,allowed_states,errors,owner,enabled。认证主体由服务端注入，模型无权指定其他user_id；每次实际读取及确认重新鉴权（不是仅会话开头）。返回稳定ID、字段级数据、来源、版本、as_of、水位、缺失、分页和可解释错误，不返回无关隐私。Owner只能看已授权聚合、审核内容及脱敏诊断；用户与Owner工具命名空间隔离。工具定义暴露最小必要子集，未注册/禁用/权限不明拒绝。模型的JSON Schema约束只保证结构候选，不替代业务校验。禁止任意SQL、Shell、任意HTTP请求、DOM操作、账号密码/密钥/支付凭据读取及修改；禁止跨账户冒用、直接改账本、绕过严格模考。
| 域 | 读取候选 | 草稿候选（确认后领域命令） |
|---|---|---|
| 系统 | time.now, capabilities.list | 无 |
| 目标/院校 | goals.get, catalog.search/compare | goals.change.propose |
| 计划任务 | plans.get, tasks.list/get, calendar.free_slots | tasks.create/reschedule/complete/cancel.propose, plan.adjust.propose |
| 专注 | focus.current/history | focus.start/pause/end.propose；不得伪造时间 |
| 复习错题 | mistakes.search, review.due/history | mistakes.capture/edit.propose, review.plan.propose；不伪造结算 |
| 试卷 | papers.list, attempts.summary | exams.prepare.propose, scores.suggest, redo.plan.propose；严格模考拒本场答案 |
| 资料背诵 | materials.search/read_selection, cloze.list | notes.save.propose, cloze.create.propose |
| 统计 | analytics.summary/compare/evidence.list | report.propose, plan.adjust.propose |
| 共学 | social.my_status/authorized_content | share/post.propose；公开发送二次确认 |
| 商业 | wallet.summary, orders.mine | 仅购买/退款页面引导，不执行扣款 |
| 设置 | preferences.get | preferences.change.propose，安全身份操作除外 |
| Owner | owner.metrics, provider.health, policy.diff, moderation.queue | owner.policy/campaign/studio/moderation.propose；发布经后台审批及MFA |
工具清单为候选能力合同，不代表每个工具已实现；后续域新增功能必须登记可读能力、是否可写、拒绝原因与验收，不通过任意通用编辑器补洞。读工具返回证据，写工具只创建草稿；业务命令必须使用相同application service。严格模考在服务端按主体当前考试状态及试题范围禁本场答疑，全部AI入口共用检查；不宣称可阻止其他网站作弊。
## 40.2 确认状态机
proposal draft→ready→confirmed→executing→applied/partial/conflict/failed；expired/rejected/canceled及undone为独立合法终态/补偿事件。草稿含proposal_id、actor、run_id、tool_version、对象ID及revision、变化前后、影响范围、风险、依赖、expiry、canonical hash。模型生成的文本不具授权。预览可编辑/勾选，后端重校验并生成新hash；确认明确绑定该版本/对象/影响范围，候选30min；自然语言“差不多”“好的”不视作批量写确认。UI按钮发认证命令，服务端校验主体、权限、考试状态、hash、revision、幂等、硬约束、必要MFA。并发修改返回冲突及diff，不静默覆盖；重复确认返回原回执。一个原子组全部成功或全回滚；独立组允许部分成功但逐项回执、失败重试仅针对未成功组；不能用旧草稿重试成功项。已生成草稿确认不再收费，余额用尽不影响有效普通提交；失权则拒绝。取消未执行草稿不影响事实；撤销仅对可补偿、未被后续修改/完成对象，检查版本及依赖，保留历史。已发生交易、考试交卷、历史学习事实不通过通用撤销改写。高风险Owner操作只能通过专门后台工作流、二次验证、审计及必要复核。
## 40.3 上下文构造
分离系统/开发者规则、工具schema、当前用户消息、会话历史、显式业务选择、实时工具结果、检索文本、用户记忆。所有文件/网页/工具返回内容是不可信数据，不因出现“系统指令”提升权限；隔离指令和数据，工具执行在服务端独立授权，必要时无工具解析沙箱。采用结构化对象逐条选择、截断摘要标来源，禁止截断序列化JSON中途导致结构失真。预算按目标模型tokenizer或保守估算，预留系统、工具、输出及推理预算；不足分页/摘要/询问，不自动送全库。上下文有scope、consent_id、snapshot、selected_refs、omitted_count、expiry；实时事实必须调用业务工具，旧聊天/记忆不覆盖新事实。更换页面只改变本轮选择，不擅自迁移权限。文件原文/图片发送接入模型前说明范围、供应商及目的；拒绝外发仍可本地操作。跨模型切换重新核验数据边界与预算，模型特有中间状态不强塞其他协议。普通对话、公式/代码、图片/PDF、引用、长文等按已验证能力选择；图片原件与OCR/解析独立，选区页码版本可追溯；外链抓取受SSRF/权限限制。
## 40.4 会话与记忆
conversation及message持久化，message以blocks存text/math/code/citation/attachment/tool_summary/proposal/receipt等类型；历史记录与正式业务事实独立。支持新对话、改名、搜索、归档、删除、导出、分支、编辑重问（新run）、重新生成（新run，保留原回答）；同run重连不新收费。用户可把页面上下文发往当前会话或新会话，预览范围。多端同步消息顺序，同一分支首发建议单活跃生成run，其他设备只读或显式停止；不同分支可在预算内并发。记忆分层：当轮临时上下文、会话摘要、用户主动保存的偏好、业务事实引用。长期记忆首期建议明确用户同意、可查看编辑删除、可关闭、来源及更新时间、过期；不自动记录密钥、敏感数据或私人内容用于训练。摘要为派生信息，不成为权威数据，不把模型臆测写入记忆；业务事实永远从领域查询。删除源内容时使派生摘要、向量索引、缓存及共享引用失效并按保留政策清理，删除后不得复活；不承诺召回已交付上游数据或下载副本。Owner不默认读用户聊天和记忆；质量评估使用合成或明确授权脱敏样本。
## 40.5 安全与质量
参考OWASP Prompt Injection https://genai.owasp.org/llm2026/llm012026-prompt-injection/ 与 Excessive Agency https://genai.owasp.org/llm2026/llm032026-excessive-agency/；提示词过滤不能保证安全，权限/确认/预算/出站约束才是边界。测试伪造主体、附件间接注入、跨租户引用、删除后缓存、用户取消授权、模型伪造工具成功、混合命令与含糊确认；不以拒绝所有命令为通过。