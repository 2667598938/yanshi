# AI-GW-11 独立只读审计

- 审计对象：`2667598938/yanshi`。
- 固定代码候选：`e089fd417baec5f3a473a96d6ce08d1e1b40c365`。
- 代码父提交：`1a0db557f79f4d9123319dd027653060405f45b6`（PR #259）。
- 审计方式：独立子执行者只读审查源码、迁移、正式测试及现场日志；另在父提交的独立合成 PostgreSQL schema 中运行受控并发复现。审计者没有修改仓库文件。
- 审计结论：在本次审查范围内，原 major 死锁问题已修复，未发现新的 blocker/major。此结论不代表全量回归、真实供应商、生产运行或发布门禁通过。

## 实际审查范围

已读 AGENTS.md、单执行者协议、NEXT-TASK、AI 网关交接及 AI-GW-10 验收记录。审查 PR #259 新增的钱包供应商引用、管理员账单匹配、币种/费率快照、失败与取消处理、fallback 后实际渠道、三类请求唯一匹配、幂等和迁移 downgrade。审查候选的 `ai_wallet.finish` 锁序修复及新建的五个扩展测试函数（参数展开为七项）。

权限与安全出口代码审查结果：管理员账单路由保留全局管理员依赖及 actor 校验；Provider 回调只传字符、长度及当前凭据过滤后的请求 ID；账单匹配不写用户钱包余额或账本；fallback 匹配使用实际 run.model_id 的不可变渠道关联；本次变更未新增网络客户端或出口。未发现越权、双重额度扣减或安全出口绕过的新路径。

## 已复现的问题及修复核对

父提交中，`ai_usage.record_provider_reference` 先持有配置锁再写 AIWalletRun，而启用渠道流控后的 `ai_wallet.finish` 会在取得配置锁前自动 flush 已修改的 AIWalletRun。独立受控复现返回 PostgreSQL `40P01`；该次取消被回滚、生成继续成功并扣除 13 合成单位。复现及第一次屏障纠正过程如实记录在 `pr259-independent-review.md`。实施方正式回归的 `lock-before-fix.log` 亦保留真实 deadlock detected。

候选将配置锁移动到 reserved/expiry 幂等短路之后、任何 run/bucket/message 修改之前，保留用户锁 → 配置锁 → 运行写入顺序，并移除后置重复锁。请求头回调不获取用户锁，因此这次移动不引入反向等待用户锁的环。终态幂等返回不额外取配置锁；无 traffic_epoch 的运行沿用既有路径。

正式并发回归使用真实 record_provider_reference、实际取消 API 及一次本地 TLS 生成。SQLAlchemy 事件在取消准备取配置锁时解除引用回调屏障，旧实现因此暴露已持有的运行行锁，修复后则能先完成引用提交。测试验证取消成功、零扣减、原余额保留、引用可核对和账单可匹配。最终版已把事件监听注册移到 try/finally 之前，避免前置失败时清理遮盖原始异常。

其他正式回归覆盖免费/钱包、两个钱包及三类同时重复引用；两条不同账单行竞争唯一运行；运行未结束录入后的同键重放；带探测/免费/钱包已关联数据的降级及再升级，保留账单金额、原免费/探测关联与账本，并明确钱包新关联和运行引用在降级后丢失且不自动重建。

## 现场证据核验

以下通过结果由审计者读取实际文件核验，除父提交并发复现外，没有再次执行所有这些测试：

| 记录 | 观察结果 | 归属范围 |
|---|---|---|
| lock-before-fix.log | 1 failed；DeadlockDetected | 父提交真实缺陷重现 |
| sqlite-regression.log | 13 passed，1 skipped | 修复后 SQLite 扩展；跳过明确为 PG 锁测试 |
| pg-regression.log | 35 passed | 修复后 PostgreSQL 账单/并发/迁移相关集合 |
| pg-lock-final.log | 1 passed，7.96s | 最终监听器清理版、精确 PG 锁序用例 |
| baseline-backend.log | 298 passed，1 skipped | 原 #259 AI 扩展基线，不能代替修复后全量 |
| baseline-frontend.log | 832 passed，1 skipped | 原 #259 前端全量；日志另有测试期间本地 3000 连接噪声 |
| browser.log | 1 passed | Chromium 管理工作流 |
| build.log | `built in 3.23s`；由实施方报告命令退出0 | 前端构建 |
| final-backend.log | 1 failed、304 passed、1 skipped | 修复后全量，保留固定测试邮箱残留导致的初始化失败 |
| pg-clean-quota.log | 1 passed，0.31s | 原唯一失败用例在新 schema 单跑 |
| pg-clean-upgrade.log | 已运行到 051e0f7d3c86 | 新 schema 的迁移记录 |

