# 09 API、同步、幂等与流式接口合同

## API-01 通用契约
REST `/api/v1` 用户与 `/api/v1/owner` 后台独立认证 audience；服务端鉴权而非前端隐藏。UTC ISO8601 带Z，日期 YYYY-MM-DD，学习日按档案时区与历史规则版本；订阅周期按UTC+8合同锚点；房间/活动榜按各自已发布周期时区；金额分与额度整数；UUID等ID字符串；分页 cursor+limit，稳定排序 tie-breaker id；所有写请求支持 Idempotency-Key（涉及金额/AI/同步/确认必需）及 expected_revision/If-Match。成功返回 data、request_id、server_time、revision（适用）；错误 error.code、message、field_errors、retryable、trace_id、current_revision（适用）。敏感不存在/无权限可统一404，认证401，明确权限403，版本/幂等冲突409，语义422，额度不足专用 `QUOTA_INSUFFICIENT`（候选 HTTP402），限流429，模型未就绪503。前端不得按中文错误文案做判断。401自动刷新一次只在命令具备幂等时重放；相同 key 不同语义 hash 409；幂等记录与事务业务结果同存。

## API-02 接口族（最低必备合同；R0/Rn实现前输出完整OpenAPI，禁止空端点）
| 资源 | 方法与路径（省略 /api/v1） | 请求/返回重点 |
|---|---|---|
| 会话 | POST /auth/login, /auth/refresh, /auth/logout; GET /me; POST /auth/password-reset/* | 安全 cookie、会话撤销、主体与权限 |
| 公开配置 | GET /experience, /catalog, /capabilities | 生效版本、模块、价格、依赖理由、服务时间 |
| 目标科目 | GET/POST /goals; PATCH /goals/{id}; /subjects; /exam-nodes | owner、revision、目录与个人数据分离 |
| 任务 | GET/POST /tasks; PATCH /tasks/{id}; POST /tasks/{id}/complete; POST /tasks/batch | title,criteria,subject_id,due_at,estimate_min；状态/版本/事件 |
| 计划 | GET/POST /plans; POST /plans/{id}/preview; /apply | 结构化变更清单、命令回执 |
| 计时 | POST /focus/leases; POST /focus/leases/{id}/heartbeat; POST /focus/sessions/{id}/finish; GET /focus/sessions; POST /focus/conflicts/{id}/resolve | device_id,session_id,fence,pauses,expected_revision；事实与冲突 |
| 错题复习 | GET/POST /mistakes; PATCH /mistakes/{id}; GET /reviews/due; POST /reviews/{occurrence}/result | 图片引用、策略版本、attempt_id |
| 统计 | GET /analytics/learning?from&to&subject_id; GET /analytics/records; POST /exports | 口径、可信/待裁决、水位、job_id |
| 同步 | POST /sync/push; GET /sync/pull?cursor; GET /sync/snapshot | op_id、expected_revision、changes、watermark、cursor_expired |
| AI | POST /ai/quotes; POST /ai/runs; GET /ai/runs/{id}; GET /ai/runs/{id}/events; POST /ai/runs/{id}/cancel | quote/政策、run_id、序号、terminal、usage/receipt |
| 对话 | GET/POST /ai/conversations; GET /ai/conversations/{id}/messages; PATCH/DELETE /ai/conversations/{id} | 历史、分页、本人隔离 |
| 草稿 | GET /ai/proposals/{id}; PATCH /ai/proposals/{id}; POST /ai/proposals/{id}/confirm; POST /ai/proposals/{id}/undo | hash、risk、revision、expires、selected_ids、回执 |
| 商业 | GET /wallet（分范围）、/wallet/buckets、/wallet/ledger, /subscriptions/current; POST /orders/quotes; POST /orders; GET /orders/{id}; POST /orders/{id}/refund-request | 版本、金额/币种、周期、状态、幂等发放 |
| 支付回调 | POST /payments/webhooks/{provider} | 签名验证、原始体、事件唯一；不信浏览器 |
| 房间 | GET/POST /rooms; POST /rooms/{id}/applications; POST /rooms/join-code; POST /rooms/{id}/enter, /leave-presence, /leave-membership; PATCH /rooms/{id}/share-consent | 成员与位置区分；授权范围及版本 |
| 共学 | POST /presence/heartbeat; GET /rooms/{id}/members, /ranking, /messages; POST /rooms/{id}/messages | 心跳设备、隐私、可信排行 |
| 内容 | GET/POST /posts, /resources; POST /resources/{id}/submit; POST /content/{id}/report; PUT /resources/{id}/favorite | 内容版本、审核、授权下载；显式 set 不 toggle |
| 附件 | POST /attachments/init; POST /attachments/{id}/complete; GET /attachments/{id}/download | owner、用途、hash、scan、签名短期或鉴权代理 |
| 设置消息 | GET/PATCH /preferences; GET /notifications; PUT /notifications/{id}/read; POST /data-requests | 个人偏好、通知、隐私与删除流程 |
| 后台配置 | GET/POST /owner/config/drafts; POST /owner/config/{id}/validate, /preview, /publish, /rollback | revision、diff、有效值、原因、二次认证 |
| 后台 AI | CRUD draft /owner/ai/providers, /models, /policies; POST /owner/ai/models/{id}/verify; POST /owner/ai/runs; GET /owner/ai/usage | secret掩码、能力、trace、Owner 不扣钱包 |
| 后台商业 | /owner/skus, /subscriptions, /orders, /refunds, /wallets, /reconciliation; POST /owner/wallets/{id}/adjust | 版本发布、审批、调账原因、账本回执 |
| 后台活动 | GET/POST /owner/campaigns; POST /owner/campaigns/{id}/preview, /publish, /pause | 受众、窗口、预算、政策冲突 |
| 后台治理 | /owner/users, /segments, /moderation, /metrics, /audit, /ops/jobs, /backups | 受权命令、分页、脱敏、指标定义 |

后续扩展试卷/挖空/积分/复试分别按领域提供接口，不沿用 `/v3` 作为业务前缀。每个资源定义完整字段、边界、角色、状态转换、响应示例与测试；上述不是生成的最终 OpenAPI，不得宣称已能自动生成客户端。

## SYNC-01 离线与单一事实
离线支持任务/科目/目标/错题文本及图片草稿/专注记录/复习/收藏意图；支付、订阅、AI线上调用、房间加入/隐私授权、点赞评论正式发布、后台配置与审核仅在线。离线不显示已发布/已支付/已共享成功。账号本地数据库名带主体及环境，切换登录前停止旧队列/取消请求/关闭库，异步响应验证 account generation；明确会话失效不得继续在线写。已认证离线访问的持续时间、安全风险及本地加密按设备能力配置，不宣传浏览器本地存储绝对加密。

同步命令示例（合成）：
```
POST /sync/push
{"device_id":"device-a","operations":[{"op_id":"op-123","entity":"task","entity_id":"task-a","action":"update","expected_revision":3,"schema_version":1,"patch":{"title":"完成极限习题"}}]}
```
本地实体写入+outbox同一 IndexedDB transaction；server以认证 owner 校验命令、允许字段和 schema，通过相同领域应用服务，返回 applied/replayed/conflict/rejected/retryable。候选每 op 原子、按实体依赖顺序执行，返回逐项状态；显式 atomic batch 需要单事务且合同注明，不能把部分成功说成整批成功。幂等保存首次结果，请求 hash 相同重放；旧版本写返回服务端当前值与本地值，不自动 last-write-wins；可自动合并仅在确定字段不冲突且业务允许，正式时长/余额/权限严禁通用合并。删除墓碑推送所有设备；保留期后过旧游标强制全量快照。快照与游标同一致性水位，分页不会跳变更；游标提交有序，服务端只下发本主体/授权数据。同步队列指数退避，重启持久，失败保留，不盲重置本地库；重复上传附件按 hash+owner 去重并在完成后关联。

## API-03 AI 运行示例（合成协议）
```
POST /ai/quotes {"scene":"tasks","input":"生成数学计划","model_mode":"auto"}
-> {"quote_id":"q1","estimated_units":90,"max_units":300,"policy_version":"p7","expires_at":"..."}
POST /ai/runs {"quote_id":"q1","conversation_id":"c1","input":"生成数学计划"}
-> {"run_id":"r1","state":"reserved","events_url":"/api/v1/ai/runs/r1/events"}
GET /ai/runs/r1/events  (Last-Event-ID: r1:2)
id: r1:3
data: {"run_id":"r1","seq":3,"type":"text_delta","data":{"text":"先完成极限"}}

id: r1:4
data: {"run_id":"r1","seq":4,"type":"proposal_ready","data":{"proposal_id":"p1","hash":"..."}}

POST /ai/proposals/p1/confirm {"hash":"...","selected_ids":["item-1"],"expected_revision":1}
-> {"state":"applied","created_ids":["task-a"],"receipt_id":"receipt-1"}
```
quote 与输入/主体/模型范围及各计量用途预算绑定，不能改 body 复用低报价；实际路由发生变更且超预算/授权则要求新报价。事件无秘密，断线只恢复 GET；客户端重连不重发 POST。JSON 示例省略完整公共 envelope，不能原样用于生产。确认的 hash 来自服务端 canonical payload，前端不能自行伪造确认有效性。

认证接口族应覆盖验证码发送/核验、身份绑定与解绑、渠道发现、会话列表/撤销、游客入口与独立 Owner MFA；具体 OpenAPI 尚未冻结。引导草稿/预览/提交接口候选见 R0-02。

R0-03 工作台聚合、体验 manifest 与发布/回滚、沙箱预览接口候选见17；Owner 账号恢复接口候选见18。所有接口仍需统一 OpenAPI、权限矩阵、版本与错误码评审。


Academic Hub 候选读写、版本、导入和事件合同见 [22](22-r0-04-governance.md)。

R0-05 统一命令、AI草稿、版本与重复实例见23/24。

R0-06 专注命令接口族及统一幂等、离线候选、冲突协议见27；通用同步不得绕开权威事实校验。

R0-07正式复习命令必须对occurrence唯一结算及revision检查，通用同步不得覆盖权威复习历史；见31。附件隔离见30。


---

## R0-08 协议（Proposed）
考试单写权/epoch、答案序号、截止及幂等提交；附件隔离与受控访问；卡片复用正式复习唯一结算。所有路径见33–34为候选，禁止把草稿端点当已实现。离线候选不覆盖权威事实。

## R0-09（Proposed）
同一scope、metric_version、as_of、水位及事实版本得一致结果；返回分母、来源、缺失及下钻引用。待同步估计不可直接加至确认量；导出固定快照，AI统一调用并计费。

## R0-10（Proposed）
创建run与流订阅分离，run idempotency及scope校验，seq重放/快照补齐，取消与结算独立，草稿hash/revision/显式确认后走统一命令；SSE UTF-8，终态非EOF推断；见40–41。

## v2.4 API归并约束
本文及专题路径均为候选，不可逐表机械生成不同端点。60列出命令族与命名冲突待冻结；同一命令只能有一个规范operation_id及application service，兼容别名须有显式迁移合同。Owner audience独立；所有范围钱包、授权撤销、版本化确认、离线裁决及真实支付需在正式OpenAPI中逐一追踪。

## v2.5 F1命令事件入口
66为56个核心命令族及对应事件候选，含统一actor/幂等/CAS/receipt与event envelope；F3必须将组合命令拆为明确操作并补齐缺失命令、查询与事件schema，旧路径只是候选映射。不可将此目录当完整OpenAPI。
