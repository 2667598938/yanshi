# 第二批增量：Owner 独立身份、强制 TOTP 与会话

父候选 `54d0262b8e7a536fd0a37f133e705a1aef25bc66`。对应 AUTH-D08、AUTH-T08/T14 的独立身份与安全入口部分。不是第二批结案，也不是所有运营后台已完成 MFA 改造的声明。

## 已实现

- `admin_principals`、`admin_sessions`、`admin_security_events` 独立于 users，无自动关联、角色提升或复制旧用户密码。相同用户名也必须使用独立 Owner 凭据。
- `/owner/security` 页面、`/api/v1/owner/auth/login` 密码校验、`/mfa` 强制 TOTP、`/me`、分页 `/sessions` 和 `/sessions/{id}/revoke`。密码阶段不签发访问令牌；一次密码验证只允许提交一次 TOTP，失败/过期需重新验证密码。
- TOTP 使用 RFC 6238 SHA-1、6 位、30 秒，允许前后一步时差；独立主体锁和已用 counter 防止同一验证码重复/并发签发。密码 challenge 有效 120 秒，HttpOnly / SameSite Strict Cookie，按 IP/用户名限流；跨站 Origin/Fetch-Site 拒绝。数值为此实现候选默认值，不称已冻结的全局产品参数。
- 独立签名密钥、issuer、audience、kind 与 MFA 声明；数据库逐请求检查主体状态、凭据版本、会话归属、到期、撤权和 MFA。Owner token 不可访问普通用户 API，普通用户/旧管理员 token 不可访问 Owner API。TOTP 秘钥由单独的服务端加密密钥保护，AAD 绑定 Owner ID。
- Owner 会话最长默认 30 分钟，无 refresh token；页面内存持有 access token，离开或刷新需重新验证，不借用/清理学习账号 Cookie。会话退出需五分钟内完成 MFA，成功返回独立审计回执；不得把设备 User-Agent 当作身份证明。
- 默认关闭，应用启动不登记 Owner，不修改旧管理员。仅显式终端命令可登记新主体，必须输入新密码、已登记验证器密钥并提供有效验证码；已有身份不覆盖。密码/验证器密钥均不回显，不提供 HTTP 自助创建 Owner。

## 实际验证

- 最终后端 51 项通过：本增量、原认证/渠道开关、迁移一致性和旧会话迁移；非全后端套件。包含 RFC 6238 六个 SHA-1 向量、单因素拒绝、同名旧管理员凭据不互通、并发同码一次成功、跨 Owner 会话隔离、撤权与近期 MFA、密钥复用拒绝。
- 前端 103 文件 / 601 项通过，生产构建通过。Owner 页免于普通账号路由拦截，但私有 API 始终自行独立鉴权；未更改其它业务页的登录要求。
- Chromium 390/1280：合成学习账号保持登录，Owner 密码后错误 TOTP 被拒并要求重输密码，正确 TOTP 进入会话页；双方令牌 audience 隔离；Owner 令牌未写浏览器存储；无溢出/脚本错误；退出 Owner 后凭据失效，原学习会话与任务保留。
- 实际运行终端登记命令并拒绝重复登记，终端输出无密码或验证器明文。关闭新入口的配置回退演练：readiness 200，Owner 入口拒绝，原用户仍登录并读取两条原任务，Owner 安全表指纹保持不变。
- 全部使用合成数据、临时 SQLite、临时密钥，本地地址仅测试期间运行；没有真实手机、公开 HTTPS、真实用户数据、邮件/AI 调用或部署。

初次测试曾有三处夹具/断言修正：MFA 时间早于创建时间、测试环境 localStorage mock 没有 length、旧公共路由测试尚未登记独立 Owner 登录页。浏览器首次用原 Cookie 字符串比较误判页面重载的正常 refresh 轮换，最终改为核对原 user_id/SID/凭据版本并实测原任务。最终结果独立保留，不把失败初跑算通过。

