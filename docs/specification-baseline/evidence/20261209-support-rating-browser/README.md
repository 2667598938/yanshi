# 客服满意度浏览器验收（2026-12-09）

真实本地 Chromium 流程：

1. 管理员创建测试会员；用户经 API 建工单；管理员把工单改为 `resolved`。
2. 用户登录 `/support/{ticket_no}`，看到“服务评价”卡片。
3. 选择 5 星，填写“响应很快，说明清楚。”，提交后页面只读显示 5.0 分、评语和评价时间。
4. 管理员打开 `/admin/support` 同一工单，详情显示评分、评语和时间。
5. 管理员打开 `/admin/cockpit`，客服队列卡片显示“满意度 5.0 · 1 人评价”。

## 结果

- `run.json`：`rating_form_visible=1`，用户评价文本、后台评价文本、驾驶舱展示均通过，`passed=true`。
- 截图 01：用户评分表单；02：提交后只读；03：后台详情；04：驾驶舱统计。
- 该证据只证明评分记录与展示，不证明低分补偿、客服处罚或退款。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-support-rating-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```

依赖本地后端 `127.0.0.1:8000`、前端 `127.0.0.1:27341` 与 Chromium `/usr/local/bin/chromium`。
