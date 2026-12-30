# PAY-13 重复到账和关单后到账

[草稿 #301](https://github.com/2667598938/yanshi/pull/301) 接续 [#300](https://github.com/2667598938/yanshi/pull/300)。规范版本 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码父提交 `b9ffbdd863204910b7e8380bb8ff549a293d3d45`，候选 `03cf097d26a9ebbe5642b6deac85cc73f6572aa4`，候选树 `34f31aaee916ebb7838ca92ba80da0869338ffbb`。已比对 GitHub 与本地重建的整树及相对父提交的 11 个文件。范围覆盖 COM12-T51、COM12-T52 及 COM-D09-R03 中的重复履约保护。

## 验证结果

- 模拟微信超时后的签名查询与先到回调返回不同交易号时，仅原交易履约，另一笔独立核对。测试支付宝回调用临时 RSA 密钥签名，错签、错应用、错商户、错金额、冲突事件、跨订单交易被拒绝。两笔成功通知并发时仅一笔发放会员，优惠券仅使用一次，正常现金和会员流水各一条。
- 关闭订单释放优惠券后，新订单可继续占用原券。旧订单迟到到账保持关闭，重试不产生第二条复核记录。已退订单和未完成发放的订单不因异常交易再次发放。强制写入复核证据失败时整笔回滚，重试后可恢复。
- 对账按原流水保留差异，独立登记新交易，不开通待支付订单。普通账号无法查看或操作复核队列。管理员复核一次，结果与首个事件保留在日记录和导出中。跨日期待办不受查询日期和批量查单开关影响。
- 支付回归分批覆盖 SQLite 96 个用例和 PostgreSQL 24 个用例，两个数据库有重合，不累加为不同用例。首次发现沙箱直接支付时，查询券锁会提前写入未填单号的流水，已改为字段齐全后才加入会话。加入批量对账后的整组分别为 95 成功、1 失败及 23 成功、1 失败，同一失败是同交易漏入账被误标为单号不符。修正为只对不同交易号尝试异常登记后，两库各重跑 9 项对账相关用例通过，包含原失败。未修改原有测试断言。
- 前端 11 个文件 59 项通过，生产构建、改动文件 Prettier、Ruff 和 git diff --check 通过。部分组件测试有本地 3000 端口拒绝连接日志，构建提示原有动态导入未分包。临时 FastAPI 服务、本地生产构建、Chromium 390 和 1280 像素视口核对两类异常无横向溢出，桌面复核并刷新仍为已处理。
- SQLite 和本机 PostgreSQL 17 两次升级到 `e75bac8149df`，结构检查无差异。无异常时降级至 `b31a4d8e76c2` 后再升级，旧流水仍在。加入关单后到账记录后降级按预期拒绝，原流水、异常流水、事件和复核记录完整。

## 复跑

Python 3.12。在 server 下运行。PostgreSQL 复跑使用本机专用临时集群的 Unix 套接字和一次性测试插件，每个 client 替换 make_database 为独立随机 schema 的连接，清理该 schema 后关闭连接。插件仅供本次隔离验证，未改变仓库默认测试数据库。

```bash
suites=(app/tests/test_{payment_adapters,commerce,commerce_notices,commerce_checks,commerce_reservations,integrity_workflows,refund_expiry,merchant_bills,checkout,order_coupons,order_recovery,operations}.py app/tests/test_{payment_sync,payment_exceptions}.py)
checks=(app/tests/test_commerce_checks.py app/tests/test_payment_exceptions.py::test_reconciliation_only_records_exceptions)
python -m pytest -q -n 3 "${suites[@]}"
python -m pytest -q "${checks[@]}"
python -m pytest -p pg_checkout -q -n 2 app/tests/test_{payment_exceptions,payment_sync,commerce_checks}.py
python -m pytest -p pg_checkout -q "${checks[@]}"
```

在 web 下运行。

```bash
node_modules/.bin/vitest run tests/{checkout,checkout-timeout,orders-payment-availability,http-account,http-query,http-stream,refund-request,p5-billing,commerce-checks,manual-order-credits,admin-refund-expiry}.test.js --maxWorkers=3
npm run build
```

## 边界

真实扣费仍关闭。仅测试进程内向本地适配器提供合成凭据及模拟通道，不发真实下单、退款、扣费请求。复核不会结算异常款。任何退款或补发均需独立授权。完整项目测试、独立审计、真实商户联调和发布验收各自登记。本记录只覆盖上述定向验证，未合并，未部署。
