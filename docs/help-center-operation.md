# 帮助中心运行说明

对应帮助中心切片：分类、文章、发布、站内检索、阅读量、用户反馈、反馈处置和后台统计。用户入口 `/help`，后台入口 `/admin/help`，同时与 `/support` 客服工单互通。

## 1. 数据模型

`help_categories`：

- 名称、唯一标识 `slug`、图标、说明、排序、启用状态；
- 停用分类后，用户端分类列表和其下文章都不可见。

`help_articles`：

- 所属分类、标题、唯一 `slug`、摘要、正文、标签、精选、排序；
- 状态 `draft | published`；草稿仅管理员可见，发布后才进入用户检索；
- `views` 为文章详情打开次数，每次用户详情请求加 1。

`help_feedback`：

- 每篇文章每个用户只能有一条反馈，重复提交会覆盖原反馈；
- `helpful` 为有帮助/未解决，附带不超过 500 字说明。

## 2. 接口

用户：

- `GET /api/v1/help/categories`
- `GET /api/v1/help/articles?category=&q=&featured=`
- `GET /api/v1/help/articles/{slug}`
- `POST /api/v1/help/articles/{slug}/feedback`

管理员：

- `GET /api/v1/admin/help/summary`
- `GET/POST /api/v1/admin/help/categories`
- `PATCH /api/v1/admin/help/categories/{id}`
- `GET /api/v1/admin/help/articles`
- `GET/POST /api/v1/admin/help/articles`
- `PATCH /api/v1/admin/help/articles/{id}`
- `POST /api/v1/admin/help/articles/{id}/publish`
- `POST /api/v1/admin/help/articles/{id}/unpublish`

## 3. 检索与展示

- 搜索对标题、摘要、正文做 `ilike` 模糊匹配，最多返回 100 条，按精选、排序值、ID 倒序。
- 用户端只返回已发布文章；分类停用后其文章不可读。
- 正文按纯文本渲染，保留换行；不执行 HTML，不引入 Markdown 渲染漏洞。
- 首页帮助入口位于客服页顶部“先查帮助中心”，文章底部提供“仍然没解决？提交客服工单”。

## 4. 统计口径

`GET /api/v1/admin/help/summary` 从业务表聚合：

- `articles`：全部文章数；
- `published`：已发布文章数；
- `views`：所有文章累计打开次数；
- `helpful` / `not_helpful`：用户反馈条数；
- `feedback_open`：待处理反馈条数（`status=open`）；
- `feedback_negative_open`：待处理的“未解决”反馈条数。

这些不是客服满意度、工单解决率或独立访问人数。阅读量每次详情请求都增加，包含同一用户重复打开。

## 5. 边界与后续

- 当前没有全文索引、相关度排序、富文本、图片正文或文章版本历史。
- 反馈可在 `/admin/help` 的“反馈”页按待处理/已处理/已忽略筛选并备注处置；用户再次修改反馈会重新变为待处理。详见 [help-feedback-operation](help-feedback-operation.md)。
- 分类停用不会删除文章，重新启用后文章恢复可见（仍需文章本身为 published）。
- 搜索是数据库模糊匹配，文章量增大后需要全文索引或独立搜索服务。
