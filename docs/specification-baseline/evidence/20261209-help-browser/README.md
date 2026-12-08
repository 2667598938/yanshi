# 帮助中心浏览器验收（2026-12-09）

本目录记录真实 Chromium 对帮助中心切片的端到端验收。环境：本地后端 `127.0.0.1:8000`（SQLite，迁移至 `e5f7a9c1b3d4`）、前端 `127.0.0.1:27341`，Chromium `146.0.7680.31`。

## 流程

1. 管理员登录 `/admin/help`，页面新建分类与文章，保存草稿后发布。
2. 普通用户登录 `/help`，搜索“人工订单”，看到已发布文章。
3. 用户打开文章，正文、分类、标签与阅读数正常展示，提交“有帮助”反馈。
4. 管理员回到 `/admin/help`，看到文章、已发布状态、累计阅读、有帮助与未解决统计。

## 结果

见 `run.json`，SHA-256 为 `705636c01fc902b9a5b7f4990e5745c6817dc970d8ad0b4c97f83c3787c2f549`。`admin_created_published=true`、`search_visible=true`、`article_opened=true`、`feedback_submitted=true`、`admin_stats_visible=true`；`console_errors=[]`、`failed_responses=[]`。

登录前 `/auth/refresh` 的 401 是预期未登录探测，单独记入 `expected_auth_probes`，不计为业务失败。

## 边界

- 正文按纯文本展示，不渲染 HTML/Markdown；没有富文本编辑器。
- 统计是累计阅读和一次性用户反馈，不是客服满意度或工单解决率。
- 文章排序使用精选、排序值和 ID，不提供全文相关度评分。
