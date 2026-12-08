# 营销活动浏览器验收（2026-12-08）

环境：本地后端 `127.0.0.1:8000`（SQLite，迁移至 `c3d5e7f9a1b2`）、前端 `127.0.0.1:27341`，Chromium `146.0.7680.31`。

流程：

1. 管理员通过真实 API 创建 Token 赠送活动并发布；发布时向目标用户写入站内消息（`notified_users=25`）。
2. 浏览器登录普通成员 → `/activities` 看到活动标题与奖励 → 点击“立即参与” → 显示“已发放”。
3. 独立管理员上下文 → `/admin/marketing` 看到活动 → 点击“数据” → 展示曝光、参与、发放、奖励成本与真实转化率。

结果：`run.json` SHA-256 为 `cb46ddf2cc8c129fdb781031c404b51a87683b3f26e57e5c7c7a6c4a17d861f4`。运行记录 `campaign_visible=true`、`claim_granted=true`、`admin_sees_campaign=true`、`console_errors=[]`、`failed_responses=[]`。

证据文件：

- `01-user-claimed.png`：用户端活动卡片与领取后记录
- `02-admin-stats.png`：后台活动真实统计
- `smoke.py`：可复跑脚本，需 `YANSHI_ADMIN_PASSWORD`
- `run.json`：运行结果

边界：这是本地活动规则、奖励发放与统计验收，不代表生产用户增长、真实支付或独立审计通过；活动奖励不计现金营业收入。
