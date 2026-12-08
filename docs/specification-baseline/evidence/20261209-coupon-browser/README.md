# 折扣券人工订单浏览器证据（2026-12-09）

真实 Chromium 在本地 dev 环境验证：

1. 后台创建并发布 20% 折扣券活动，用户领取得到券码；
2. 用户 `/vip` 出现折扣券入口，选中券码后点击人工购买；
3. 人工订单金额 ¥15.20，显示原价、抵扣 ¥3.80 与券码；
4. 管理员确认收款并履约后，订单显示“已履约”，券状态为 `used`。

验收结束后支付模式保持 `manual`。本证据是人工交易 + 折扣券闭环，不代表真实在线收款。

## 文件

- `smoke.py`：Playwright + API 脚本，需 `YANSHI_ADMIN_PASSWORD`。
- `run.json`：断言结果。
- `01-vip-coupon.png`：会员页选券。
- `02-order-discount.png`：人工订单折后金额与抵扣明细。
- `03-order-fulfilled.png`：履约后的订单状态。

## SHA-256

```text
d16fd3a4e424fcb5910e0a220534cea0df04ada5efa8ec3cd56ef9f599547097  run.json
6801edffd68c17fd0cf19472be9568ef210ed7a4521c0881d32dbba1b0bfd24d  smoke.py
46f555c8ae17dcc75b8ee6c7b0a2a567388f4061bdea67e5bf5bd729fddc054d  01-vip-coupon.png
d7fe6adce97967175d65ba74b976b6f468c5904f98c754102c8cc6892ead4089  02-order-discount.png
a4ce6ef10755022a5d38f3769a285482b02609ac661fa8f6b0ca6e74f8425ea4  03-order-fulfilled.png
```