## 配置与登记（当前未执行生产操作）

新增服务端变量 `OWNER_AUTH_ENABLED=false`、`OWNER_JWT_SECRET`、`OWNER_MFA_SECRET`、`OWNER_SESSION_SECONDS=1800`。两个新密钥至少 48 字符，彼此不同且不能与实际用户 JWT 签名密钥相同；备份恢复必须安全保留原 `OWNER_MFA_SECRET`，否则原 TOTP 密文无法解密。密钥只通过服务端秘密配置提供，不放网页或命令参数。更换签名密钥会使已有 Owner token 失效；不要随意更换 MFA 加密密钥。

未来获准部署前，先对目标库备份，在隔离副本执行 `python -m alembic upgrade head`，构建同候选 API/前端并回归，再按受控服务端环境运行 `python -m app.owner_enroll OWNER_USERNAME`。命令通过不回显输入登记新密码及验证器密钥，需提前在验证器建立独立的 160-bit Base32 秘钥；登记用过的验证码不能立即再登录，等下一枚。核实 HTTPS、时间同步、凭据保管和独立登录后才考虑启用入口。当前未对真实环境执行任何步骤。

## 迁移、备份恢复与回退

新增 revision `b7d9f1a3c5e7`，父 `a6c8e0f2b4d6`，只添加三张表。合成库全量指纹证明原表未改；空 Owner 表的 downgrade/upgrade 与 Alembic schema check 通过。登记 Owner 后，迁移主动拒绝删除独立身份、安全会话和审计表。备份/恢复全表指纹相同，已撤销 token 仍拒绝，原学习记录与加密 TOTP 可恢复。

先关闭 `OWNER_AUTH_ENABLED` 并重启同候选 API 是本轮实测过的配置回退：保留 schema 与数据，旧学习登录仍可用。入口关闭期间所有 Owner API 拒绝；它不删除或永久撤销数据库会话，重新启用前须按安全流程评估尚未到期会话。

**不要直接整体 revert 或换回父镜像就当作安全回退。** 父候选 readiness 只认识旧 schema；删除迁移文件会使当前库版本与预期不符。若需回退产品代码，必须准备保留本增量模型、迁移与安全记录的兼容构建，先独立验证 readiness、旧用户登录及数据、Owner 入口关闭、撤权记录保留，再申请正式切换。该兼容构建和历史完整镜像回退当前未实测。不得恢复旧库降低凭据版本、复活会话或丢弃新增身份。

## 继续保留的工作

旧 `/admin` 和 `get_admin` 尚沿用旧用户角色认证，**本增量没有宣称旧运营后台已经强制 MFA**。后续必须把实际后台权限与操作接入独立 Owner 会话并移除旧入口绕过路径，完成权限/近期 MFA/敏感操作审计；不能仅有本页就验收 AUTH-T08 全项。

Owner MFA 变更、密码变更、会话全撤销、恢复凭据/受控恢复、Owner 协助用户恢复工单、渠道治理与其余 13 种登录仍需继续。不存在通过重置普通用户密码来恢复 Owner 的退路，不提供弱验证人工例外。独立审计、公开 HTTPS、真实验证器/手机、当前完整容器发布与生产切换仍未验收。

参考：[RFC 6238](https://www.rfc-editor.org/rfc/rfc6238)；仓库 [认证规范](../specification-baseline/spec/14-r0-01-auth.md)、[受控恢复规范](../specification-baseline/spec/18-owner-account-recovery.md)。

## 后续增量说明

上述文字固定描述本页最初的身份切片。后续 [Owner 实际运营迁移](OWNER-OPERATIONS.md) 已新增独立运营入口及回执关联，并在启用 Owner 模式时拒绝旧管理员普通身份。当前回退必须遵循后续说明：停运营仅关闭 `OWNER_OPERATIONS_ENABLED`，保持 Owner 鉴权模式开启，不能以关闭鉴权恢复旧授权作为安全回退。
