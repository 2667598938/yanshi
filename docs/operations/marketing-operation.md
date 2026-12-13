# 营销活动与优惠券运行说明

对应营销切片：活动规则引擎、领取记录、奖励履约、优惠券、站内通知与真实统计。后台入口 `/admin/marketing`，用户入口 `/activities`。

## 1. 活动模型

`marketing_campaigns` 保存受控配置，不执行任意脚本：

- 活动编码、类型、标题、副标题、介绍、封面/Banner/图标 key；
- 状态：`draft | published | paused | ended | archived`；
- 开始/结束时间、参与人群（全体、指定用户、会员、新用户、分群）、每人限领、总名额；
- 奖励类型：会员天数、会员体验、Token、优惠券、功能权益、人工审核；
- 预算与单份成本、自动/人工发放、优先级、展示位置、按钮文案与跳转目标；
- `config` 仅接受白名单条件：`new_user_days`、`condition.vip_required`。

领取流程：

1. 用户列表读取进行中的活动；可参与用户记录一次按日去重的曝光事件。
2. `POST /api/v1/marketing/campaigns/{id}/claim` 必须带 `idempotency_key`。
3. 规则校验：活动时间、人群、每人限领、总名额、预算、奖励配置；不合格返回 403/409。
4. 自动发放：会员天数延长 `vip_until`；Token 写入 `ai_wallet_buckets`，`grant_key=campaign:{campaign_id}:{claim_no}`；优惠券生成一次性券码；功能权益写入 `user_feature_grants`。
5. 人工奖励进入 `pending`，管理员在 `/admin/marketing` 待审核区通过或驳回；通过时才履约。
6. 领取记录、奖励快照、成本、审核人、时间全部落库；重复幂等键返回同一记录，重复领取受每人限领限制。

## 2. 优惠券

活动奖励可生成 `marketing_coupons`：

- `membership_days`：兑换后增加会员有效期；
- `token_units`：兑换后写入 Token 钱包；
- `discount` 在[创建人工或在线订单](coupon-settlement-operation.md#接口)时传入券码。有效折扣券下单后为 `locked`，取消未支付订单后恢复 `active`，履约核销后为 `used`。另有 `revoked` 和 `expired`。已使用券不可撤销。

**查旧券时先核实减免比例和归属。** [四个版本的页面对照](../development/replay-234/README.md#从旧库到三个页面)中，缺比例旧券仍显示可抵扣，已绑定会员的券也可能在后台显示为“通用”。不要按页面标签判断归属或承诺补偿。[早期营销切片](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/marketing-operation.md#L31)的待接入说明已过时。

用户 `GET /api/v1/marketing/coupons` 查看自己的券，`POST /api/v1/marketing/coupons/{code}/redeem` 兑换；券码按用户归属校验。

## 3. 发布通知

活动发布时按目标人群写入站内 `Message(kind=campaign)`，以 `campaign:{id}:{version}` 去重，用户消息中心可直接查看；前端现有轮询与未读数机制负责离线补拉和去重。活动详情页展示入口、奖励、参与记录与优惠券。

## 4. 数据统计

`GET /api/v1/admin/marketing/campaigns/{id}/stats` 只从业务表聚合：

- 曝光/点击：`marketing_events` 按用户去重；
- 参与/发放：`marketing_claims` 状态；
- 奖励成本、预算消耗：领取记录 `cost_cents`；
- 期间新增用户：`users.created_at` 在活动窗口内；
- 参与用户订单：参与用户在活动窗口内的 `commerce_orders` 数；
- 转化率：参与人数 / 曝光人数；无曝光时为 0。

不生成虚拟留存、虚拟新增会员或硬编码示例数据；无法从现有表可靠计算的指标不返回。

## 5. 接口

用户：

- `GET /api/v1/marketing/campaigns?placement=activity|home|vip|me`
- `POST /api/v1/marketing/campaigns/{id}/claim`
- `POST /api/v1/marketing/campaigns/{id}/event`
- `GET /api/v1/marketing/claims`
- `GET /api/v1/marketing/coupons`
- `POST /api/v1/marketing/coupons/{code}/redeem`

管理员：

- `GET/POST /api/v1/admin/marketing/campaigns`
- `PATCH /api/v1/admin/marketing/campaigns/{id}`
- `POST /api/v1/admin/marketing/campaigns/{id}/status`
- `GET /api/v1/admin/marketing/claims`
- `POST /api/v1/admin/marketing/claims/{claim_no}/review`
- `GET /api/v1/admin/marketing/campaigns/{id}/stats`
- `GET /api/v1/admin/marketing/coupons`
- `POST /api/v1/admin/marketing/coupons/{id}/revoke`

## 6. 验证与边界

- `server/app/tests/test_marketing.py`：自动 Token 发放、幂等、限领、定向人群、人工审核、优惠券兑换、真实统计、未来活动不生效。
- [2026-12-08 浏览器证据](../specification-baseline/evidence/20261208-marketing-browser/README.md)覆盖 Token 领取与后台统计。折扣券另查[锁券与取消测试](../../server/app/tests/test_order_coupons.py)和[旧库升级回放](../development/replay-234/README.md)。
- 人工和沙箱测试不证明真实收款。站内消息与页面轮询不证明外部推送或短信送达。
- 赠送/活动额度不计现金营业收入；活动预算成本按后台配置累计，不是财务决算。
