# AUTH-D09 · Owner 协助账号密码重置
日期2026-12-01；Owner可协助重置密码已 Approved，具体恢复方式 HOME-D08 Approved（有效期、人工核验证据等细则待定）。与AUTH-D05不强制手机、AUTH-D08独立后台MFA兼容。旧项目有 /api/v1/admin/members/{uid}/reset-password，直接按管理员输入修改哈希、token_version加1、写审计；新方案不是删除重置能力，而是替换风险较高的默认流程。未执行旧接口或新流程测试。

## 1 权限与用户场景
Owner用户详情→账号安全→协助重置密码。支持已有密码凭据的账号忘记密码、疑似被盗后恢复、有已验证邮箱或手机的用户自助失败。无密码第三方/Passkey账号显示“恢复登录方式”，不得凭后台操作自动植入密码而绕开原验证；确认用户身份后可在正常认证流程建立新密码（另审）。第三方平台的密码由该平台管理，研时不得承诺重置微信/Google等密码。Owner后台账号恢复独立，不走普通用户恢复端点。无有效恢复渠道时转人工核验；无法可靠验证则拒绝，不要求所有用户绑定手机。Owner本人MFA只证明操作者，不证明目标用户身份。

## 2 候选默认流程
1 查找 user_id（脱敏邮箱/昵称/账号状态辅助核对），显示绑定方式、密码凭据是否存在、风险和工单历史；不可显示密码/哈希/恢复凭证。
2 创建恢复工单，填写原因、用户请求来源、选定已有验证渠道、影响说明。禁止随意输入一个新邮箱作为恢复目的地；禁止改变绑定方式与重置一步完成。
3 校验权限 auth.recovery.initiate、独立后台会话及近期MFA，限制频率和预算，记录审计。普通自助恢复接口避免账号枚举；目标账号锁定、敏感风险走安全流程。
4 服务端生成高熵、一次性、限时、用途/账号/工单绑定的恢复凭证，仅向已验证渠道送达；数据库仅保存安全摘要和状态，不在Owner界面、日志、AI、URL分析或工单中显示明文；传输HTTPS，链接使用可信域，恢复页no-referrer，禁止第三方分析脚本收集凭证。候选有效期15分钟，具体TTL/限流策略由认证专题冻结。
5 用户凭有效恢复凭证进入仅允许设置密码的受限会话；按密码规则设置只有用户知道的新密码，不自动登录。服务器原子消费凭证、写密码哈希、撤销全部旧会话/刷新令牌及其他恢复凭证，写事件与审计；并发仅一次成功。发通知到原已验证渠道；通知失败不反向撤销已提交密码变化，进入重试队列。
6 Owner只看到已创建/已发送/失败/待用户完成/已完成/过期/撤销及回执，不见新密码、不获得用户会话。恢复未完成前不改原密码或撤销会话（疑似入侵时独立受权冻结/撤销流程）。工单可撤销未消费凭证或重新发起（旧凭证失效），重新发送限流。
7 用户所有渠道失效时另建身份恢复工单，评估已有会话、原已验证凭据、可靠历史证明等最小化证据；不依赖公开资料/昵称/手机号单一证明，不强制上传身份证，不把可猜测订单信息单独作为认证。高风险恢复采用额外审核/冷静期候选；单Owner部署需另定可验证的独立凭据及审核方案，不假装存在第二管理员。证据不足拒绝；一旦通过发受限一次性恢复资格而非管理员直接设置永久密码，用户建立新可验证方式及凭据；通知原渠道，保留争议申诉及审计。人工核验标准、证据期限、独立审核机制未冻结，不先上线不安全例外。
参考 OWASP Forgot Password Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html 和 Session Management Cheat Sheet https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html 。管理员触发流程、TTL和工单要求为研时候选设计，并非外部标准逐条要求。

