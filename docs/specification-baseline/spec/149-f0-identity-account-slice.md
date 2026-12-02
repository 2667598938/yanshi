# 149 身份与账户垂直切片合同
依据远程62、65、66、70、76及v2.7.12/145。AUTH专项证据等级A/B/C/X继续有效，未找到新的明确属于研时的逐项批准原文。所有未核渠道、恢复流程及数值不开放；不把研序参数移入研时。以下是可评审合同，而非安全测试通过。
## 权威和对象授权
principals为主体安全epoch，accounts为普通用户账户，auth_identities为渠道身份，auth_sessions为会话根，refresh_credentials仅凭据族，不替代会话。Owner独立principal与audience及MFA；普通账号关联的同一真人没有Owner权限。设备ID不是身份凭证。未经登录的挑战只绑定经规范化的标识摘要及用途，不能假造principal。
## 命令与提交线性化点
| 合同 | 前置与事务 | 权威成功/异常 |
|---|---|---|
| AUTH-S01 challenge.issue/verify | 注册用途+渠道+policy版本；在真实发送前持久意图；核验锁挑战，按已核尝试策略CAS；秘密只返回适当渠道 | issued非delivered；verified非consumed；用途票据期限单独登记，旧expires_at语义未闭合 |
| AUTH-S02 registration.confirm | TX01 challenge→标识守卫→principal/account→同意→准入核销→receipt/outbox；同意精确当前版本，重新验证策略及唯一身份 | AccountCreated仅建号真实提交产生；重试不得重发秘密、建第二账户或第二礼包；已注册标识冲突防枚举 |
| AUTH-S03 login/refresh | 锁principal及session/credential族；核对audience/device/身份有效性、auth_epoch；刷新轮换与撤销竞态需同一权威守卫 | session_id=auth_sessions.id，刷新不新建会话；refresh协议、cookie/CSRF与重放策略未核 |
| AUTH-S04 bind/replace/unlink | TX02保持有效方式集合锁；先准备保留可信方式及新渠道证明，双身份标识稳定排序后重核；换绑原子替换 | 失败保留旧方式；两个并发解绑不得删光；不因邮箱相同迁移账户 |
| AUTH-S05 recovery | 锁真实recovery_requests、grant、当前凭据及相关session；本人设密、一次消费，Owner不见密码 | reset_completed才产生AccountRecovered；撤旧会话与epoch同提交；无可信渠道独审继续关闭 |
| AUTH-S06 session.revoke | 按会话根授权；锁主体和session/credential族，撤销及epoch提交线性化 | SessionRevoked由真实撤销产生；所有读取、流和后续正式写重新验证当前权限；不等待通知才撤权 |
| AUTH-S07 account deletion | L16 principal_permission→data_request_tombstone→receipt/outbox→stream_head；先限制新访问，后逐域处理 | requested/restricted不等于completed；余额、财务与法定留存分离；终态要求逐域回执与异常归零 |
## 跨事务风险
TX01登记挑战与标识守卫优先、TX02登记principal优先，跨主体标识争用可能产生反序。推荐把涉及全局标识唯一性的操作分为外部证明准备（无业务锁）与提交，提交前确定完整锁集合；候选统一序为已知标识守卫按规范键排序→principal按ID排序→identity/credential→session→receipt/outbox。挑战/意图与标识的实际互斥顺序要独立复核，不能一边持principal等待标识、一边持标识等待principal。此为TX01/02协调提案，不替代此前已登记锁图；需用真实数据库并发验证。权限撤销和应用写采用共同守卫确定线性化点，单纯读取epoch不足以证明TOCTOU安全。外部短信、OAuth、邮件和支付不得在持锁事务中请求。
## 证据门
F0-A01–09继续blocked，待明确研时来源、供应商签约与回执、OTP和密码参数、MFA、第三方回调、独审资格、票据持久化和法定留存。普通账户权利不得计Token或要求AI。任何外部结果unknown进入核对，不把超时当失败或成功。
