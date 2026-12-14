# 后台开发与运营手册

[运营目录](README.md) · [查找业务代码](../development/modules.md) · [阿里云部署与恢复](../../deploy/aliyun/README.md)

本页按 [主线 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) 整理。值班人员先查下表中的入口和操作说明。开发和验收人员可再对照下方的岗位设计。代码存在、测试通过、生产开通分别记录。

## 当前后台入口

[前端路由](../../web/src/router/index.js)中有 16 个带 `requiresAdmin` 的页面。[导航](../../web/src/components/AdminNav.vue)列出 15 个固定入口，另在 AI 路由可用时显示 AI 管理。旧地址 `/admin/group` 跳到 `/admin`，未重复计数。

| 从哪里进入 | 先核对什么 | 服务端与操作说明 |
| --- | --- | --- |
| [管理概览](../../web/src/views/AdminView.vue) `/admin` | 用户状态、邀请与账号操作 | [管理接口](../../server/app/routers/admin.py) · [管理回归](../../server/app/tests/test_admin.py) |
| [运营驾驶舱](../../web/src/views/AdminCockpitView.vue) `/admin/cockpit` | 待办数量、最早等待时间和统计口径 | [驾驶舱说明](cockpit-operation.md) · [聚合测试](../../server/app/tests/test_cockpit.py) |
| [分群](../../web/src/views/AdminSegmentsView.vue) `/admin/segments` | 变更筛选后重新预览受众 | [分群接口](../../server/app/routers/segments.py) · [规则](user-segments-operation.md) |
| [资料审核](../../web/src/views/ResourceReviewView.vue) `/admin/resources` | 待审对象、审核理由和审核后状态 | [审核接口](../../server/app/routers/resource_review.py) |
| [院校](../../web/src/views/SchoolAdminView.vue) `/admin/schools` | 区分后台入口与个人院校管理，核查图片归属 | [院校接口](../../server/app/routers/schools.py) |
| [网站装修](../../web/src/views/AdminAppearanceView.vue) `/admin/appearance` | 当前版本、预览与回滚后生成的新版本 | [装修接口](../../server/app/routers/appearance.py) · [版本说明](site-appearance-operation.md) |
| [营销活动](../../web/src/views/AdminMarketingView.vue) `/admin/marketing` | 资格、奖品、折扣字段和重复领取 | [营销接口](../../server/app/routers/marketing.py) · [活动](marketing-operation.md) · [优惠券](coupon-settlement-operation.md) |
| [定向公告](../../web/src/views/AdminNoticesView.vue) `/admin/notices` | 展位、受众与重连补读 | [公告接口](../../server/app/routers/notice.py) · [公告](notice-operation.md) · [消息](realtime-events-operation.md) |
| [运营联系方式](../../web/src/views/AdminContactsView.vue) `/admin/contacts` | 核对用户可见的收款联系渠道 | [运营接口](../../server/app/routers/operations.py) · [人工交易](manual-commerce-operation.md) |
| [商业化与财务](../../web/src/views/AdminCommerceView.vue) `/admin/commerce` | 商品、订单、退款和渠道开关 | [交易接口](../../server/app/routers/commerce.py) · [支付说明](payment-operation.md) |
| [人工订单](../../web/src/views/AdminManualOrdersView.vue) `/admin/manual-orders` | 核对订单号、实收、履约和账本 | [人工订单接口](../../server/app/routers/operations.py) · [交易总览](commerce-support-operation.md) |
| [客服工单](../../web/src/views/AdminSupportView.vue) `/admin/support` | 承办人、公开回复、内部备注和时限 | [工单接口](../../server/app/routers/support.py) · [分配](support-assignment-operation.md) · [服务时段](support-worktime-sla.md) |
| [帮助中心](../../web/src/views/AdminHelpView.vue) `/admin/help` | 文章发布状态和反馈是否重开 | [帮助接口](../../server/app/routers/help.py) · [文章](help-center-operation.md) · [反馈](help-feedback-operation.md) |
| [邮件任务](../../web/src/views/EmailJobsView.vue) `/admin/email-jobs` | 将任务状态与实际送达分开记载 | [管理接口](../../server/app/routers/admin.py) |
| [设置与日志](../../web/src/views/AdminOperationsView.vue) `/admin/operations` | 当前配置版本、注册策略和审计记录 | [管理接口](../../server/app/routers/admin.py) |
| [AI 管理](../../web/src/views/AdminAIView.vue) `/admin/ai` | 模型可用性、额度、预算和账单 | [AI 管理接口](../../server/app/routers/ai_admin.py) · [工作流测试](../../web/tests/ai-admin-workflow.test.js) |

