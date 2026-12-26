# 帮助文章反馈处置

用户对帮助文章点“未解决”时可填写最多 500 字评语；管理员在 `/admin/help` 的“反馈”页查看、备注并处置。该流程只处理文章质量反馈，不等同于客服工单。

## 用户侧

- 入口：`/help` 文章详情底部“这篇文章对你有帮助吗？”。
- 每个用户每篇文章只有一条反馈；再次提交会覆盖原反馈，并把状态重置为 `open`、清空处理人/处理时间/管理员备注。
- 反馈保存 `helpful`（有帮助/未解决）、`comment`、`created_at/updated_at`。
- 用户端不展示“已处理/忽略”状态，也不允许回复管理员备注；需要人工答复请走 `/support` 工单。

## 后台侧

- 入口：`/admin/help` → “反馈”标签页。
- 筛选：状态（待处理 `open` / 已处理 `handled` / 已忽略 `ignored`）、结果（有帮助 `helpful=true` / 未解决 `helpful=false`）。
- 搜索：评语优先走 SQLite FTS5 全文索引（3 个字符起），文章标题/用户昵称仍做模糊匹配；搜索条件与状态/结果筛选同时生效。
- 每条反馈展示文章标题、用户昵称、结果、评语、提交时间；待处理行提供备注输入和“标记已处理”“忽略”按钮。
- 支持多选/全选后批量处置；批量动作与备注逐条写入 `help_feedback_events`。
- 支持按当前筛选/搜索导出 CSV（带 BOM 与 CSV 注入防护）；已处理行可查看“处理历史”。
- 状态只能改为 `handled` 或 `ignored`；备注最多 500 字，可留空。
- 处理人记录当前管理员账号；处理时间由服务端写入，不能由客户端指定。
- “待处理反馈”统计指 `status=open` 的全部反馈；“未解决”统计指 `helpful=false` 的反馈，二者口径不同。

## 接口

反馈列表、导出、历史、单条和批量处置以及帮助统计都依赖 [`get_admin`](../../server/app/deps.py)。按[固定 API 规范](../specification-baseline/spec/09-api-sync.md)区分认证、角色和资源。T216 旧表的“非管理员返回 401/404”已更正，接口权限未变。

| 请求身份和条件 | HTTP / 业务码 | 排查动作 |
|---|---|---|
| 无访问凭据、无效凭据或会话已撤销 | 401 / 40101 | 核对登录会话。过期访问令牌单列为 401 / 40102 |
| 已登录普通用户，含反馈提交人本人 | 403 / 40301 | 后台操作需要管理员权限。存在和不存在的编号返回相同拒绝结果 |
| 管理员读取不存在的反馈历史，或处置的编号不存在 | 404 / 40401 | 刷新列表并重新核对编号。批量请求中有缺失编号时整批不写入 |
| 管理员按条件查询无结果 | 200 / 0 | 核对筛选条件，允许返回空列表 |

- `GET /api/v1/admin/help/feedback?status=open&helpful=false&q=&offset=0&limit=20&paged=true`：管理员读取反馈；`paged=true` 返回 `{items,total,offset,limit,has_more}`，不传 `paged` 仍返回数组，保持旧调用兼容。
- `PATCH /api/v1/admin/help/feedback/{feedback_id}`：body `{"status":"handled"|"ignored","note":"..."}`；非法状态 400。
- `POST /api/v1/admin/help/feedback/bulk`：body `{"ids":[...],"status":"handled"|"ignored","note":"..."}`。
- `GET /api/v1/admin/help/feedback/export?status=&q=`：导出 CSV。
- `GET /api/v1/admin/help/feedback/{feedback_id}/history`：返回处置轨迹。
- `GET /api/v1/admin/help/summary`：返回 `feedback_open`、`feedback_negative_open` 等统计。
- `GET /api/v1/admin/cockpit`：`queues.help.feedback_open` 供驾驶舱待办展示。

## 数据与迁移

- 表 `help_feedback` 新增：
  - `status varchar(12) not null default 'open'`，索引 `ix_help_feedback_status`。
  - `admin_note varchar(500) not null default ''`。
  - `handled_by` 外键 `users.id`，可空。
  - `handled_at datetime`，可空。
- 迁移 `a2c4e6b8d0f2_help_feedback_handling.py`，依赖 `f1d3b5c7e9a2`；`c1d2e3f4a5b6_help_rich_versions.py` 增加版本与反馈事件表；`e3f4a5b6c7d8_richtext_shifts_fts.py` 增加帮助/反馈 FTS5 索引与触发器。
- 升级：`DATABASE_URL=sqlite:///./data/dev.sqlite PYTHONPATH=. alembic upgrade head`。
- 空库验证已通过 `upgrade → downgrade -1 → upgrade` 与 `alembic check`。

## 已验证

- T216 在 [SQLite](../../server/app/tests/test_help_integrity.py) 和 [PostgreSQL](../../server/app/tests/postgres_operations_check.py) 运行同一权限用例。核对拒绝时无数据、无 CSV 下载、反馈不变、无处置事件及成功审计，管理员随后可正常处理。

- 后端 `app/tests/test_help_feedback.py`：用户未解决反馈 → 管理员按 open/negative 筛选可见 → 标记 handled 并写备注 → 用户修改反馈后重新 open；summary/cockpit 计数同步。
- 浏览器证据 `docs/specification-baseline/evidence/20261209-help-feedback-browser/`：待处理反馈可见、备注后标记已处理、已处理列表显示备注、待处理数减 1、驾驶舱显示一致。
- 搜索分页证据 `docs/specification-baseline/evidence/20261209-help-feedback-search-browser/`：21 条命中分两页（20+1），搜索单一评语后只剩 1 条。

## 未做

- 已提供 FTS5 全文索引、分页、批量处置、CSV 导出与处理历史；短词回退模糊匹配。
- 无低分/未解决自动通知、回访、文章作者指派或 SLA。
- 反馈处置不自动修改文章内容或下线文章；需要修订时到文章编辑器另存版本。

## 发布前复核（A31）

- 普通端检索、推荐、详情与反馈只接受启用分类下的已发布文章。停用后，后台仍可查阅历史。遇冲突 409 先刷新，勿重建同标识数据。
- SQLite 有对应全文索引且查询词足够长时使用 MATCH 子查询。其他路径包括 PostgreSQL 在内使用模糊匹配。应以相同条件核对分页总数、末页与导出，保留单页至多 100 条、CSV 至多 10000 条。
- 管理变更和审计一次提交。审计故障先暂停发布与处置，核对文章版本、状态、操作人、反馈状态与历史，不自动补造历史审计。修复后用隔离账号验证失败不生效、恢复后只写一次，再恢复入口。回退无需降库，旧版本的停用分类和检索问题须保持隔离。
