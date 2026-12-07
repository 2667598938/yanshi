# 4C-ID-001 · Codex 1 复审后补验

实施者 Codex 2，独立审核人 Codex 1。沿用 #35 及其目标分支 `business/r1-identity-integration`。工作从 [独立审查](https://github.com/2667598938/yanshi/pull/35#issuecomment-7456246192) 所固定的 `81810e6d83eea7019215b9f3a20515cc42276e9d` 继续，代码父基线为 #32 的 `d49cd14b1967dbec88142595a17e434d618cc98e`。协作配置来自仍开放的 #33 `4a2912e1c3226d6044eee4f20ef0fc62159a0ccb`。最新 SHA 见 #35 送审记录。

## 五项复审要求

以下证据使用独立 PostgreSQL 17.12 合成库，时间由测试夹具控制。并发用例采用两个独立后端，在第一笔提交前由第三连接查询 `pg_blocking_pids`，确认第二笔实际排队。JUnit 变体依测试参数的声明顺序编号。

| 验收 | 本地结果 | 证据及边界 |
|---|---|---|
| T33 | 覆盖 | `test_t33_otp_login_is_disabled_and_mixed_payload_is_rejected`。正常格式票据返回 503 `FEATURE_NOT_READY`，混合请求返回 422 `VALIDATION_FAILED`。无 Cookie 或新增设备、会话、访问及刷新凭据。 |
| T40 | 覆盖 | 两条测试分别校验 access 600 秒、idle 7 天、absolute 30 天的截止语义。未到期可访问或刷新，等于截止点拒绝；连续刷新后数据库绝对截止保持原值。 |
| T44 | 覆盖 | `test_t44_refresh_and_revocation_serialize_on_principal[1]` 刷新先提交，随后其新旧访问与刷新凭据皆撤销，PID 3977、3979。`[2]` 撤销先提交，排队的刷新返回 401，PID 3999、4001。两种顺序下其他设备可访问，目标无活动凭据。 |
| T45 | 部分 | `test_t45_waiting_session_operation_observes_committed_revocation[1]` 会话读取，PID 4021、4023；`[2]` 另一个会话的受保护撤销，PID 4042、4044。授权请求在撤销事务提交后拿锁并返回 401，无读取结果或额外撤销事件，第二会话仍有效。缺独立的合成受保护业务对象和响应输出前重核证据，须 Codex 1 确定现有两条会话路由能否作为完整探针，或分配明确测试对象与写入范围。 |
| T47 | A 阶段覆盖 | `test_t47_private_sessions_require_auth_and_owner_surface_is_closed`。匿名读取用户会话返回 401，无对象正文。有效普通凭据访问未开放的 Owner 登录路由返回 404，无 Cookie。Owner 实现与部署属于后续批准范围。 |

按增量更新 [上轮 48 项映射](4C-ID-001.md) 后，33 项本地覆盖、15 项部分覆盖。本轮未变更业务代码或浏览器支持范围，所有运行结果仍需独立审计。

## 部分覆盖的补证安排

| 范围 | 可以执行的补证 | 责任或准入 |
|---|---|---|
| A2 / T02、T17 | 真实 PostgreSQL 合成夹具覆盖供应商状态已就绪但关闭，检查展示与拒发；分别核对目标、用途、策略绑定的拒绝及零票据副作用。 | Codex 2，沿用身份专项，保持外部渠道关闭。 |
| A3 / T24、T26、T28、T30 | 两个独立注册意图争同一规范邮箱，双连接核对唯一主体与事件；对不同协议负载比对原凭据与同意；逐个覆盖缺密码、弱密码；邀请模式和邀请码负例核对意图不被核销。 | Codex 2。T24 先与 Codex 1 确认合法渠道正常禁止产生双活意图时，可接受哪种合成竞争夹具。邀请保持关闭，测试只走拒绝路径。 |
| A4 / T31、T36、T37、T41、T43 | PostgreSQL 审核登录根/族关系和 refresh 消费；复用 T40 的时间边界；HTTP 增补旧 refresh JSON、跨主体 404 和跨主体列表隔离，Owner 凭据隔离仅按 A 阶段获批的合成语义验证。 | Codex 2。已覆盖 T31 的 TTL 和 T36 的绝对期，剩余证据仍按行补。有效独立 Owner 环境依赖后续身份准入。 |
| A4 / T32、T35 | 补禁用主体用例。目标实例上核定 Argon2id 的 RSS、排队、耗时分布和同类出错特征；校对生产拓扑以及预算。 | Codex 2 可做合成负例；生产资源和目标容量由 Codex 1 给出测试环境与发布标准。 |
| A4 / T45 | 明确受保护合成业务对象、读写及输出前重核范围。 | Codex 1 裁决适用对象；Codex 2 在获准范围补验。 |
| A5 / T48 | 运行十操作成功/失败/丢包的脱敏日志、回执、事件与缓存检查。核对钱包无变更的证据接入范围。 | Codex 2 可先跑隔离日志矩阵；若要检查业务钱包或其他共享路径，由 Codex 1 做路径协调。 |

## 可独立回交 #32 的增量

- `56a386009e0420a839a85c32cf2564394acc699b` 的 R012-01 制品保留可独立回交，对应身份专项的归档可追溯性。
- `81810e6d83eea7019215b9f3a20515cc42276e9d` 的合成登录共享 KDF 预算、撤销版本 CAS 和相关回归可随 #35 回交。与浏览器支持范围裁决相互独立。R016-02 仅覆盖 T43 的过期版本分支，T35 的生产压测仍未完成。
- 本轮仅增加测试和证据，可随上述实现送审。T33、T40、T44、T47 在隔离应用可运行；T45 的会话探针可回交，业务对象输出前重核仍待决定。由总控安排集成，集成后在 #32 新 SHA 上重取常规 CI、专项 CI、制品和独立审查。

浏览器待决事项分三项。其一是支持矩阵与安全上下文/Web Locks 要求。其二是无锁时登录、刷新、退出的提示文案与入口状态。其三是 A5 页面接线的路由、页面路径和写入分配。现有真实 Chromium 用例可以复跑，无锁刷新继续拒绝。发布还受 A5 页面交付、F0 与独立审查限制。

## 命令与证据

- `git fetch origin` 退出 128，工作目录为上一轮保留的固定归档，无 Git 元数据。通过 GitHub 读 #33/#32/#35 当前引用，重新下载 #35 候选，并用 `diff -qr -x __pycache__ -x .pytest_cache` 核对任务范围基线，退出 0。
- 从 #33 快照运行 `python3 tools/codex_queue.py --owner codex-2`。退出 0，4C-ID-001 working，未分配其他身份卡。
- 合成 PostgreSQL 运行 `python -m pytest --tb=line -q rebuild/r1-01a/tests --junitxml=/tmp/yanshi-id-next-raw.xml -o junit_family=legacy`。退出 0，`61 passed, 1 warning in 18.91s`，告警来自 Starlette/AnyIO 弃用。
- `python rebuild/r1-01a/tools/public_junit.py /tmp/yanshi-id-next-raw.xml docs/four-codex/codex-2/4C-ID-001-acceptance.junit.xml` 退出 0，[脱敏 XML](4C-ID-001-acceptance.junit.xml) SHA-256 `4b188c3ee66c0293131ce3940c0fcc2f23eb947c13b98528e1928ff5a4cbe7bb`。
