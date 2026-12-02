# F3-D 10项消费缺口与97事件边界深化
源 f19df568d04da287dcc69a6975970c342a8dfb3d；基于100、108、97事件机器目录与实际SessionRevoked等payload。未修改80旧/17新Schema，所有消费者均未启用。业务键与Inbox传输键分别处理。

| 事件 | 消费者 | 业务效果键候选 | 权威来源 | 乱序/失败恢复 |
|---|---|---|---|---|
| SessionRevoked | social.presence | session_id + auth_epoch + connection_id | auth_sessions.id/auth_epoch；连接注册表枚举实际session连接，CAS关闭匹配旧epoch；只处理该会话 | 撤权已经同步生效；断线失败可重扫旧epoch，不能关闭同账号新会话 |
| FocusLeaseGranted | social.focus_status | session_id + fence + viewer_scope_key（投影主键仍是受权scope+session） | 当前focus_sessions/focus_leases；仅用事件触发重读；viewer授权与position当前有效性另验 | 旧fence不得覆盖新镜像；失败重读当前状态，不推迟权限门 |
| FocusSegmentChanged | social.focus_status | session_id + aggregate_revision + event_id + viewer_scope_key（事件水位；不是第二学习事实） | focus_sessions当前revision与授权投影；同revision多事件按event_id，必要时重读完整聚合 | 乱序重读最新，取消/结束不伪造在线；隐私撤销优先 |
| ContentReviewDecided | operations.moderation_queue | publication_version_id + review_slot（待办唯一）；decision_id/revision作为更新条件 | 现有payload仅aggregate_ref/revision/change_kind；须注册aggregate_kind明确审核对象；从真实moderation_decisions解析decision_id与固定版本 | 更新已存在待办而非新建重复工单；审核通过非发布；缺decision证据隔离 |
| CampaignActivated | operations.campaign_monitor | campaign_version_id + monitor_rule_key + window_key（监测目标） | 从当前campaign_versions及campaign_budgets读取真实规则与窗口；旧aggregate_ref需确认是版本ID | 重复激活不扩大预算；旧活动事件不覆盖新激活状态；缺窗口规则阻断 |
| ReleaseActivated | 注册分发 | release_id + manifest_hash + dependency_key + consumer_key | M13不可变依赖清单与实际注册消费者；按批准manifest展开；唯一每依赖/消费者任务；校验当前active pointer | 未知/未注册消费者不允许提前发布；消费重试只刷新缓存/派生，不能再激活一次 |
| ReleaseRolledBack | 注册分发 | new_release_id + manifest_hash + dependency_key + consumer_key | 回滚是新兼容release激活；现aggregate_ref最小payload缺new_release_id/manifest_hash明确绑定，须扩展候选 | 只对当前已激活新版本刷新；旧版本不得恢复账本、墓碑及撤权；缺绑定隔离 |
| RoomJoinRequested | operations.room_queue | room_id + request_id + review_slot（待办唯一） | room_join_requests真实pending且房主/协管当前可审核；重读request revision | 撤回/拒绝后关闭待办；同request重复事件不重复建待办，不自动激活成员 |
| ReviewCyclePaused | notification.review_reminder | account_id + source_kind(review_occurrence) + occurrence_id + reminder_slot（现reminder_jobs.occurrence_key编码slot） | 按cycle_id当前scope及cycle revision，枚举真实未结算occurrences；暂停取消/挂起旧job，保留原due | 迟到暂停事件若已恢复须重读当前cycle；不重造轮次，不发送已禁用提醒 |
| ReviewCycleResumed | notification.review_reminder | account_id + source_kind(review_occurrence) + occurrence_id + reminder_slot（同上） | 按cycle当前状态及occurrence当前due重算既有job；策略和实际投递授权分离 | 旧提醒重算不得重复发送；不自动修改原due；若已暂停则不调度 |

## 处理原则
投影行键保持稳定；事件revision、fence及event_id仅作版本或处理水位，不将每个版本变成一条业务事实。reminder_jobs以现有(account_id,source_kind,source_ref,occurrence_key)唯一键承载稳定提醒slot；更新时保留原提醒身份，真实外部投递另有投递意图，不能仅按事件id重复通知。通知模板或配置版本变化不自动创造新的业务通知资格。
ReleaseActivated/RolledBack目前仍缺实际domain依赖注册和每域消费键；上述是展开规则，不是已经注册的消费者。ContentReviewDecided、CampaignActivated、ReleaseRolledBack的旧最小payload仍需类型化来源校验，不能猜aggregate_ref含义。EventConsumed只记录观测，拟移出业务Outbox，待批准；不得再次生产同名业务事件。
所有效果/消息ACK及外部查询策略依84/100，实际锁图、重试次数及业务fixture均not_run。97个事件全部保留，未宣称payload全量闭合。
