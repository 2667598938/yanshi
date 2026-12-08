# 在线支付适配器关闭态浏览器证据（2026-12-09）

真实 Chromium 在本地 dev 环境验证：

- 后台 `/admin/commerce` 显示“在线总开关关闭中”，微信/支付宝凭证“未配置”，支付模式可切到 `wechat`；
- 用户 `/vip` 在 `wechat` 模式且总开关关闭时显示“暂未开放”，没有购买按钮；
- `POST /api/v1/commerce/webhooks/wechat` 返回 503 `50303`，不创建支付、不履约；
- 验收结束后支付模式恢复为 `manual`。

没有配置真实商户凭证，也没有发生真实扣款；这是关闭态验收，不是真实收款验收。

## 文件

- `smoke.py`：Playwright + API 脚本，需 `YANSHI_ADMIN_PASSWORD`。
- `run.json`：断言结果。
- `01-admin-payment-mode.png`：后台在线总开关关闭与凭证未配置。
- `02-user-payment-closed.png`：用户会员页暂未开放。

## SHA-256

```text
c0b3beb83f58884e9b89331be9073cbffefd4c165907aa3680aba40bbcfa0134  run.json
6ecd098c8d6be8e862a8a59db1a5ee23d80ceb875ac2e610939a4bc4fb255284  smoke.py
34189260265ae51496697debb32d7dd455ced7cd56b07e45738cdabcb12b4797  01-admin-payment-mode.png
de6f0ad509993739bd4075035dd3b5920581ebfb46e29266ad90a372018c3531  02-user-payment-closed.png
```
