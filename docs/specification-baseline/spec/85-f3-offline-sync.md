# F3 离线同步
游客IndexedDB独立namespace，本地学习可用；登录后显式导入真实记录。正式用户按account/device/schema隔离；切号清内存/连接，旧未提交队列仍属于原账号。push逐操作op_id/command_key/target/revision/dependencies/registered payload；服务端重验设备、身份、白名单、依赖DAG；逐项applied/replayed/conflict/rejected/dependency_failed/unknown，未知查回执。pull不透明cursor绑定主体、stream、epoch及快照；按提交可见顺序，禁止用预分配sequence当提交水位；返回变化引用/墓碑，正文另鉴权。ACK连续应用且持久后提交，不表示授权。cursor过期/epoch变化先取一致快照及水位，保留未提交队列再重放，不复活旧授权/余额/墓碑。快照下载另鉴权，保留期/配额/批次上限待核。
| 业务 | 离线准入 | 冲突 |
|---|---|---|
| 普通任务创建、标题备注、排期 | 候选白名单 | CAS/显式比较，基线不改 |
| 安全偏好 | 注册字段白名单 | 非关键字段安全合并，隐私/价格禁止 |
| 专注 | 真实候选区间/来源 | 已确认保持，旧fence非权威 |
| 错题/资料/卡片 | 本地草稿，附件ready后同步 | 版本校验 |
| 正式复习 | 候选待裁决 | 唯一正式轮，不自动推进 |
| 严格考试 | 本地候选作答 | 截止/封存不覆盖 |
| 社交、AI、支付、权限、Owner发布 | 禁止离线正式执行 | 联网重新授权/报价 |
初始可设计白名单planning.task.create/edit/reschedule、focus.candidate.submit；其他本地草稿不等于已接受操作；具体payload schema与时间/权限规则未核，sync.push保持关闭。离线隐私撤销显示待同步，不能伪造云端成功。
## v2.7.2补充
四项具体oneOf命令替代通用Registered；CAS位于操作信封。DAG、语义、权限及一致快照未验证，push继续关闭。
