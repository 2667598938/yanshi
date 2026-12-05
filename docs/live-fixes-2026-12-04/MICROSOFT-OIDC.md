# 第二批增量：Microsoft 登录与原账号绑定

在现有研时分支继续开发，父候选为 `48a7f52cff9a5f8ad227b54e632fb4fce9379b68`。本增量不完成第二批整体，不开启生产渠道，不替换线上版本。

## 行为与边界

- 原邮箱账号在账号设置验证当前密码后，发起 Microsoft 授权绑定；已绑定的 Microsoft 身份通过同一平台 user_id 登录，学习记录与原密码保留。
- 未绑定身份要求先登录原账号再绑定，不按供应商邮箱自动合并、不移动其他账号的绑定、不创建虚构邮箱或密码。独立第三方新用户注册仍依赖后续凭据模型。
- 支持 Microsoft v2 个人账号、组织账号与指定租户。服务端配置 `common`、`organizations`、`consumers` 或租户 GUID；不接受任意元数据 URL。唯一身份由租户、客户端 ID、subject 计算摘要；更换客户端 ID 不会按邮箱接回原绑定，需独立迁移方案。
- 授权码流程使用 state、S256 PKCE、nonce。仅访问固定 Microsoft token/JWKS 端点；验证 RS256、签名密钥 issuer 范围、租户 GUID、v2 issuer、audience、时间和 nonce。个人租户为 `9188040d-6c67-4c5b-b112-36a304b66dad`。不申请 offline_access，不存上游 token。
- Google 与 Microsoft 共用协议校验器，供应商策略仍分开：Google 原 issuer/subject 摘要保持不变，Microsoft 额外核实租户及密钥发行者。缓存按供应商/authority 分隔。
- 绑定前后重新核实当前用户、会话、凭据版本、客户端和租户配置，避免授权途中换号或配置变化后错误绑定。绑定并不创建新平台会话。解绑验证原密码、保留原账号及学习记录，并撤销既有会话。
- 普通成员流程拒绝后台管理员身份。Owner 独立身份、MFA 和完整恢复工作流继续保留，不以拒绝入口替代其实现。
- OAuth 浏览器登录沿用父候选的短期 HttpOnly Cookie 完成协议、一次性消费、当前会话校验和查询日志脱敏。

## 配置与未来部署步骤（尚未执行）

默认仍是邮箱密码，新增配置不自动开放渠道。仅在真实 Microsoft 应用注册、允许的账号类型与回调联调通过后，才考虑服务端设置 `MICROSOFT_CLIENT_ID`、`MICROSOFT_CLIENT_SECRET`、`MICROSOFT_TENANT`，将 `AUTH_CHANNELS` 加入 `microsoft` 并关闭 `AUTH_PASSWORD_ONLY`。密钥不进入前端；回调为公开 HTTPS 源站的 `/api/v1/auth/oauth/microsoft/callback`。

未来获准切换时，先备份并在隔离环境构建同提交 API/前端，核实真实注册应用的回调和租户范围，再执行正式配置与发布。现有 Google/GitHub 与邮箱入口需同步回归。当前没有构建新的完整容器镜像、公开测试地址或进行部署。

## 验证与限制

最终 Google/Microsoft/OAuth 绑定后端专项 81 项通过；前端全套 102 文件、592 项通过，生产构建通过。共享校验器抽取时首次测试发现缓存头变量覆盖供应商策略，修复后重跑上述 81 项通过；保留最终日志，不将失败的初跑当作通过。

浏览器隔离验收使用临时 SQLite、合成用户与学习记录、临时 RSA 签名和固定端点的 MockTransport，浏览器拦截供应商跳转。它验证本地协议和界面，不代表真实 Microsoft 渠道已接通。390/1280 的实际运行结果及源文件摘要另见同候选 review-artifacts。

未完成：真实供应商凭据和授权、公开 HTTPS、真实手机、当前完整镜像发布、独立第三方新用户注册及其余登录/Owner 功能。没有读写真实用户数据。

## 回退

无新数据库迁移，schema 仍为 `a6c8e0f2b4d6`。保留 Microsoft 绑定行、账号、学习记录和已提升的凭据版本；不能靠恢复旧库让失效会话复活。紧急停用可移除 Microsoft 渠道，原邮箱密码仍可用。

若需要整体回退此增量，在干净的开发分支 revert 本增量提交，重新跑父候选认证/绑定回归并配套构建前端和 API；Microsoft 入口应关闭，待处理授权需重新发起。父候选不支持 Microsoft，但保留绑定表数据。此步骤尚未执行，正式发布与回退均需用户明确授权。

协议参考：[Microsoft ID tokens](https://learn.microsoft.com/en-us/entra/identity-platform/id-tokens)、[Issuer 与签名密钥范围](https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens#validate-the-issuer)。文档阅读不算真实渠道验收。
