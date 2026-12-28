# 帮助中心运行说明

对应帮助中心切片：分类、文章（纯文本/Markdown/可视化 HTML + 公开配图）、发布、站内检索、阅读量、版本历史、用户反馈、反馈批量处置/导出/历史与后台统计。用户入口 `/help`，后台入口 `/admin/help`，同时与 `/support` 客服工单互通。

## 1. 数据模型

`help_categories`：

- 名称、唯一标识 `slug`、图标、说明、排序、启用状态；
- 停用分类后，用户端分类列表和其下文章都不可见。

`help_articles`：

- 所属分类、标题、唯一 `slug`、摘要、正文、标签、精选、排序；
- `content_format`：`plain`、`markdown` 或 `html`；HTML 只允许白名单排版标签，写入时用 `bleach` 清洗；`image_keys`：最多 9 张公开运营图（`Attachment.biz_type=ops`）；
- `version` 为当前版本号；每次创建、修改或恢复都会写入不可变 `help_article_revisions`；
- 状态 `draft | published`；草稿仅管理员可见，发布后才进入用户检索；
- `views` 为文章详情打开次数，每次用户详情请求加 1。

`help_feedback`：

- 每篇文章每个用户只能有一条反馈，重复提交会覆盖原反馈；
- `helpful` 为有帮助/未解决，附带不超过 500 字说明；
- 处置动作与备注写入 `help_feedback_events`，用于后台“处理历史”。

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
- `GET /api/v1/admin/help/articles/{id}/revisions`
- `POST /api/v1/admin/help/articles/{id}/revisions/{revision_id}/restore`
- `POST /api/v1/admin/help/feedback/bulk`
- `GET /api/v1/admin/help/feedback/export`
- `GET /api/v1/admin/help/feedback/{id}/history`

## 3. 检索与展示

- 搜索优先走 SQLite FTS5 `trigram` 全文索引（标题/摘要/正文/标签，3 个字符起）；过短关键词或索引不可用时回退 `ilike` 模糊匹配。先过滤已发布且分类启用的文章，最多返回 100 条。全文命中按 BM25 相关度优先，分数相同或非全文路径按精选优先、排序值升序、ID 倒序。
- 后台文章编辑器支持纯文本、Markdown 和可视化富文本（contenteditable 工具栏）；HTML 正文入库前清洗，读取时再次清洗。
- 用户端只返回已发布文章；分类停用后文章不出现在列表、精选或搜索，不可打开或提交反馈。
- 纯文本保留换行；Markdown 先转义 HTML 再渲染标题/列表/链接；HTML 正文按白名单渲染，不允许脚本、事件属性和危险协议。
- 配图只接受运营公开图片 key，用户端通过鉴权附件地址展示。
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

- 已提供 FTS5 全文索引、可视化富文本编辑器和版本历史；全文检索复用 FTS5 内置相关度排序，不展示分数。
- 反馈可在 `/admin/help` 的“反馈”页筛选、单条或批量处置、导出 CSV、查看处理历史；用户再次修改反馈会重新变为待处理。详见 [help-feedback-operation](help-feedback-operation.md)。
- 分类停用不会删除文章，重新启用后文章恢复可见（仍需文章本身为 published）。
- 短词（少于 3 个字符）仍走模糊匹配；FTS 索引由迁移创建触发器自动同步，直接改库需执行重建或升级迁移。
