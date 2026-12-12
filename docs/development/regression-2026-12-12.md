# 订单、登录与本地数据回放

[开发导航](README.md) · [开发顺序](next.md) · [全站和 AI 集成](integration-2026-12-12.md)

**新增证据见[累计修复候选复测](#累计修复候选复测)。** 下方主线结果与后续分支结果按提交分开记录。

2026-12-12 在 [主线 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) 做隔离复核。以下按实际验证层次交接。只使用临时 SQLite 和内存中的合成数据，未访问生产账号和支付渠道。

## 旧券与人工订单

[问题 #234](https://github.com/2667598938/yanshi/issues/234) · [路由](../../server/app/routers/operations.py) · [人工订单服务](../../server/app/services/operations.py) · [折扣计算](../../server/app/services/coupon.py) · [已有优惠券测试](../../server/app/tests/test_order_coupons.py)

Python 3.13 下在临时文件中用当前模型建表，创建一名合成会员、月卡及两张券，支付模式设为 `manual`。直接调用路由处理函数 `create_manual_order` 与 `cancel_manual_order`，每次用独立幂等键，另开数据库会话核对持久化结果。使用的测试依赖缺少全应用导入所需的 `bleach`，本地 HTTP 测试客户端初始化也未完成。本轮只覆盖函数到数据库，未重跑旧库升级或完整 HTTP 链路。

| 用例 | 应付和抵扣 | 订单、券和账本 |
| --- | --- | --- |
| 不使用券 | 应付 1,900 分，抵扣 0 分 | 可取消 |
| `discount`，`percent_off=20` | 应付 1,520 分，抵扣 380 分 | 创建后锁定，取消后恢复 `active` |
| `discount`，只有 `days=1`、`units=1` | 抛出 `ApiError`，状态 500，业务码 50001 | 订单总数仍为 2，人工账本仍为 0 行，旧券仍是 `active` |

修复时先把缺比例的历史券放进 [下单测试](../../server/app/tests/test_order_coupons.py)，补查询、人工下单、线上订单报价与取消回归。保留历史金额和有效券行为，缺比例时给用户和运营明确处理路径，不自行补算优惠。

## 三组前端中断回放

Node.js 22.17.0 使用 VM 模块载入主线源码。用内存存储、简化的状态容器和故障注入替代浏览器数据库与外部请求。每次重载保留存储、重新创建模块或状态。以下结果用于定位失败分支，真实浏览器和跨账号验收另做。

| 场景 | 注入条件和对照 | 观察结果 | 下一项回归 |
| --- | --- | --- | --- |
| [游客记录 #197](https://github.com/2667598938/yanshi/issues/197) | 用 [initDb](../../web/src/db/index.js) 读取一条 900 秒的已完成记录。第一次 `sessions.bulkPut` 抛错，之后正常，再启动两次 | 三轮合计只尝试写入 1 次，完成标记为 1，源记录仍在，导入 0 条。无故障对照导入 1 条 | 失败后仍可重试，成功后始终只有 1 条。验证原生 IndexedDB 事务中止及游客记录隔离 |
| [登录恢复](../../web/src/stores/auth.js) | 相同的已缓存用户分别调用 `restore`、`tryRefresh`，模拟 401、403、429、503、断网 | 401、403 两条路径都清除身份。503 和断网都保留。429 仅 `restore` 清空身份和缓存，`tryRefresh` 保留 | 在 [恢复测试](../../web/tests/auth-restore.test.js) 加启动限流与重试，核对缓存身份、有效令牌及换号边界 |
| [旧错题迁移](../../web/src/stores/mistakes.js) | 用字符串复习日期的旧记录调用 `load`，在本地写入后让第一次 `enqueueRecord` 抛错，再重载两次 | 已保存的日期类型变为数字。三轮合计入队尝试 1 次，成功 0 次。无故障对照成功 1 次 | 在 [出队与同步回放](../../web/tests/mistake-legacy-outbox-roundtrip.test.js) 补原子写入或中断恢复，确认仅原账号入队一次 |

[双标签计时](../../web/tests/guest-timer-two-tabs.test.js)属于 #197 的另一场景。本轮未重跑。仍需验证旧标签暂停、保存和清理都不会覆盖新会话，原标签关闭后另一标签可正常接管。

## 后台订单深链接

**静态核对发现路径不一致。** [后台动态接口](../../server/app/routers/admin.py)生成带订单号的 `/admin/manual-orders/{order_no}`，[驾驶舱](../../web/src/views/AdminCockpitView.vue)直接跳转到该链接。[前端路由](../../web/src/router/index.js)只注册后台列表 `/admin/manual-orders`，[人工订单页](../../web/src/views/AdminManualOrdersView.vue)将选中的订单放在组件状态。[驾驶舱测试](../../server/app/tests/test_cockpit.py)验证动态有链接，未检查前端能否打开对应订单。

后续用两笔未支付的合成订单验证从动态进入 A、筛选后选择 B、刷新、后退、前进和手工打开链接，核对列表、详情与地址一致。再测无权限、订单不存在和快速切换时迟到的响应。全程核对支付与账本无变化。本轮未做浏览器验收。

## 是否已由其他分支修复

在 [#230 固定候选](https://github.com/2667598938/yanshi/tree/82329decb6ee7ae238042fa256ab4f87926cc8eb) 回读相关源码后，仍能看到缺比例的 500 分支、游客失败后写完成标记、启动刷新清理 429 和错题先保存再入队的顺序。后台人工订单页的改动以样式为主。该判断只涉及这些位置，未在该候选运行上述测试。

旧交接的 `ee662df` 尚未定位到可复核的 Git 对象。接手时按行为逐项验证，保留已有可用修复和原始证据。

## 累计修复候选复测

本节只对应 [#236 · 9a89aa82](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e)。该分支仍为草稿。上面的主线复现保留作对照。[文件重叠与迁移检查](recovery-2026-12-12.md)单列。

### 已有候选修复

2026-12-13 补充了[站内刷新和 AI 历史的失败用例](replay-236/README.md)以及[旧版已丢失队列的升级结果](replay-236/README.md#同一候选的其他交接)。下表的启动和首次迁移结论仅适用于对应路径。

| 复查对象 | 已有改动 | 集成后要再查 |
| --- | --- | --- |
| [启动限流](https://github.com/2667598938/yanshi/commit/0ba3137147c4628ffa1c9a23137c329bcef93594) | 429 保留缓存身份，可重试。401 和 403 清理身份 | 换号后迟到的刷新响应和离线重启 |
| [旧错题](https://github.com/2667598938/yanshi/commit/80bbe56ec6856ac97c1052980899922522698f37) | 在写事务中重读、改日期和入队。失败可回滚，重新打开只入队一次 | 更早版本已转换日期却丢失队列的记录，需对照云端版本 |
| [后台人工订单](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | 订单号和筛选进入地址，刷新、前进、后退及延迟响应有回归 | 无权限、不存在的订单和跨账号访问 |

从候选归档单独安装锁定依赖。Node 24.24.0 下两份 Node 测试共 5 项通过，以下 7 个 Vitest 文件共 29 项通过。在 Python 3.12 下，以下 5 个后端文件共 16 项通过。测试中的双标签用例覆盖第二次启动和清除过期快照，未覆盖旧标签随后写回。

```bash
cd web
npm exec -- vitest run --maxWorkers=3 tests/auth-restore.test.js tests/auth-switch.test.js tests/sync.test.js tests/mistake-legacy-outbox-roundtrip.test.js tests/admin-manual-order-navigation.test.js tests/guest-timer-two-tabs.test.js tests/ai-demo.test.js
cd ../server
python -m pytest -q app/tests/test_order_coupons.py app/tests/test_room_transfer_candidate.py app/tests/test_room_transfer_readback.py app/tests/test_ai_history_forks.py app/tests/test_migration_consistency.py
```

### 仍能复现的旧券问题

2026-12-13 已补入[可执行回放和四个固定版本的结果](replay-234/README.md)。下表保留首次在 #236 上的记录。

用 [旧版 b45d4146](https://github.com/2667598938/yanshi/commit/b45d41461066a55b39070834ddd1bcc3e39f40c5) 通过 FastAPI 测试客户端在独立 SQLite 发行两张折扣券并由合成会员领取。另建人工、沙箱各一笔无券订单。升级到 #236 时沿用同一组临时测试密钥，执行 Alembic 升级、模型差异与外键检查，随后用原账号重新登录。

| 数据 | 人工订单 | 沙箱订单 |
| --- | --- | --- |
| 原无券订单 | 应付 1,900 分，抵扣 0 | 应付 1,900 分，抵扣 0 |
| 旧券 `days=1`、`units=1`，缺 `percent_off` | HTTP 500，业务码 50001 | HTTP 500，业务码 50001 |
| 旧券 `percent_off=20` | 应付 1,520 分，抵扣 380 分 | 应付 1,520 分，抵扣 380 分 |

失败请求前后订单总数不变，缺比例的券始终显示 `active`。正常折扣券在每次取消后恢复 `active`，两类账本和支付记录均为零行。未调用商户。[#234](https://github.com/2667598938/yanshi/issues/234) 仍需同时覆盖券列表、人工和在线下单。

### 仍能复现的游客问题

2026-12-13 补充了[三版复测命令](replay-197/README.md#复测命令)。下表首行的“恢复”指 store 刚载入时读到旧 ID。继续执行 [resumeOnLoad](replay-197/README.md#计时交接) 后，已结算的旧快照被清理，第二轮仍无法找回。另见[中止一次后的导入结果](replay-197/README.md#旧记录导入)。

在本机 Vite 页面通过应用的 Pinia store 和原生 IndexedDB 回放 [#197](https://github.com/2667598938/yanshi/issues/197)，Chromium 158.0.8127.0，每组使用独立浏览器上下文。仅验证存储和状态逻辑，没有改动路由。

| 步骤 | 观察结果 |
| --- | --- |
| A 启动，B 打开并恢复同一 ID。A 结束第一轮并启动第二轮，确认共享快照已切到新 ID。B 暂停旧计时，关闭 A 后重开 | 恢复了第一轮的旧 ID，第二轮被覆盖。数据库中已有一条第一轮记录，待同步队列为空 |
| A 启动后直接关闭，B 恢复并结束 | 保持原 ID，保存一条记录，待同步队列为空 |
| 本机旧数据放一条 900 秒记录，仅在首次写入 `sessions` 时中止原生事务，重新打开两次 | 第一次报 `BulkError`，完成标记已为 1。三轮均导入零条，源记录仍在 |
| 同一旧记录，无故障，重复打开两次 | 三轮始终只有一条 900 秒记录。两组的待同步队列均为空 |
