# R0-10 流式协议、计量及故障恢复
状态：R0-10产品原则 Approved；派生工程细则 Proposed；BILL-D01与05既有规则Approved；具体失败计费、额度及价格R0-12核定。
## 41.1 独立状态
run created→authorized→reserved→queued→running→succeeded/failed/canceled/interrupted；interrupted在worker失联时进入reconciling，确认原请求状态后安全终结，不盲目再发。proposal状态独立见40；billing_state not_required/reserved/settlement_pending/settled/released/disputed，不能因回复完成就假设扣费完成。provider_attempt prepared→dispatching→accepted/unknown→streaming→completed/failed/canceled/unknown；记录provider request ID、model、policy、usage、latency、error。tool invocation独立稳定ID，重复读取可缓存当前授权快照；草稿生成幂等，不能由事件重放再执行。worker lease及递增epoch隔离失效worker，重启不重复上游请求。请求发送前持久化attempt与预算；外部请求不持数据库长事务，超时未知成本核对。run终态、消息快照、事件outbox原子写，结算在commerce幂等命令中完成；跨域失败待恢复，不虚假宣告已结算。
## 41.2 流协议
POST /ai/runs（候选，idempotency_key+canonical request hash，主体/授权/预算/会话分支）；GET /ai/runs/{id} 状态及快照；GET /ai/runs/{id}/events?after_seq=... 订阅/重放；POST /ai/runs/{id}/cancel；POST /ai/proposals/{id}/confirm；GET /ai/runs/{id}/receipt。创建与订阅分开：重连不创建新run。事件schema version,run_id,conversation_id,seq,event_id,type,created_at,data；seq单调递增，run内唯一；事件可包含accepted,route_selected,queued,context_summary,tool_started,tool_completed,tool_failed,text_delta,block_completed,citation,proposal_ready,usage_observed,result_completed,run_failed,run_canceled,settlement_updated,heartbeat。heartbeat非业务持久事件可独立传输；终态result事件与settlement_updated可先后，状态分别呈现。未见终态的EOF仅中断；用户取消立即UI标取消中，实际终态由后端确认。工具/草稿块只有完成并schema/业务验证后才能显示可确认按钮；半截JSON不可执行。
服务端先持久化语义事件再发送；至少一次传输，客户端按run_id/seq去重并检测缺口，续订从最后连续seq；超过保留窗口提供已授权快照及snapshot_seq，再增量；不拼接旧分支迟到事件。同run权限撤销立即停止流，刷新同一消息快照。跨设备同一分支生成互斥，另分支可并发但独立预算。代理层禁不必要响应缓冲，keepalive/空闲超时、断网、代理重启验证；SLO候选按D0/D2/工具场景区分，非真实已测承诺。
## 41.3 乱码根因分层及测试
WHATWG SSE https://html.spec.whatwg.org/dev/server-sent-events.html 明确UTF-8、事件边界和Last-Event-ID；应用采用UTF-8完整链：上游原始字节→增量UTF-8解码→适配器事件解析→规范化JSON→数据库Unicode→SSE→浏览器增量TextDecoder→消息blocks→安全Markdown/LaTeX渲染。不能按TCP chunk分别decode、把字节切片当字符、重复JSON解码或全局replace反斜杠/换行。SSE按空行事件边界，CRLF及多data行合并，注释/心跳、BOM及尾部flush、未知字段兼容；非法UTF-8、无效事件/截断JSON明确协议错误，不吞掉字符或偷偷用GBK补救。流结束无完整终态标中断，不合成成功。不同供应商delta按block index/ID合并；累计usage不能每条相加。工具参数流按调用ID累积到完整终态再验证，绝不边流边执行。
数学公式/Markdown/代码分块；部分语法先安全文本，完整块再AST渲染；禁任意HTML/script、危险链接/图片协议；公式采用不可信模式、不执行宏/脚本；代码原文、转义和换行保留。避免逐字重包DOM破坏代理对/组合字符，动画不作为事实；尊重减少动效。定位矩阵：上游原字节是否有效→适配器事件是否正确→数据库内容是否等同→浏览器累积是否一致→渲染文本/公式是否一致；合成测试对中文“研时”、日文、emoji、组合字符、UTF-8每字节切分、CRLF、JSON逃逸、表格、公式、代码、掉线重连、重复/乱序及尾部不完整；检查最终文本/块、刷新和导出一致。记录trace_id、adapter/version、seq、字节长度/hash、解析阶段及错误，不默认记录私人原文；用户显式提交脱敏故障样本。没有实际复现不能断言旧乱码唯一原因。
## 41.4 计量合同
原始供应商usage（exact/estimated/unknown）/local_units/研时Token/实际成本分开。报价绑定actor、route/capabilities、model或授权等价集合、price_policy_version、campaign_version、data_scope、max_units、expiry；用户确认最大扣减，普通非AI不进入计量；D0/D1成功交付正额度低档，接入模型较高档，显式活动免扣。混合run逐项记录meter_event_id+attempt/tool invocation+meter_key唯一，按规则汇总一次；上游缓存/推理是否包含在input/output按协议声明，不重复收费；累计usage取最终可靠值，不能累加所有delta。预算不够先拒绝，不调用外部；中途预计超过预约上限停止或追加显式预算，不能负余额。Owner专用run只计量及成本、独立预算熔断，无用户钱包；普通用户身份不例外。活动结束按接受run快照，紧急停止新run；不得从免费静默切收费。失败、取消、部分交付及未知usage依BILL-07候选规则，平台承担未交付差额，限时核对，不把最大预约当实际消费。重连/重复请求同run返回状态，无二次扣；重新生成新run，明确报价。草稿确认非新AI服务。
合成算例：余额1000，预约上限300，实际低档10+外部120=130，释放170，余额870；同一结算重放余额仍870。若Owner同样操作，记录计量130及实际成本，扣0；非正式价格。并发预约需锁钱包及有效桶、不可为负；账本由commerce唯一拥有，AI不能直接调余额。
## 41.5 安全、监控与保留
权限、引用和事件缓存键含actor/tenant/role、conversation/run、scope/version；敏感日志脱敏，凭据只适配器可访问，用户不得选择任意外部base URL。监控成功/失败/部分交付、首事件延迟、首字延迟、工具正确率、路由占比、重复上游风险、流中断、重连恢复率、协议错误、结算积压与用量差异、成本及活动预算；分母和水位明确。事件/聊天/附件/审计保留期限及删除策略待R0-14，禁止无限保留私密内容；删除后不允许恢复旧快照绕过权限。

## 2026-12-05 Personal 独立审计增量（历史原文保留）

Run/Attempt/用量观察记录来源与连接/凭据/策略版本；BYOK直接上游费不能算平台采购成本。未知usage不当0，累计usage不逐delta相加，重连不dispatch新请求。同一权威钱包预约/结算，无第二钱包；BYOK服务费细则未批准。

详细合同及状态：[AI Provider Governance v0.1](AI-PROVIDER-GOVERNANCE-SUPPLEMENT.md)。当前基线 main `09e48c99d36a0751942c2e17d1e9bcd209fa4572`；不代表业务实现、迁移或真实验收通过。
