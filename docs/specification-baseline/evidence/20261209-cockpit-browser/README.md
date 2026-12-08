# 运营驾驶舱浏览器验收（2026-12-09）

环境：本地后端 `127.0.0.1:8000`（SQLite）、前端 `127.0.0.1:27341`，Chromium `146.0.7680.31`。

流程：API 创建普通用户、人工订单、客服工单；管理员浏览器打开 `/admin/cockpit`，确认待办卡片、人工实收、近期业务动态显示真实记录；点击“人工订单待处理”跳转到人工订单后台。

结果：`run.json` SHA-256 `7b2a0ec27a6bf568ffe731713d4b2e4d2a001f3a46246ac5c6b6149c743e87b3`；`queues_visible=true`、`activity_visible=true`、`queue_link_works=true`、`console_errors=[]`、`failed_responses=[]`。登录前 `/auth/refresh` 的 401 单独记为预期探测。

边界：这是本地开发库验收，不代表生产收入、真实支付或独立审计；人工实收只含人工流水 cash 科目。
