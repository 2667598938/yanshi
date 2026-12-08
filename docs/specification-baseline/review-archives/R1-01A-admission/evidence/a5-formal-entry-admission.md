# A5 正式身份入口接线验收设计

4C-ID-027 · 实施 Codex 2 · 独立复核 Codex 1
代码和规范基线 `ad8774e968dcdcb721bb1689906a5eaea4a67c78` · 集成 PR [#32](https://github.com/2667598938/yanshi/pull/32) · [派工](https://github.com/2667598938/yanshi/pull/125#issuecomment-7468400820)

本卡核对固定源码和已归档证据。D-A5 要求真实的登录、注册、验证码、协议、设备及退出页面和适用历史验收。A 的实现合同准入独立合成应用；正式入口的账号映射、业务消费者和部署另有条件。采用 [A5 当前映射](https://github.com/2667598938/yanshi/pull/120#issuecomment-7468190915)、[历史身份回归映射](https://github.com/2667598938/yanshi/pull/122#issuecomment-7468351104) 和 [HTTP 拒绝验收](https://github.com/2667598938/yanshi/pull/125#issuecomment-7468395388)，对应依据见 [D-A5 工作单](../../R1-01A-handoff/contracts/development-worklist.json)、[实现合同 G01–G05](../spec/01-implementation-contract.md) 和 [准入门槛](../contracts/admission-gates.json)。

## 当前入口与消费者

| 边界 | 主应用路径 | 隔离身份路径和实际差异 |
|---|---|---|
| 登录及路由 | `/login` 由主路由加载 `AuthView.vue`，路由守卫、`App.vue` 及启动恢复共同消费 Pinia 的登录状态。原登录入口带业务重定向和后续资料加载。 | 注册与会话是两个 Vite 入口，分别位于 `/identity-a5/registration/` 和 `/identity-a5/session/`。成功回执链接到会话页的手动登录。两个入口各自挂 Vue 页面，独立于主路由和 Pinia。 |
| Web 请求 | 主 `authApi` 与 `http.js` 走 `/api/v1`。密码登录请求是 `{email,password}`，客户端解包 `{code,message,data}`，消费 `data.user` 与 `access_token`。访问令牌常驻内存，刷新通过 Cookie，401 可触发原请求重试。 | A 登录请求是 `{identifier,password}`，返回 `session_id/access_token/expires_at`，错误为 problem+json。注册按用途证明、协议集合和幂等键分步，成功返回 `account_id/login_required`。A 刷新使用绑定 CSRF、精确 Origin 和 Web Locks，会话仅存在客户端实例内存。 |
| 服务与凭据 | `server/app/main.py` 挂载 `routers/auth.py`。`deps.get_current_user` 验证旧 access JWT、数字用户 ID、令牌版本和会话。旧刷新 Cookie 为 `yanshi_refresh`，路径 `/api/v1/auth`。 | A 独立工厂持有十操作，使用隔离 Unix socket 和合成配置。访问凭据是 opaque 值。A 刷新与 CSRF 使用主机限定的 `__Host-yanshi-refresh` 与 `__Host-yanshi-csrf`，路径 `/`。A 当前退出是撤销当前会话，两个后端在登录与刷新 URL 上存在重叠。 |
| 登录后消费 | `authStore` 以 `user.id` 调用 `afterLogin`／`afterLogout`，切换 IndexedDB 账号分区、刷新实体 store、启动或清理同步队列。主 `http.js` 的普通请求、上传和流式调用消费当前账号与 bearer，主服务的个人资料、同步及其他受保护路由消费同一旧身份。 | A 登录回执无需 `user` 资料，设备列表只提供该会话有权读取的投影。A 账号与主体、身份、会话 ID 分开。当前未建立可供主应用使用的旧用户映射、资料适配层及鉴权消费者迁移。 |
| Web 工件和代理 | Azure Web 镜像只复制默认 `npm run build` 的 `dist/`；宿主 HTTPS 代理指向 Web 容器；容器把 `/api/` 代理到主 API，把普通页面回落到 SPA `index.html`。主应用注册根路径 Service Worker。阿里云 Compose 使用主 Web/API 镜像。 | 两个 A5 构建用独立 Vite 配置。Chromium 夹具把两份静态产物挂到环回 TLS 的 A 工厂。当前主镜像和容器路由无 A5 专用产物或上游。 |

源码锚点： [主路由](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/router/index.js#L71) · [路由守卫](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/router/access.js#L4) · [主应用启动](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/main.js#L48) · [auth store](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/stores/auth.js#L34) · [请求重试](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/api/http.js#L38) · [账号分区](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/sync/account.js#L4)。

服务和部署锚点： [主服务挂载](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/server/app/main.py#L140) · [旧鉴权依赖](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/server/app/deps.py#L23) · [旧 Cookie](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/server/app/services/security.py#L14) · [A 工厂](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/rebuild/r1-01a/backend/api.py#L15) · [A 浏览器客户端](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/web/src/api/identity.js#L25) · [Azure Web 镜像](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/deploy/azure/Dockerfile.web) · [容器代理](https://github.com/2667598938/yanshi/blob/ad8774e968dcdcb721bb1689906a5eaea4a67c78/deploy/azure/nginx-container.conf#L42)。

## 开放条件

| 条件 | 已有依据及需补齐的证据 | 解除责任 |
|---|---|---|
| 已准入 A 动作 | G01–G05 和十操作合同覆盖合成环境的邮件挑战、登记、确认、协议、密码登录、会话刷新、读列表及撤销。固定映射已有相应运行证据，路由接线仅复用这些操作。 | Codex 1 派发允许路径和固定父提交。 |
| 正式路由和旧账号 | 主应用 `/login` 与旧认证使用数字用户 ID 和旧资料/会话模型；A 使用不同的主体、账号和凭据。需要经批准的定向映射及权威来源，测试历史 ID、同名标识、无映射、重复映射、停用和回滚。仅邮箱相同不足以证明归属。需要决定旧密码/会话采用何种迁移或重新认证路径，以及主应用资料来源、鉴权切换、旧缓存和队列如何交接。 | Owner 决定正式入口和旧账号过渡策略；Codex 1 固定书面合同及迁移、回滚验收。 |
| 浏览器和代理 | 校验同源请求、Web Locks、有界刷新、Cookie、Origin/CSRF、根 Service Worker 隔离和重定向行为。真实安装环境需要独立非生产域名、TLS、锁定的代理镜像、允许访问的测试入口及日志脱敏边界。 | Codex 1 协调测试环境与镜像；Owner 确认正式浏览器矩阵及缺锁提示范围。 |
| 真邮件、恢复、Owner、账本及部署 | 按 F0-A02/A04/A06/A07/A08 和 A5 映射解除真实邮件、可信恢复与后置身份能力；T23/T48 权威钱包和部署仍待对应环境。主站发布需要被批准的目标、备用工件、只读快照、可恢复备份、代理回滚演练与旧会话处置。 | Codex 1 协调 F0 和发布依赖；Owner 确认正式接入及发布门槛。 |

## 候选卡：A5 正式路径的隔离代理预演

- **固定和派工。** 建议代码与规范均从 `ad8774e968dcdcb721bb1689906a5eaea4a67c78` 起步，PR base `business/r1-identity-integration`。若身份集成头推进，Codex 1 先确认代理、构建、合成服务与两条测试路径是否变化，再登记固定 SHA。建议分支 `test/four-codex-identity-entry-proxy-preview`，独立目录 `/workspace/yanshi-identity-entry-proxy-preview`，实施 Codex 2，独立复核 Codex 1。状态为待派工。
- **可写路径。** 建议仅 `rebuild/r1-01a/tests/browser_session_check.py` 与新增 `rebuild/r1-01a/tests/fixtures/a5-entry-proxy.nginx.conf`。复用合成应用工厂、静态构建和 PostgreSQL 迁移夹具。代理配置随测试显式装载，与默认部署文件分开。主站路由、store、数据库迁移、构建、代理、部署工作流和共享配置需各自批准范围。
- **路由。** 新建仅环回可达的 HTTPS 测试主机名 `a5-entry.test`，独立于旧应用对照主机名 `legacy-control.test`。A 主机 `GET /login` 直接返回既有隔离会话页，`/identity-a5/session/` 页面入口做同源静态跳转至 `/login`，保留该目录下的构建资源 URL，`/identity-a5/registration/` 提供隔离注册。合成协议文本路径同源。十个 A API 路径沿用既有合同并全部转发到单一隔离上游，原样传递 Origin、路径、查询和所需头。未列入路径、主应用业务 API 及 `/sw.js` 返回 404；API 失败时返回失败状态并保持无缓存。对照主机保留既有主应用 `/login`、主客户端和旧 API 协议。
- **配置和兼容。** 使用临时证书、锁定代理镜像、独立合成账号与 PostgreSQL fixture。公开发布、更改默认代理和接入生产服务属于别项。用旧栈的合成用户 A 与 A 栈的合成用户 B 作正对照，分别登录并读本人受保护资料或会话；只记录路径、响应结构、Cookie 名称和结果。验证旧 Cookie 和浏览器状态不会进入 A 主机，A 的凭据及账号 ID 不进入旧 API、旧资料或同步分区，验证主登录仍沿用旧账号与旧分区。两种主机名必须不同，端口隔离不足以隔离主机 Cookie。A 预演不连接旧数据或生成旧账号映射；正式桥接要先完成上一节的 Owner 决定。
- **真实验收。** 经真实 Nginx、Chromium、环回 HTTPS、合成 PostgreSQL 实跑：从新主机直接打开 `/login` 并验证刷新；按 T23 经注册回执走到 `/login`，确认手工输入前未建立会话；按 T31、T36、T39、T46 复用一次有效登录、同源恢复和退出，分别核对意外响应与禁用路径的状态。验证资产不存在时返回 404，代理停用或合成上游失效时不转用旧 API。用现有旧栈合成登录回归作为对照，固定默认构建清单以检查旧入口工件。候选提交需附路由/资源、HTTP 状态和 Cookie 属性摘要、数据库状态、真实 Chromium 和 PostgreSQL 输出、代理镜像摘要及同 SHA 身份 CI。
- **回滚。** 在合成环境验证启用前、启用后和移除预演代理配置后的两个主机。移除配置后预演入口不可达，旧入口仍可使用旧 Cookie 或密码登录并读取本人资料；待提交同步队列仍归原旧账号。清除仅预演环境的浏览器上下文与合成数据库租约；固定旧工件、配置及回滚命令。正式路由、数据转换和生产回滚脚本分别由下一张已批准卡交付。

本卡实际执行了固定源码、路由、代理配置与合同引用核对。当前本地能读到 Docker 服务版本 29.9.2，镜像清单未显示 Nginx；本卡未启动代理或重跑运行验收。正式部署制品与浏览器矩阵仍依各自解除条件。
