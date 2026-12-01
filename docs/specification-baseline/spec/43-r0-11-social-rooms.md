# R0-11 好友、房间与实时共学
状态：R0-11产品原则 Approved；派生工程细则 Proposed；Yanshi（研时），非Yanxu；依FOCUS-D03–07、STAT-D01/02/10、AI-D04–06。全部not_run。
## 旧源码审查
远程c27be87：models/room.py:22/45/61/84/108/122已分房间、成员、状态、申请、消息、目标；presence.py:9/54–77按活跃设备选择房间投影，101–137接收room_id；room.py:298–337固定容量20/50/100、mesh6及另一媒体配置25与VIP门槛；693–740按北京时间和SessionFact.study_date聚合成员全站记录，未限制房间归属；839–932共享后返回院校、年份、科目、精确开始、时长、streak及目标，需字段级授权；RoomView.vue:682/701–721显示院校和排名；room_media.py:1/16/51单worker内存信令，29–33/39/59–81已有成员、Origin及逐消息校验。保留原有成员/状态分离、申请、共享同意及信令鉴权。静态审查未复现故障。
## 关系及匹配
好友双向接受，申请pending→accepted/rejected/canceled/expired；解除、拉黑独立。拉黑禁止双方新申请、私信、定向邀请、推荐及非公开共享；解除拉黑不恢复旧好友/授权。公共房同场仅必要中性名册，不能承诺擦除已公开内容。自愿搭子匹配按用户明确公开的考试类型、科目、可用时段和学习方式筛选；无目标也可用；禁止按精确地理位置、通讯录或敏感画像强制匹配。显示推荐依据，双方同意后才建立关系。关闭立即停止推荐，陌生人私信默认关闭。
## 房间、成员与席位
发现性public/unlisted/private与准入open/request/invite独立；私房未经授权不返回存在性及成员，公开预览仅展示批准的介绍、规则、容量范围。房间类型quiet/text/av（后者另门）；固定、临时及活动房使用统一模板。房主(room_owner)与平台Owner分离，协管权限受限；房主可审核、公告、踢人、转让、解散，不读私人数据。转让须承接者明确接受、事务验证revision/资格；解散撤销位置/邀请/订阅/媒体，保留个人学习。
成员资格、当前共学位置、在线连接、在线席位、计时会话分离。可加入多个房间，但同一时刻一个权威当前位置；多端镜像，显式切换/接管递增position_epoch，旧设备不得抢回。浏览不入房，进入位置不自动计时，退出位置不退成员，退房/被踢/掉线不结束个人学习。固定成员容量不随离线释放，在线容量独立，同账号多端占一个在线席位，媒体容量另限。并发最后名额原子审批、唯一约束；缩容低于现有成员拒绝或显式过渡，禁止静默踢人。邀请码高熵、时效/次数/房间/权限绑定、摘要存储、限速，轮换立即失效，不进日志/AI；踢出后旧码不得绕过。会员到期保留成员/历史，具体新增高级能力限制和降级过渡R0-12核定。
## 实时与归属
连接online/away/stale/offline/hidden与学习idle/focusing/paused/resting分开；30s心跳/90s过期为候选，服务端时间、seq、epoch校验，旧设备离线不覆盖有效新设备。心跳只证明连接；当前专注从受权focus投影，估计不进正式统计。房间榜使用合规已确认有效学习区间∩已确认房间位置区间∩周期∩资格及授权窗口；离开/踢出/超时停止归属，个人计时继续，暂停休息排除。失联保守端点为最后确认心跳（候选，需实测误差），恢复开始新区间，不补造历史。
WSS短时票据、Origin、逐消息/订阅权限、大小频率限制；snapshot(seq,viewer,scope,permission_epoch)+增量，重连补发/重取，旧epoch/跨房事件丢弃。多worker共享连接路由及事件总线、事务outbox，Redis候选仅投影非权威；背压、缓存限额、慢连接断开恢复。按viewer过滤，不全量广播后前端隐藏。撤权阻断新事件并清缓存，不能召回已看到内容。参考OWASP https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html 。
## 音视频独立门
文字先行，规划语音/视频/自选屏幕共享；默认麦克风摄像头共享关闭，加入、刷新、接管不自动开启；主动授权、仅听、按人静音、设备切换、退出。房主可限制发言，不可远程开启设备。退出/失权停止本地track、关闭连接；单纯撤销信令不能保证恶意P2P端停止已建立媒体，强制服务端切断需受控SFU转发另验收。默认不录制/截屏/强制监督，不宣称阻止他人录屏。P2P网络地址风险告知，私密模式候选TURN中继或SFU，不冒充匿名/E2EE。mesh验证上行、CPU、电池、TURN；SFU验证规模、成本、权限和断线；真实NAT、移动端、拒权、网络降级、退出、会话过期测试后才开放，失败降级文字。参考W3C https://www.w3.org/TR/webrtc/ 。
## 实体及接口（候选）
friend_requests, friendships, blocks, match_preferences, rooms, memberships, room_roles, join_requests, invite_grants, presence_devices, room_positions, position_intervals, seat_leases, room_events, media_grants；/social/friends、/friend-requests、/blocks、/rooms/discover、/rooms/{id}/join-requests、/enter、/exit、/transfer、/invite-grants、/snapshot、/presence/heartbeat及WS /realtime。所有写入actor/idempotency/revision，容量事务，学习事实仍归learning。

## v2.1 在线状态补充
SOC-D13（Approved）：每个房间成员卡必须保留在线状态组件；服务端根据有效设备连接、当前房间位置及权限返回online/away/stale/offline/hidden等，学习状态另列。正常授权成员显示真实在线状态，隐私模式显示“隐私中”，缺失/失联显示“待确认”，不得默认离线；房间内外位置不混同，未授权位置不泄露。Studio不得移除、伪造或以会员权益限制在线状态。候选心跳阈值仍待实测。
