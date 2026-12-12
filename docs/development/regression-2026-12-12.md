# 订单、登录与本地数据回放

[开发导航](README.md) · [开发顺序](next.md) · [全站和 AI 集成](integration-2026-12-12.md)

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
