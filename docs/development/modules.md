# 代码入口

[文档导航](../README.md) · [开发顺序](next.md) · [本机启动](local.md)

先用[前端路由](../../web/src/router/index.js)定位页面，再沿 [API 封装](../../web/src/api/)找到[后端路由](../../server/app/routers/)和[业务服务](../../server/app/services/)。存储结构查[模型](../../server/app/models/)与[迁移](../../server/alembic/versions/)。下面列的是排查起点，验收仍按实际候选提交执行。

| 业务 | Web 入口 | 服务端入口 | 优先验证 |
| --- | --- | --- | --- |
| 登录、换号、会话 | [登录页](../../web/src/views/auth/AuthView.vue) · [账号状态](../../web/src/stores/auth.js) | [认证接口](../../server/app/routers/auth.py) | [恢复](../../web/tests/auth-restore.test.js) · [换号](../../web/tests/auth-switch.test.js) |
| 专注、任务与统计 | [计时状态](../../web/src/stores/timer.js) · [任务](../../web/src/stores/tasks.js) · [统计](../../web/src/views/StatsView.vue) | [计时接口](../../server/app/routers/timer.py) · [学习接口](../../server/app/routers/v3.py) | [游客双标签](../../web/tests/guest-timer-two-tabs.test.js) · [结算](../../web/tests/record-sync.node.mjs) |
| 引导与梦校 | [引导](../../web/src/views/OnboardingView.vue) · [名片](../../web/src/components/ProfileCard.vue) · [档案](../../web/src/stores/profile.js) | [时间节点](../../server/app/routers/time_nodes.py) · [个人同步](../../server/app/services/sync.py) | [日期与梦校对照](replay-196/profile.md) |
| 手工录分 | [套卷](../../web/src/views/PapersView.vue) · [二刷](../../web/src/views/RetestView.vue) | [录分接口](../../server/app/routers/v3.py#L203-L266) · [星光](../../server/app/services/stars.py) | [跨版本分页与刷次](replay-196/README.md) |
| 错题与离线同步 | [本地库](../../web/src/db/index.js) · [错题状态](../../web/src/stores/mistakes.js) · [同步引擎](../../web/src/sync/engine.js) | [同步服务](../../server/app/services/sync.py) | [旧错题出队](../../web/tests/mistake-legacy-outbox-roundtrip.test.js) · [复习](../../web/tests/review-v3.test.js) |
| AI 对话 | [聊天页](../../web/src/views/AiView.vue) · [平台请求](../../web/src/api/aiPlatform.js) | [请求校验](../../server/app/schemas/ai.py) · [网关](../../server/app/services/ai_gateway.py) · [计费](../../server/app/services/ai_wallet.py) · [流式结算](../../server/app/services/ai_wallet_stream.py) | [聊天回归](../../web/tests/ai-view.test.js) · [计费隔离](../../server/app/tests/test_ai_isolated_wallet.py) |
| 后台 AI | [管理页](../../web/src/views/AdminAIView.vue) · [管理面板](../../web/src/views/admin-ai/) | [管理路由](../../server/app/routers/ai_admin.py) · [渠道](../../server/app/services/ai_platform_connections.py) | [后台操作](../../web/tests/ai-admin-workflow.test.js) · [平台网关](../../server/app/tests/test_ai_platform_gateway.py) |
| 订单与活动 | [订单](../../web/src/views/OrdersView.vue) · [人工审核](../../web/src/views/AdminManualOrdersView.vue) · [活动](../../web/src/views/AdminMarketingView.vue) | [交易](../../server/app/services/commerce.py) · [折扣券](../../server/app/services/coupon.py) | [交易回归](../../server/app/tests/test_commerce.py) · [营销回归](../../server/app/tests/test_marketing.py) |
| 自习室 | [房间](../../web/src/views/RoomView.vue) · [房间状态](../../web/src/stores/studyRoom.js) | [房间逻辑](../../server/app/services/room.py) · [媒体](../../server/app/services/room_sfu.py) | [席位](../../server/app/tests/test_room_seats.py) · [共享规则](../room-sharing-2026-10-29.md) |
| 公告、装修、客服 | [实时事件](../../web/src/stores/liveEvents.js) · [外观](../../web/src/stores/appearance.js) · [客服](../../web/src/views/AdminSupportView.vue) | [公告](../../server/app/services/notices.py) · [装修](../../server/app/services/appearance.py) · [客服](../../server/app/routers/support.py) | [运营手册](../operations/README.md) |

## 容易混淆的入口

- 错题预检原文里的相对行号取自历史版本。查找保存、冲突裁决和版本比对时，使用[错题与同步代码对照](../history/learning-sync.md)里的固定提交。游客导入另查[双标签和重试回放](regression-2026-12-12.md#仍能复现的游客问题)。
- `/ai/settings` 已重定向到 `/ai`。[设置页](../../web/src/views/SettingsCategoryView.vue)仍有“AI 设置与本人密钥”文案。复查时分别验证用户入口、旧链接和管理端权限。保留原有兼容实现，清理前先查调用方和迁移需求。
- [身份验收工程](../../rebuild/r1-01a/)与主应用有不同的运行入口，见[专项构建和验收编号](replay-27/README.md)。主应用问题先从 `server/app` 与 `web/src` 复现。
- [发布工作流](../../.github/workflows/release-azure.yml)和[测试工作流](../../.github/workflows/ci.yml)仍引用 [Azure 目录](../../deploy/azure/)。部署目标与构建文件位置分开核对。
