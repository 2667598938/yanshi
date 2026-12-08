# 人工交易浏览器验收（2026-12-08）

环境：本地后端 `127.0.0.1:8000`（SQLite，迁移至 `8f3a1c6d2e4b`）、前端 `127.0.0.1:27341`，Chromium `146.0.7680.31`。

流程：

1. 管理员切换支付模式为 `manual`，配置官方微信客服联系方式。
2. 浏览器登录普通成员 → `/vip` 显示“人工购买”和官方联系方式 → 创建人工订单 → `/manual-orders/{orderNo}` 显示“待联系”。
3. 用户点击“我已联系管理员，标记待付款” → 状态“待付款”→ 上传付款凭证 → 状态“待审核”。
4. 独立管理员上下文 → `/admin/manual-orders` 看到订单与凭证 → 点击“确认已收款” → “开通/发放” → 状态“已履约”。
5. 用户刷新订单页看到“已履约”；`/support` 也展示官方联系方式。

结果：`run.json` 记录 `contacted=true`、`proof_submitted=true`、`admin_confirmed=true`、`admin_fulfilled=true`、`user_sees_fulfilled=true`、`support_contacts=true`、`console_errors=[]`、`failed_responses=[]`。`run.json` SHA-256：`1746fa8e52c66c303715338d8e58ae11cea0f302d5e62aadbcd30f54b117ce10`。

证据文件：

- `01-manual-order.png`：用户端人工订单与联系方式
- `02-proof-submitted.png`：提交凭证后待审核
- `03-admin-fulfilled.png`：后台确认并履约
- `smoke.py`：可复跑脚本，需 `YANSHI_ADMIN_PASSWORD`；管理员测试账号 `browser-admin@test.com` 仅本地开发库存在，不写入仓库口令
- `run.json`：运行结果

边界：这是人工交易验收，不代表微信/支付宝真实收款或渠道账单已通过。真实支付仍需商户凭证与联调，且保持关闭。
