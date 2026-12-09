# 折扣券锁超时释放浏览器验收（2026-12-09）

真实本地 Chromium 与 SQLite 流程：

1. 管理员创建折扣活动并发布，用户领取 20% 折扣券。
2. 用户创建人工订单，券进入 `locked`。
3. 直接把该券 `locked_until` 改到 5 分钟前，模拟订单长时间未处理。
4. 用户打开 `/activities`；服务端在读取优惠券列表时先释放过期锁，页面显示该券为可用。
5. 页面显示“20% 折扣券 · 下单时填写代码抵扣”和“下单抵扣”，没有“兑换”按钮。
6. 用户再次创建人工订单，使用同一张券成功，订单金额 ¥15.20。

## 结果

`run.json`：`coupon_visible=true`、`discount_label=true`、`redeem_hidden=true`、`card_button_count=0`、第二笔订单金额 `1520` 分，`passed=true`。该证据不是微信/支付宝真实扣费，也不证明后台定时清理。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-coupon-expiry-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```
