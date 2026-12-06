# A1 约束分工审阅

## principals

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- A仅创建user；owner/service不得由普通账户转换
- auth_epoch及permission_epoch非负；仅安全事实更新
- 状态候选 active/disabled；未来状态不自动放行

## accounts

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- principal.kind=user由命令守卫验证；公开句柄不含邮箱
- A只允许active及未申请删除状态；不实现删除流程

## auth_identities

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 标识键采用同一邮箱issuer/namespace，邮箱密码与OTP不得创建两个身份
- 规范化版本固定；历史记录禁止自动转让
- subject_cipher仅在受控必要时使用；禁止明文；active需verified_at

## auth_credentials

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 部分唯一索引：identity_id WHERE kind=password AND status=active；A密码必须绑定身份
- secret_digest保存Argon2id PHC UTF-8字节，public_key/secret_ref为NULL；metadata仅注册KDF版本，不含秘密
- 密码哈希在锁外，锁后重新校验credential revision/status

## devices

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 服务端随机设备标识；非身份凭据；不得用隐蔽设备指纹
- A缺设备标签时使用明确默认值，不假造真实硬件信息

## auth_sessions

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- expires_at固定authenticated_at+30d；last_activity_at不倒退且不晚于绝对截止
- 有效截止=min(absolute,last_activity+7d)；A audience=user，mfa_at=NULL
- CSRF绑定当前会话与当前刷新凭据，轮换时同事务更新摘要；撤销时清空；凭据非空仅active
- revision只随安全状态/CAS改变；活动时间刷新不增安全revision

## refresh_credentials

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 每session只建一个family根：部分唯一session_id WHERE parent_id IS NULL；每family最多一未消耗未撤销记录：部分唯一family_id WHERE consumed_at IS NULL AND revoked_at IS NULL
- 消费旧记录后插新记录，同一事务；parent与child同主体/session/family
- expires_at不超过该次签发时session有效上界；校验时重新算当前截止；旧凭据重放撤销该会话而非其他设备

## access_credentials

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- opaque 256bit随机秘密，仅存摘要；签发期限<=600s且不越session截止
- 每次请求重新核验当前会话/主体/epoch/audience；缓存不得作为最终授权事实

## auth_providers

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 13候选渠道仅两个合成能力test_ready；普通OTP登录独立关闭
- active_version必须对应自身版本；未知不开启

## auth_provider_versions

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 版本不可变；注册schema；secret_ref不是明文；真实外部密钥A禁用

## verification_challenges

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- A预注册principal_id=NULL；purpose只注册，channel只已准合成邮箱；expires_at=issued_at+300s
- attempts 0..5；5错locked；低熵OTP使用独立HMAC密钥，绝非裸hash
- 旧挑战通过active指针失效；不反序锁旧行

## verification_deliveries

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 投递意图先落库，锁外合成adapter；accepted不等于delivered
- unknown不盲重发；费用未知NULL；不存验证码或邮件正文

## registration_intents

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- created必须有account_id/confirmed_at/receipt；其余不得有建号事实
- 确认载荷分域HMAC，不存明文；原证明链未到期且授权有效才返回安全回执

## purpose_tickets

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- A仅registration_verify/registration_confirm；后者必须有intent，前者不得有intent；主体预注册可NULL
- expires_at<=原challenge截止且自身TTL不超过批准值；消费与转换同事务；不重新发秘密
- intent和challenge归属一致；verified_identity_digest、策略、audience同权威复核

## auth_target_guards

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 每target稳定全局守卫purpose=__all__，禁止该行active指针；先全局后用途；每purpose唯一active指针
- 不得把__all__当实际业务用途；创建缺行用唯一键冲突后锁并重读

## auth_rate_attempts

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 发送预算只按issue首次接受登记，错误计数在业务拒绝前提交
- 滚动窗口(now-window,now]；不因新challenge重置；密码失败预算参数尚待实测，A须合成有界配置
- 不能把重复验证码猜测当幂等重试而免计数；verify每实际提交计数

## auth_registration_policy_guard

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 候选单例守卫id固定且部署夹具只允许一行；active_legal_ids为UUID集合，服务层核对当前完整已发布版本
- 只合成开放策略；未实现邀请/审核拒绝；策略和协议发布共享守卫；A不实现后台编辑

## preauth_issue_receipts

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 新增候选：预认证无actor不得造principal；与challenge和预算同事务
- 只返回challenge_id/state/expires_at安全投影，无秘密；不同hash拒绝；保留时间未冻结，不得允许过期键导致重复发送

## legal_documents

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 版本内容不可变；适用集合由策略守卫确定；content_ref经受控公开读取，不裸存储路径

## legal_acceptances

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 同意不可任意改写；A与注册意图及真实新主体同事务

## command_receipts

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 只真实actor；注册建号后关联主体；重查当前授权；安全投影，不返回秘密

## domain_outbox

字段/唯一键/外键/索引：见 field-inventory.json 与 001.up.sql。

- 仅AccountCreated和SessionRevoked适用已登记信封；事实/回执/outbox原子提交
- 不得发送OTP/password/token，A不发放礼包、不启用商业消费者；同会话重复撤销不再产生事件

跨表状态、当前权限、不可变版本、完整 JSON 结构及证明链按事务合同由服务层验证；数据库字段存在不等于业务已实现。

local_status=runtime_verified（A1 数据模型与隔离迁移）；audit_status=awaiting_review。
