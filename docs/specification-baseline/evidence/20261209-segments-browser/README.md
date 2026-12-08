# 用户分群浏览器验收（2026-12-09）

环境：本地后端 `127.0.0.1:8000`（SQLite，迁移至 `f6a8b0c2d4e6`）、前端 `127.0.0.1:27341`，Chromium `146.0.7680.31`。

流程：创建带客服工单的普通用户 → 管理员在 `/admin/segments` 新建“提交过客服工单”规则 → 预览命中人数 → 保存 → 列表显示实时人数 → API 用该分群发布公告 → 用户首页公告条看到定向公告。

结果：`run.json` SHA-256 `7309adac4b2abdc24853b572409e730dc2690f433b05db00d614e4dd414057f2`；`preview_works=true`、`segment_card_visible=true`、`targeted_notice_visible=true`、`console_errors=[]`、`failed_responses=[]`。

登录前 `/auth/refresh` 的 401 记入 `expected_auth_probes`；群组在线心跳 `/group/presence` 的 429 属于既有节流，记入 `expected_rate_limits`，其他 429 仍会使验收失败。

边界：本地开发库人数包含历史验收账号，因此预览人数不是固定值；不代表生产人群规模或独立审计。
