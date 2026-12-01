# F3 实时通信协议
[帧JSON Schema](../contracts/realtime.schema.json)。17种SSE、14种WS类型候选，非完整AsyncAPI。HTTP命令唯一权威写；用户/Owner连接独立。短时单次ticket持久化、Origin和epoch方案待核，WS暂不启用；媒体独立发布门默认关闭。
SSE GET /ai/runs/{run_id}/events，Owner独立路径；UTF-8 text/event-stream，id=run内seq十进制字符串，data=JSON，Last-Event-ID/after_seq同时存在须一致；从最后连续seq重放。先持久再发送，心跳注释不推进游标，窗口过期授权snapshot+snapshot_seq；EOF无终态为中断，result_completed与settlement_updated独立。fetch流Bearer或核定同源方案，禁止长期token URL；原生EventSource不能自定义Authorization。增量解码字节拆分/CRLF/BOM/多data行/组合字符，不用全局替换乱码；完整工具参数验证后执行。撤权即阻断，账号切换关闭。
| SSE type | data |
|---|---|
| accepted | run_id:u |
| route_selected | route_class:s model_version_id:u? |
| queued | run_id:u |
| context_summary | refs:@ContextRef[] |
| tool_started | call_key:s tool_key:s |
| tool_completed | call_key:s result_ref:s? |
| tool_failed | call_key:s code:s |
| text_delta | block_id:s delta:s |
| block_completed | block_id:s kind:s |
| citation | block_id:s source:@Fact |
| proposal_ready | proposal_id:u version_id:u hash:s |
| usage_observed | meter_key:s quantity:n~ certainty:s |
| result_completed | message_id:u |
| run_failed | code:s |
| run_canceled | reason:s |
| settlement_updated | billing_state:s charged_tokens:l~ |
| snapshot | snapshot_seq:l run:@Run blocks:@Block[] |
WS候选wss /api/v1/realtime/ws及独立Owner路径；短时ticket首帧认证，Origin/设备/epoch、未认证超时及背压待核。只读订阅、ping、ack；每topic独立seq，丢包/过期用HTTP快照续订。viewer过滤房间状态，不广播私人原始连接；hidden显示隐私中，stale/缺失待确认，连接失效不停止专注，成员/位置/在线席位/媒体独立；消息只推引用，正文另鉴权。降级轮询显示最后确认时间，不假在线。Owner票据和告警topic待补。
| WS type | 字段 |
|---|---|
| authenticate | ticket:s |
| subscribe | topic:s resource_id:u? after_seq:l? |
| unsubscribe | subscription_id:u |
| ping | nonce:s |
| ack | subscription_id:u seq:l |
| subscribed | subscription_id:u snapshot_required:b |
| pong | nonce:s server_now:t |
| room_presence | subscription_id:u seq:l members:@Member[] |
| focus_mirror | subscription_id:u seq:l session:@Focus~ |
| message_available | subscription_id:u seq:l thread_id:u message_id:u |
| manifest_changed | subscription_id:u seq:l version:l |
| permission_revoked | subscription_id:u reason:s |
| resync_required | subscription_id:u reason:s |
| error | code:s trace_id:s |
## v2.7.2补充
SSE固定候选schema_version=1，增加snapshot_required；WS增加authenticated帧和独立Owner票据入口，未认证不订阅。仍受票据及撤权阻断。
