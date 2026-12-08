# 实时公告与消息浏览器验收（2026-12-09）

本目录保存真实 Chromium 验收：用户首页通过短期票据建立 SSE 连接；管理员在页面打开期间发布公告，首页公告条和消息中心无需刷新即可出现新内容。

- 页面：用户首页 `/`、消息中心 `/messages`。
- 视口：1366×900。
- 通过项：`sse_connected=true`、`home_notice_without_reload=true`、`message_list_initial=true`、`message_list_without_reload=true`。
- 控制台：`console_errors=[]`、`failed_responses=[]`；登录前 `/auth/refresh` 401 为既有探测，不计业务失败。
- 截图：`01-home-sse-notice.png`、`02-messages-sse.png`。

运行命令：

```bash
YANSHI_ADMIN_PASSWORD=*** python3 smoke.py
```

`run.json` 为本次真实运行输出；公告优先级使用测试内固定高值，仅用于避免被历史公告挤出首页三条，不代表产品默认排序。`run.json` SHA-256 与 `smoke.py` SHA-256：

- `run.json`：`afa2e32ccd4a03c7a30f7ed76795c709bec137745f329a379e5084cc71c3a272`
- `smoke.py`：`2a7beb414e7ca41e0ae736caef677f7b6534f4d612bee1988e699a2e4da4cf4b`