修复后全量 `final-backend.log` 最终为 **1 failed、304 passed、1 skipped，145.32s**。唯一失败是 `test_ai_free_quota_postgres.py::test_postgres_reserves_only_one_remaining_daily_request` 在用例初始化 `db.flush()` 时命中 `users_email_key` 唯一约束，固定合成邮箱已存在；失败发生在配额并发业务断言之前。该既有用例使用固定邮箱且 finally 仅 dispose、不清理此前数据，重用首轮 schema 能解释此失败，不能把该次全量记为通过。

实施方随后在独立 `gw11_clean_quota` schema 迁移到 `051e0f7d3c86`，原失败用例单跑日志 `pg-clean-quota.log` 为 **1 passed，0.31s**。审计者已读取完整失败摘要、单跑摘要和迁移日志末尾，并通过只读数据库查询确认 public 与 gw11_clean_quota 均位于该 head，各有 1 个上述固定合成邮箱。这些证据支持测试库残留导致初始化失败，未显示本批业务代码回归；代码相对固定候选无差异。

因此本批结果登记为：**全量单次运行保留 1 failed/304 passed/1 skipped；该失败在全新已迁移 schema 单项重跑通过**。两次结果分别保存，不称一次全量绿，也没有为获得绿色结果删除原失败。原记录的 in_progress/failure_observed 已于本次核验后更新为上述最终结果。

## 未测边界

本次独立运行只使用一次隔离 PostgreSQL 并发故障复现以及现有本地合成 TLS，没有真实供应商生成或真实账单核验。678 未新增请求；腾讯免费权限未核实；天翼 SDK 当前矩阵未由本审计补测。生产密钥、出站代理、真实 TLS/网络、多实例生产负载、真实套餐、缓存/阶梯/分组计价及普通用户工具/图片不在本次通过范围。没有合并或部署生产。

## 固定文件 SHA-256

- `server/app/services/ai_wallet.py`: `59dfe98c986673fd306e1b2b11da2fa2ed4f4d92ff75504e5ef133c3551a1451`
- `server/app/tests/test_ai_wallet_statement_regression.py`: `94aadcbc36475ff6c6546e3e05e489063b8fc7c0735f6aee49924dc19421319d`

## 已完成日志 SHA-256

- `lock-before-fix.log`: `23e975b7d6eea667283dec5ef1e09ce87769babce3c3760ee8b22b442ca3b936`
- `sqlite-regression.log`: `daf8dc012d43867c69400275952b35377313abf0f4a895a50e0f7bc4d1afc439`
- `pg-regression.log`: `dfbd5ea876a078659233bf3f7292aba8cb94d798018145d34b96e8e3af3819ab`
- `pg-lock-final.log`: `1c4016232dac5afee92430fb567e0d639f33e2d1ba339ca4f49a3cb40a0f11c3`
- `baseline-backend.log`: `a9b2de34db9789d27fb044173251685c281ae550acc12eec731deb627c14172d`
- `baseline-frontend.log`: `cf76ae921db33d3a55d270f2fbf275de19e7350d2e231a4b478c1ffdec0c4582`
- `browser.log`: `e71a176c16e76e18695e1abc0206e7894484ba9a9b78e444a0d711b103b21c27`
- `build.log`: `da89306285a8bed765562042da585f9bf4effe1f8339a9aa86a4797d523837ce`

## 最终全量与隔离重跑日志 SHA-256

- `final-backend.log`: `c6dff862740a037af52cd4bd4396db3f1adc616886b2b1e83c8fee18ff10abe0`
- `pg-clean-quota.log`: `e9005097a599f4446fa1456db374b9fce383f25fd14f41a7dc0bcf9cc6068f0a`
- `pg-clean-upgrade.log`: `49f554077ee7778519dbea6ef51108f8554ef4d80bac36db169b5cb8cf1bd61d`
