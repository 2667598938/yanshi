# 从页面找到接口与测试

| 业务 | 前端页面 | 后端路由 | 优先验证 |
| --- | --- | --- | --- |
| 账号 | AuthView、MeView | auth、oauth、phone | 登录恢复、切换账号、权限 |
| 学习 | TasksView、FocusView、TimeNodesView | timer、time_nodes、sync | 断网写入、跨日、删除与重试 |
| 复习 | MistakesView、ClozeView、PapersView | error_types、v3 | 旧记录、错题图片、历史成绩 |
| 院校 | SchoolAdminView、DreamWallView | schools | 权限、相册、默认图 |
| 自习室 | RoomsView、RoomView | room、rooms、room_media | 成员授权、隐私、拒绝媒体 |
| 助教 | AiView、AdminAIView | ai、ai_admin | SSE 中断、会话、用量及密钥 |
| 交易 | OrdersView、ManualOrdersView | commerce、operations | 优惠券、付款确认、退款和账本 |
| 资料与社区 | ResourcesView、PostsView | resources、posts | 草稿、可见范围和审核 |
| 客服与消息 | SupportView、MessagesView | support、messages、events | 私有附件、重连补读 |
| 运营 | AdminCockpitView、AdminMarketingView | admin、marketing、segments | 分群、审计与权限 |

前端回归集中在 `web/tests`，后端在 `server/app/tests`。测试命令见[贡献指南](../../CONTRIBUTING.md)。外部接口、存储、迁移与验收约定见[架构说明](../architecture/server.md)。
