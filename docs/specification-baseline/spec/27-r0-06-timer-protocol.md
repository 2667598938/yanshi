# R0-06 时钟、租约、离线恢复与接口契约候选
状态 Proposed；非实现代码；测试均 not_run。
## 1 浏览器约束与策略
浏览器后台节流、系统休眠、进程回收、Wake Lock释放均不可控；PWA worker 生命周期受浏览器管理。参考 MDN [Page Visibility](https://developer.mozilla.org/en-US/docs/Web/API/Page_Visibility_API)、[performance.now](https://developer.mozilla.org/en-US/docs/Web/API/Performance/now)、[Wake Lock](https://developer.mozilla.org/en-US/docs/Web/API/Screen_Wake_Lock_API)、[Offline and background](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Offline_and_background_operation)。不承诺锁屏准点提醒或永不杀后台。显示由时间锚点推导，不通过每秒累加作为权威；联网开始以服务器批准时刻和规则版本为准，客户端保留 monotonic、UTC、最后确认点和不确定度。恢复时对比墙钟、单调钟、服务端时钟，检测跳变/休眠；无法解释差异则要求用户确认有争议区间并降级来源。切换标签不自动暂停，用户可选屏幕常亮；锁屏不证明停止或继续学习。到点逻辑截止与提示实际送达分开，后台恢复不多算。离线且被杀进程的正计时需确认恢复区间，不能静默计数；网页存储清除/配额不足须明示风险，不保证恢复。声音/通知权限按需，禁止为计时强制摄像头、麦克风、键盘监控。
## 2 在线权威
每账户一个 active grant（候选120s TTL/30s heartbeat），数据库事务锁或等价可证明CAS；lease epoch/fence 单调递增且不会因释放、重启或缓存淘汰回零。凭据绑定 user/device/session/fence/auth session，过期或被撤销不能续约。Redis仅优化。主设备可控制；其他设备只读镜像，展示最后确认时间和 stale 状态。接管需明确确认，在线旧会话先按可核验边界封存，用户可选择继续同一会话（仅可核验无冲突区间）或新开一轮；旧 fence 一律拒绝控制/权威结算。离线设备后续提交只作候选自报，不抢主设备，不把已结算区间再计入。租约到期不是自动等同学习结束；到期之后区间无法按在线授权确认。暂停保留主权，按规则超时；休息不保留学习租约，其他设备开新会话后原休息界面不可自动抢回。账号退出/注销、会话撤销/封禁撤销相应授权，不静默上传至新账号。浏览器多标签单写者（Web Locks可用时辅助）+ IndexedDB事务/版本CAS兜底，BroadcastChannel仅通知。
## 3 原子性及重试
本地 checkpoint 和 outbox 绑定账户及 session_id，开始、暂停、恢复、结束先耐久保存；关闭提交在一个本地事务中保存 closed candidate、outbox、清理 active；崩溃重启可重放，不存在只删active未记记录的逻辑窗口。服务器在线 finalize 在同一事务中校验权限、fence、revision、状态、时间区间、规则版本；写最终事实、释放对应租约、写事件/outbox、幂等回执。先查询已结算回执再判旧租约以支持相同请求重试；相同operation_id不同请求体拒绝。事务失败保持可重试。在线拒绝不得被自动降级成成功；网络结果未知按 operation_id 查询。统一普通同步与专注命令，通用记录接口不得修改权威事实/伪造来源。通知、投影、星光冲正异步消费者幂等处理，显示数据水位。开始响应丢失可用原 operation_id 重试取得相同session，不能新建。设备时钟漂移不能改变数据库fence。
## 4 离线与冲突
游客本地专注可用；登录后显式选择真实记录导入，来源 offline/import，独立账户namespace，重复导入稳定 source_id 去重，不导入演示。已认证用户离线保留本地候选；不能声称拥有服务器租约，不能刷新共学在线状态。恢复在线先读取已确认主设备及同步水位。对 accepted/candidate 有效半开区间检查真正重叠，不因暂停墙钟重叠误判。候选与已接受记录冲突时保持已接受事实，候选进入裁决；两个未接受记录冲突时均不纳入可信统计，个人汇总候选也不叠加。禁止以晚到候选自动排除已确认历史（修订若被用户明确批准则重算）。原始候选可选择保留一条、明确裁剪/拆分非重叠段、删除/作废或全部拒绝；展示时间线、来源、版本、最终影响；每次校验全部相关记录revision、授权和无重叠条件。时间修订不自动升级来源。历史只有pauseAccum无法确定分布：迁移标 legacy/uncertain，不编造具体暂停时点，保留旧总时长及原开始日口径独立报告；不混进新切日统计，用户可补充后重算。旧进行中租约不迁移，提示重新开始或补录。
## 5 逻辑实体与命令
| 实体 | 约束 |
|---|---|
| focus_sessions | owner、session_id、mode、rule_version、source、status、revision、task_ref、subject_ref、exam_attempt_ref、clock_quality、end_reason；稳定ID |
| focus_intervals | session_id、seq、kind、start/end、evidence、revision；区间有序、不重叠 |
| timer_leases / owner_epoch | 单owner主权、单调fence、expires_at、auth_session、device |
| focus_revisions / resolutions | 原版本、替代版本、原因、操作者、冲突依据、同意记录 |
| focus_day_slices | session/revision/day/rule_version唯一、有效秒数、统计来源，派生可重建 |
| focus_policy_versions | 模式/上下限、提醒、计量、规则版本、发布范围 |
| focus_outbox / command_receipts | owner+operation_id唯一，请求哈希、结果与事件去重 |
接口族（逻辑候选，最终OpenAPI待冻结）：Start、Heartbeat、Pause、Resume、Finish、Discard、Takeover、RecoverCandidate、ManualLog、Revise、ResolveConflict、List、GetCurrent、Export；全部有稳定错误码（LEASE_CONFLICT、STALE_FENCE、REVISION_CONFLICT、CLOCK_UNCERTAIN、OVERLAP、POLICY_INVALID、AUTH_EXPIRED、STORAGE_FAILED等），用户界面区分错误、空值和待同步。Heartbeat不写新学习会话、不扣费；时长只由事实服务计算。事件 FocusStarted/Paused/Resumed/Closed/Accepted/Revised/Voided/ConflictDetected/Resolved/LeaseChanged；其他领域消费事实或引用，不再创建独立时间记录。
## 6 AI工具
get_current_focus、list_focus、summarize_focus、suggest_focus_plan 为只读/建议；start_focus、pause_focus、resume_focus、finish_focus、link_task、revise_record 为受控命令。用户明确确认后才能执行写操作，绑定当前设备/会话/版本/草稿；AI不得代替用户声明已学习、捏造补录、接管他人、删除冲突记录、将离线变线上。Owner AI查询聚合/告警、生成策略草稿并确认发布；不直接写私有计时。普通业务免费、主动AI按已批准计量、确认不重复扣费。AI故障不能阻止计时或保存。


---
