# 商业化与客服浏览器验收（2026-12-08）

环境：本地后端 `127.0.0.1:8000`（SQLite，迁移至 `2d66c502455e`，已 seed）、前端 `127.0.0.1:27341`，Chromium `146.0.7680.31`。

流程：

1. 管理员把支付模式切到 `sandbox`，创建测试成员。
2. 浏览器登录测试成员 → `/vip` 显示购买按钮 → 创建会员月卡订单 → 订单页点击“沙箱模拟支付” → 状态“已开通”。
3. 同一成员在 `/support` 提交支付咨询工单 → 进入工单详情。
4. 独立浏览器上下文登录管理员 → `/admin/commerce` 显示商业化与财务页面与沙箱模式 → `/admin/support` 能看到该工单。

结果：`run.json` 记录 `order_fulfilled=true`、`admin_commerce=true`、`admin_support=true`。唯一控制台错误是登录前 `POST /api/v1/auth/refresh` 的预期 401 探测。

证据 SHA-256：`95b1ba1a9e639c559bfbe3aaa983ef33599abb2e1cffc87aecb5967ac7281006`。

边界：这是 **sandbox** 验收，不代表微信/支付宝真实收款、退款或商户账单已通过；真实渠道仍需商户凭证与联调。
