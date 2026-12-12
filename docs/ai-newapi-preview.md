# NewAPI 真流式预发试运行

- 隔离转发的设计来源：#232 派生草案。本地正式分支从 464a52b 选择性移植，不表示 #231/#232 已合并。
- 保留现有上游和钱包路径。仅为非生产环境、免费预算已开且指定测试用户的指定连接启用。
- 候选仍只支持纯文本，不改供应商适配层或支付域。不要在已有用户使用的连接上开启试验。

## 隔离验收配置

配置下列环境变量，服务令牌只放在部署的秘密管理中。使用专用已启用连接及受限文本模型，
只授权测试用户，维持现有平台/渠道/模型免费预算、用户限制、真实支付关闭。地址必须是部署端
指定的 HTTPS `/v1` 地址；HTTP 仅允许本机 127.0.0.1 模拟夹具。客户端不接受重定向，也不从
用户输入或可编辑的供应商地址读取内部目标。撤销授权后，尚未派发的试运行在工作进程领取时重新验证。

| 变量 | 含义 |
| --- | --- |
| AI_RELAY_PREVIEW_CONNECTION_ID | 专用研时供应商记录 ID，留空关闭 |
| AI_RELAY_PREVIEW_USER_ID | 专用测试账号 ID |
| AI_RELAY_PREVIEW_BASE_URL | 固定地址，含 /v1 |
| AI_RELAY_PREVIEW_API_KEY | NewAPI 专用服务令牌 |
| AI_RELAY_PREVIEW_READ_TIMEOUT_SECONDS | 单次读取等待，默认 30 |
| AI_RELAY_PREVIEW_MAX_OUTPUT | 预发输出上限，默认 2000 |

生产环境即使填了这些值也拒绝使用该试验连接。退出试跑时移除配置，并按部署流程重启。
观察真实浏览器使用同一长提示每组 3 次，比较首字/总时长，另测暖启动和中途断线。不要用
代理层的模拟数据替代上下游及浏览器各段的证据。

## 结算边界

从响应头保存 NewAPI 请求 ID（包括 HTTP 错误），用于已有免费用量对账表；SSE 正文分块
输出，明确结束原因和 [DONE] 都必须存在，403 不映射成用户充值。上游可能补算用量，
默认不信流内 usage；试运行的用户扣费为 0，已派发的调用继续等待独立账单，不当作零供应商成本。
保留相同请求键的本地幂等回放；不自动重试供应商，不承诺用户断开即供应商撤销。
后续上线仍需接独立用量来源、真实供应商证据、全链路浏览器验收和发布授权。


### 合同和重连
这是 Fetch POST，不是浏览器原生 EventSource。事件 id 表示本次响应内的顺序，并未提供 Last-Event-ID 增量回放。刷新/断开只以原 request_id 和 quote_id 取已有终态，不可换新请求键自动发起另一次调用。遇到冲突/未决，先查原收据，不把用户断线等同上游取消。NewAPI 侧关闭透明重试、固定专用本地通道；服务端内部操作号不能充当供应商扣费凭证。主线默认计量与线上付款策略不被这项试验打开。AI_RELAY_PREVIEW_GENERATION_TIMEOUT_SECONDS 默认180，可配置1至600秒，总时限也受单次网络读取唤醒影响。

参考：[WHATWG SSE 事件与重连](https://html.spec.whatwg.org/multipage/server-sent-events.html)、[OpenAI 流式响应](https://platform.openai.com/docs/api-reference/chat-streaming)、[NewAPI 源码](https://github.com/QuantumNous/new-api/tree/04dfcbb7128982d78b63a2ecb15f6d20c7305f44)。外部文档只说明协议，不证明本次部署已具备这些能力。