### 权限核对

[路由守卫](../../web/src/router/access.js)结合[账号状态](../../web/src/stores/auth.js)处理登录、管理员访问以及超管页面跳转。[服务端身份检查](../../server/app/deps.py)先核验会话，`get_admin` 再检查 `role == "admin"`。[用户信息](../../server/app/services/security.py)中的 `is_super_admin` 还会核对配置的管理员邮箱。三者用途不同。复核具体操作时需继续查看对应接口及其对象范围。

当前[用户管理页](../../web/src/views/AdminView.vue)和[管理接口](../../server/app/routers/admin.py)仍包含管理员重置成员密码的逻辑。交接时将它和下文拟议的用户自助找回分开记录。此处仅核对源码，未操作任何账号。

## 值班时先做什么

| 遇到的问题 | 先核对 | 交接时保留 |
| --- | --- | --- |
| 驾驶舱金额与订单不符 | 人工实收取人工现金流水。赠送和线上渠道另算。核对统计时段、订单号和退款方向 | 脱敏订单引用、状态、差额、观察时间。避免重复确认或履约 |
| 券显示有效却不能结算 | [旧券问题 #234](https://github.com/2667598938/yanshi/issues/234) 涉及历史券缺少减免比例。检查券来源与订单状态，交运营确认处理方式 | 券类型、错误码、是否锁券。勿自行补填金额 |
| 消息未出现或工单超时 | 核查受众、发布时间、重连补读及[响应时长口径](support-response-operation.md) | 事件引用、最后成功时间、受影响范围、承办人 |
| AI 调用异常 | 核查模型开关、适用额度、预占和最终结算 | 脱敏追踪号、错误类型、是否重复计费。省略密钥和对话原文 |

交班时写清环境、版本、时间与时区、在途事项、影响、下一动作、负责人和接班确认。生产发布按[阿里云部署手册](../../deploy/aliyun/README.md)及[部署检查](../../deploy/aliyun/deploy.sh)核对。首发保留人工交易，关闭真实在线扣款。现有 [GitHub 工作流](../../.github/workflows/release-azure.yml)构建 GHCR 镜像，使用 ACR 时另按手册走 Buildx。[12 月 9 日发布记录](release-readiness-2026-12-09.md)仅用于追溯。

## 拟议岗位与验收场景

本节收录自 [#233 的方案原文](https://github.com/2667598938/yanshi/blob/a660622df7d1c86209b809d41ea81868005c9a6f/docs/admin-development-operations-handbook.md)。以下为候选设计，不能当作已开放的功能、已批准的权限或实际值班制度。拟议的四个菜单与上面列出的实际路由分开核对。

| 拟议范围 | 目标 | 仍需提供的证据 |
| --- | --- | --- |
| 系统、运营、客服、财务 | 日常权限按岗位和对象授予。系统管理与收款、退款、工单处理分开 | 不同岗位访问菜单、直链和接口的结果，覆盖跨对象与撤权后的拒绝场景 |
| 独立身份和找回 | 后台独立会话、多因素认证、受控自助找回，撤销旧会话 | 合成身份演练，确认旧的代设密码路径已关闭、账号接替后权限正确 |
| 待办首页、用户管理、内容审核、系统设置 | 区分无待办、取数失败和数据过期，列表沿用筛选条件 | 空列表、断网、过期数据、键盘确认与手机单笔操作的回放 |
| 高风险操作 | 预演范围、独立审批、重复提交只执行一次、脱敏审计 | 核查过期、换范围、并发、撤销和失败恢复，留批准人及追踪号 |
| 告警与交接 | 支付异常、服务不可用、积压、预算告警各有负责人 | 用合成事件演练去重、升级、恢复、核账及隔离恢复 |

[接口草案](https://github.com/2667598938/yanshi/blob/a660622df7d1c86209b809d41ea81868005c9a6f/docs/admin-development-operations-handbook.md#L35)和[原始演练要求](https://github.com/2667598938/yanshi/blob/a660622df7d1c86209b809d41ea81868005c9a6f/docs/admin-development-operations-handbook.md#L58)保留在原 PR，具体字段、时限和政策由对应决策与验收记录确认。交付时记录角色、场景、预期、实测、证据和结论。原手册对发布记录的引用按[复核意见](https://github.com/2667598938/yanshi/pull/233#issuecomment-7650133067)校正。
