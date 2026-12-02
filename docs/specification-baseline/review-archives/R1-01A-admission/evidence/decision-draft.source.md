# Yanshi R1-01 身份首批实施合同候选
状态：待用户确认，不是冻结生效合同，不授权写入GitHub或开发。来源：48944773788c6272a5b5b9af120f000d91b87b1f；R1-01-contract-review.candidate.json blob 3e2018c3a306479cfcd2322cdf6b5c3edf4a71a1；openapi-core.json blob f15c5f6bc0daca9c1cf1a05d84484b03a883b569。未重新测试基础设施。

## 实施与发布分离
A 首批真实业务逻辑，隔离合成环境：providers.list、challenge.issue、challenge.verify、registration.intent、registration.confirm、legal.list、login、session.refresh、sessions.list、session.revoke（10项既有操作）。默认关闭真实渠道与公开注册；使用仅测试环境可注入的邮件适配器，生产配置拒绝测试适配器。真实邮件、Owner、恢复、绑定以及后续领域均不随A自动开放。首个对外注册版本另需可信恢复或明确经评审的恢复路径、真实供应商证据及安全验收。
B 同切片后续：recovery.initiate/complete、bindings.list、binding.add/replace/unlink、owner.login、owner.recovery_assist（8项）。按F0证据分批，不默认启用无渠道人工恢复。C 关联后续：deletion.request、public.experience.get、catalog.institutions.list、focus.lease.acquire（4项）；分别受R1-07/R1-08/R1-02/R1-04约束。A/B/C共22项既有操作。5项相邻Owner管理接口另审，不计入22。

## 候选参数（全部需批准）
- D01 渠道：13种规划不变；首期邮箱验证码注册验证、邮箱密码登录；验证码登录作为普通账户低保证候选另开关，Owner禁用。真实服务默认关闭。
- D02 挑战：6位CSPRNG数字、300秒、60秒重发、每挑战5次错误；按归一化目标和用途跨挑战计数（15分钟5次错误；每目标每小时5次发送、每日10次）；按IP/设备风险限流，不因共享校园网/VPN单独永久封禁；预算超限与账户不存在采用防枚举响应；Owner不能突破安全上限。数值均为本轮新建议，未批准。
- D03 密码：15–128 Unicode字符，NFC，允许空格及粘贴、不强制组合或定期更改；拒绝已知弱/泄露密码。Argon2id候选起点64MiB、3次、p=1，至少OWASP 19MiB/2/p=1；实际有限资源压测后冻结。独立salt、版本化hash、受控pepper可后审；不保存明文。
- D04 注册：验证不建号，显式协议确认，首次设置密码纳入注册原子提交；新增new_password候选字段（现有confirm无字段，须显式合同修订）。密码验证与hash在持锁前进行，事务内重核证明、协议、准入、唯一键。默认不发赠额仅作为首批未接商业域的禁用边界，不覆盖Owner配置权；AccountCreated一次事件。
- D05 浏览器：同源前端/API，短期访问令牌10分钟仅内存；刷新凭据HttpOnly Secure SameSite=Strict cookie（若外部回跳另审），服务端会话空闲7天/绝对30天，刷新轮换、不延长绝对期；CSRF防御含Origin及独立CSRF凭据。现有refresh JSON body与返回需候选修订，不直接改正式OAS。建议普通会话并发刷新客户端单飞；已消费凭据重放撤销该family并强制重登，不返原秘密。移动客户端和跨站另审。未批准。
- D06 用途证明：128位以上随机不可预测秘密，数据库仅持久摘要及绑定上下文；验证票据5分钟、注册意图10分钟、step-up 5分钟、恢复凭证10分钟；上游过期/撤销不得被下游延长；按用途核销一次，原回执不重发秘密。各有效期为候选。
- D07 多设备及撤权：撤销单一会话不默认踢全端；全局失窃/恢复/禁用递增auth_epoch；保护读写与会话撤销共享权威守卫；单会话状态与全局epoch分别判定；当前会话退出服务端撤销+清Cookie；设备ID不授予权限。
- D08 身份绑定及恢复：可信保留方式step-up+新证明，稳定标识唯一性及最后方式集合锁；历史身份释放/合并关闭；恢复一次性凭据、本人才设密、撤销旧会话，Owner不代设，无独立复核关闭无渠道路径。
- D09 Owner：独立principal/audience/凭据/session；密码+WebAuthn/Passkey优先，TOTP候选后审，不能用邮件验证码替代MFA；高危step-up、审计；不伪造第二复核者。Owner后台开放前独立验证；普通用户凭据永远拒绝。
- D10 事务与数据权利：先确定完整锁集合，proof/intent guard→标识稳定排序→principal稳定排序→有效身份/凭据集合→session/family→receipt/outbox；全局锁图待复核，真实并发测试在实施验收执行；外部发送不持锁；数据权利免费，删除留存与墓碑R1-07专项核定。

## 开发准入和真实启用
A00-05仍未通过强制治理；A00-08仍阻断。用户先确认D01–D10和A批范围；下一轮只核查A批字段/协议变更、候选Schema/事务与测试合同，附只读治理核验；独立批准后才能实施。F0运行时证据不要求在编写首批代码前凭空产生，必须在对应启用/验收前取得；所有未就绪渠道默认关闭。真实邮件发送、生产数据/部署均不在A批准范围。

## 关键合同缺口
1. registration.confirm原始body只有intent_ticket、accepted_document_ids、invite_code；缺首次密码。候选新增new_password，不更改正式七卷。
2. login返回access_token，refresh请求refresh_token且返回无新refresh字段；候选浏览器cookie轮换需定义Set-Cookie/CSRF/logout/失败语义，正式OpenAPI兼容及客户端生成门待核。
3. challenge.verify的expires_at必须是验证票据期限，不可误用challenge期限；票据持久权威模型缺失，另补候选数据合同。
4. login/refresh expires_at建议明确访问令牌期限；会话和刷新绝对期限独立。sessions.list不含revision，但revoke要求expected_revision；需受控会话版本字段。
5. TX01/TX02全局锁图和撤权线性化未最终冻结，不能拿通用PG探针冒充身份测试。

## 外部安全参考
NIST SP 800-63B-4 https://pages.nist.gov/800-63-4/sp800-63b/authenticators/ （邮件不符合其带外认证要求，不声称符合NIST AAL；密码长度参考）。OWASP https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html 及 https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html 。GitHub https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule 。本文件的数值不是上述标准强制值，均为新候选。
