# PAY-12 下单超时与原渠道查单

[草稿 #300](https://github.com/2667598938/yanshi/pull/300) 接续 [#299](https://github.com/2667598938/yanshi/pull/299)。规范版本 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码父提交 `4a2ab070df57eddc8c19d933959fa135512a13c6`，代码候选 `3074bb6287c54f04e3b89c68edb26d2ece829caa`，候选树 `ce36d72d81b5eecc3d8ce009a35b6424b25c1c2a`。覆盖 COM12-T49 及 COM-D09-R03 的原单恢复。使用 GitHub 固定版本归档工作，提交通过 GitHub 连接器创建，已比对候选树和相对父提交的 13 个文件。

## 恢复边界

- 确认页在当前浏览记录保存本次提交编号、账号标识、商品展示字段和确认条件。券码从本人券列表按券编号恢复，读不到时先查订单。页面加载不会提交购买。用户主动重试时复用原请求，后端先按购买者和提交编号查重。浏览器无法保存记录时，仍可在当前页面重试或到订单列表核对。
- 发起渠道支付前持久化原商户单号、待核实流水和优惠占用。模拟微信接收请求时，测试从独立连接核对已提交的记录。丢失响应后，刷新只向原渠道查这个单号，查单不创建支付。查单等待期间释放订单锁，回包后重新上锁并读取当前状态。到账与发放复用回调路径。
- 查单只接受本人原订单，单个账号每分钟最多 12 次。未确认到账、签名或交易信息有误、渠道超时均不会释放优惠或发放权益。暂停新支付后仍可核对历史交易。已支付但发放中断的订单，确认已验证流水后可重试开通，仍受退款保护。
- 前端结算与支付请求的等待上限为每次请求 15 秒。冻结、退款、结算金额和真实支付开关保持原配置。无数据迁移。回退前保留未决流水、券锁和已确认到账的原订单，禁止将超时视为失败或重发扣款。

## 回归

在 `server` 下使用 Python 3.12 和仓库锁定依赖。以下命令退出码均为 0。

```bash
suites=(app/tests/test_{payment_adapters,commerce,commerce_notices,commerce_checks,commerce_reservations,integrity_workflows,refund_expiry,merchant_bills,checkout,order_coupons,order_recovery,operations}.py)
python -m pytest -q "${suites[@]}" --disable-warnings
python -m pytest -q -n 3 --tb=short "${suites[@]}" app/tests/test_payment_sync.py
ruff check app/services/{payment_adapters,commerce}.py app/routers/commerce.py app/tests/test_payment_sync.py
ruff format --check app/services/{payment_adapters,commerce}.py app/routers/commerce.py app/tests/test_payment_sync.py
```

父版本 SQLite 78 项通过。按现有文件核对，payment_adapters、commerce、commerce_notices、commerce_checks、commerce_reservations、integrity_workflows、operations、order_coupons 共 56 项，checkout 与 order_coupons 共 12 项，其中用券 6 项重叠。没有首轮 11 项的逐项清单。候选 SQLite 共 86 项通过，含 8 项新增用例。基线 1 条、候选 4 条 OpenTelemetry 弃用警告。

PostgreSQL 17.12 另用临时数据库，逐例创建独立 schema。通过临时 pytest 插件将测试应用的 make_database 指向该 schema，保留原建表、种子、登录和接口逻辑。运行 `test_checkout.py`、`test_order_coupons.py`、`test_order_recovery.py`，19 项通过。运行 `test_payment_sync.py`，8 项通过。两次退出码均为 0，各有 1 条相同的弃用警告。覆盖并发查单、回调先到、超时、错误商户及应用、错单、错金额和币种、重试开通、暂停收款、账号隔离和沙箱隔离。与 SQLite 结果分开统计。

在 `web` 下使用 Node 24 和 npm ci，以下检查通过。

```bash
node_modules/.bin/vitest run tests/{checkout,checkout-timeout,orders-payment-availability,http-account,http-query,http-stream,refund-request,p5-billing,commerce-checks,manual-order-credits,admin-refund-expiry}.test.js --maxWorkers=3
node_modules/.bin/prettier --check src/api/{http,index}.js src/views/{Vip,Orders}View.vue tests/{checkout,checkout-timeout,orders-payment-availability}.test.js
npm run build
```

前端 11 个文件共 58 项通过，组合测试仍有 localhost:3000 连接拒绝日志。构建保留分包及耗时提示。

## 浏览器复验

使用 Chromium、本地生产构建、FastAPI 临时库和合成微信签名。首次重载时页面尚在读取，浏览器脚本的 5 秒断言超时。将测试等待上限调至 30 秒后复测。最终 390 和 1280 像素两种宽度均通过，无横向溢出。

1. 选 19 元月卡和八折券，确认抵扣 3.80 元，实付 15.20 元。服务器创建订单后由测试拦截器丢弃响应。
2. 刷新会员页，核对没有自动重提。点击「重试原订单」，两次请求的提交编号、优惠和确认条件完全相同，进入同一订单。
3. 发起一次模拟微信下单，渠道读取到已保存的商户单号和券锁后模拟读取超时，不发送回调。页面进入核实中，未显示再次付款和取消入口。
4. 390 宽点击「刷新支付状态」，1280 宽重新加载订单。每轮均只发出 1 次渠道下单和 1 次签名查单，订单显示已开通。现金和权益单次入账另由后端断言验证。

## 交付状态

开发自测。没有真实商户调用、扣费、合并或部署。父链与当前候选独审、完整 CI、真实交易联调和严格依赖门禁仍待通过。沿用上游 Pillow 安全扫描的发布阻断，本轮未重新扫描或申请豁免。
