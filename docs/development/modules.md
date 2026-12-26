# 从页面找到接口与测试

从[前端路由](../../web/src/app/router/index.js)和[后端应用工厂](../../server/app/main.py)定位业务。表内给出每个领域的一个入口和相关测试。前端的 `stores`、`components`、`api` 与后端的 `services`、`schemas` 跟随同一业务目录。

| 业务 | 前端入口 | 后端路由 | 测试入口 | 核对内容 |
| --- | --- | --- | --- | --- |
| 账号与登录 | [AuthView](../../web/src/features/account/pages/AuthView.vue) | [account/auth](../../server/app/modules/account/routes/auth.py) | [后端](../../server/app/tests/test_auth.py) · [前端](../../web/tests/auth-restore.test.js) | Cookie 恢复、限流、换号 |
| 学习和计时 | [FocusView](../../web/src/features/study/pages/FocusView.vue) | [study/timer](../../server/app/modules/study/routes/timer.py) | [后端](../../server/app/tests/test_integrity_workflows.py) · [前端](../../web/tests/guest-timer-two-tabs.test.js) | 跨标签页、暂停与结算 |
| 复习和试卷 | [PapersView](../../web/src/features/study/pages/PapersView.vue) | [study/review](../../server/app/modules/study/routes/review.py) | [后端](../../server/app/tests/test_v3_endpoints.py) · [前端](../../web/tests/review-v3.test.js) | 背诵卡片与试卷成绩 |
| 院校 | [SchoolAdminView](../../web/src/features/schools/pages/SchoolAdminView.vue) | [schools/schools](../../server/app/modules/schools/routes/schools.py) | [后端](../../server/app/tests/test_schools.py) · [前端](../../web/tests/school-management.test.js) | 可见范围、图片与权限 |
| 自习室 | [RoomView](../../web/src/features/rooms/pages/RoomView.vue) | [rooms/room](../../server/app/modules/rooms/routes/room.py) | [后端](../../server/app/tests/test_room_sharing.py) · [前端](../../web/tests/room-sharing-consent.test.js) | 共享同意、席位、媒体 |
| AI 助教 | [AiView](../../web/src/features/ai/pages/AiView.vue) | [ai/ai](../../server/app/modules/ai/routes/ai.py) | [后端](../../server/app/tests/test_ai_model_identity.py) · [前端](../../web/tests/ai-models-search.test.js) | 模型可用性和额度 |
| 交易 | [OrdersView](../../web/src/features/commerce/pages/OrdersView.vue) | [commerce/commerce](../../server/app/modules/commerce/routes/commerce.py) | [后端](../../server/app/tests/test_order_coupons.py) | 折扣、人工与在线订单、取消返券 |
| 社区 | [PostsView](../../web/src/features/community/pages/PostsView.vue) | [community/posts](../../server/app/modules/community/routes/posts.py) | [后端](../../server/app/tests/test_community_sync.py) · [前端](../../web/tests/community-sync.test.js) | 草稿、离线写入和审核 |
| 消息 | [MessagesView](../../web/src/features/notifications/pages/MessagesView.vue) | [notifications/messages](../../server/app/modules/notifications/routes/messages.py) | [后端](../../server/app/tests/test_messages_resources.py) | 访问权限、未读和补读 |
| 工单 | [SupportView](../../web/src/features/support/pages/SupportView.vue) | [support/support](../../server/app/modules/support/routes/support.py) | [后端](../../server/app/tests/test_support.py) · [前端](../../web/tests/admin-help-support-ops.test.js) | 私有附件、分配与处理 |
| 活动 | [ActivitiesView](../../web/src/features/operations/pages/ActivitiesView.vue) | [operations/marketing](../../server/app/modules/operations/routes/marketing.py) | [后端](../../server/app/tests/test_marketing.py) | 活动领取、券归属与失效 |
| 后台 | [AdminView](../../web/src/admin/overview/AdminView.vue) | [admin/admin](../../server/app/modules/admin/routes/admin.py) | [后端](../../server/app/tests/test_admin.py) | 管理员校验与审计 |
| 同步 | [engine](../../web/src/platform/sync/engine.js) | [sync/sync](../../server/app/modules/sync/routes/sync.py) | [后端](../../server/app/tests/test_sync_conflict.py) · [前端](../../web/tests/sync.test.js) | 版本冲突、重复提交、删除 |

## 新功能放在哪里

- 学习端从 `web/src/features/<业务>` 开始。后台页面放入 `web/src/admin/<业务>`。HTTP、IndexedDB、跨账号切换与同步由 [platform](../../web/src/platform) 统一处理。公共接口需在[导出索引](../../web/src/api/index.js)维持兼容。
- 后端从 `server/app/modules/<业务>` 开始。路由负责请求、权限和响应，服务处理业务逻辑。基础设施见 [infra](../../server/app/infra)，正式模型与数据库脚本见[架构说明](../architecture/server.md)。
- [学习接口聚合](../../server/app/modules/study/routes/v3.py)和[后台接口聚合](../../server/app/modules/admin/routes/admin.py)保留原 URL 与父级依赖。新增子路由时检查注册顺序和越权访问。
- 调整入口后在根目录运行 `python3 -m unittest discover -s tools -p 'test_codex_*.py'`，再按[贡献指南](../../CONTRIBUTING.md)核对前后端回归。