## 3 状态与契约
工单 requested→verified/needs_review→credential_issued→completed；或 expired/revoked/rejected/failed。发送状态独立 queued/sent/failed，sent不等于用户收到；凭证 issued/consumed/expired/revoked。完成事务写认证版本、凭据消费、会话失效、审计/outbox；事件 auth.password_reset_completed 只引用user_id、request_id、时间、原因类别，无密码、token或私密证据。恢复流程不改变学习记录、余额、会员、目标或绑定关系（人工恢复另经绑定授权）；用户可重新登录后恢复学习。计时/离线队列保留原数据，旧会话拒绝新同步，重新认证后按所属用户/冲突规则提交，不因恢复把记录串给他人。
复用 account_recovery_requests、verification_challenges、auth_credentials、user_sessions、admin_sessions、audit_events；必要字段包括 request_id, target_user_id, initiating_admin_id, verified_channel_ref, purpose, status, evidence_ref, expires_at, credential_digest, used_at, revision, audit_ref；私密证据隔离加密、按目的限时保存，具体ERD待冻结。接口候选：POST /owner/users/{id}/recovery-requests（原因、渠道引用、MFA、幂等键）；GET /owner/recovery-requests/{id}（脱敏状态）；POST .../revoke 或 resend（版本与限流）；POST /auth/recovery/verify（受限会话）；POST /auth/recovery/complete（新密码、受限凭据、幂等/原子消费）。不得把恢复凭证放在普通登录token或任何可调用其它API的scope中。AI可解释恢复规则、查脱敏工单状态、准备工单草稿；不能执行签发或核验身份、设置密码、读取凭证。权限分 auth.recovery.read/initiate/revoke/review 与普通user.write；逐请求鉴权、最小权限。敏感操作普通业务不扣Token，Owner AI仅统计消耗。

## 4 Owner UI候选
用户详情“安全与登录”展示已绑定渠道掩码、最近登录/设备状态、是否有密码、恢复工单时间线；主操作“协助重置密码”，辅助“撤销会话”（独立）；弹窗/抽屉三步：核对目标和原因→选择已有恢复渠道/人工审查→MFA确认，显示明确影响与发送回执。不可提供管理员明文新密码输入框、复制用户恢复链接、登录为此用户按钮。展示配送失败、重复请求、已过期、已完成、无验证渠道、账号非密码登录及权限不足状态；失败保留合法工单草稿，重新发起明确失效旧凭证。用户端密码设置页只接收受限凭证、两次输入新密码、成功后返回登录并提示旧会话失效；无效/过期/撤销统一安全提示与重新申请路径。

## 5 验收（not_run）
| ID | 通过条件 |
|---|---|
| REC-T01 | Owner可在用户详情发起真实协助重置而非假按钮 |
| REC-T02 | 普通用户、无权限管理员或未MFA的敏感操作拒绝 |
| REC-T03 | Owner/日志/AI/分析系统不显示密码、哈希或恢复凭证 |
| REC-T04 | 只能发送至目标账号原有已验证渠道，不接受任意新地址 |
| REC-T05 | Owner的MFA不代替用户验证；无可靠渠道须审查 |
| REC-T06 | 到期、撤销、重复、跨账号、用途错误凭证均拒绝 |
| REC-T07 | 并发消费仅一次成功，重复发起不重复发送 |
| REC-T08 | 未完成恢复不偷偷修改原密码或撤销原会话 |
| REC-T09 | 完成后旧会话/刷新令牌及旧恢复凭证均失效 |
| REC-T10 | 不自动登录，只有受限会话可设新密码 |
| REC-T11 | 发送失败/通知失败有正确状态和重试，不伪称送达 |
| REC-T12 | 学习、会员、余额、订单和绑定关系不因重置意外改变 |
| REC-T13 | 无密码第三方账号正确引导恢复渠道，不冒充可重置第三方密码 |
| REC-T14 | 审计有原因、目标、操作者、验证结果、回执；不含秘密 |
| REC-T15 | 用户无手机号仍可用已有有效渠道恢复；证据不足的人工请求拒绝 |


---
