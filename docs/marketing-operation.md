# 营销活动与优惠券运行说明

对应营销切片：活动规则引擎、领取记录、奖励履约、优惠券、站内通知与真实统计。后台入口 `/admin/marketing`，用户入口 `/activities`。


## 从后台办一次活动

1. 打开「办活动」，点「新建活动」，填写名称，选择谁能参加、发什么奖励和数量。活动编号自动生成。只想通知一部分人时，选「指定用户」搜索昵称或邮箱，或选「指定用户组」按名称点选。选择同名用户时请核对编号。
2. 默认没有名额和预算上限。需要限制就展开「名额和预算」。填写预算时核对单份成本，成本为零时预算不会限制领取。活动分类只用于整理，选择「签到」等名称本身不会检查签到记录。
3. 预约时间、展示位置和领取方式按需展开。时间按当前设备时区填写。勾选「全部位置」时，首页、会员页、我的和活动中心均可展示。只在首页等位置展示的活动也能点入单独的领取页。普通用户看不到后台单份成本。
4. 保存后点「发布」，对照弹出的范围、时间、名额和奖励再确认。开启站内信会在活动开始时发出，已发消息不会随暂停消失。恢复已发过站内信的活动不会重新发信。页面提示内容有变化时，请刷新核对。要再办一场，可用「复制为草稿」。
5. 「待审核领取」按申请时的奖励处理。活动改版不改变之前的申请。选择手动发放的奖励，请先实际交给用户，再在后台确认并写明给用户看的说明。不要在说明里放联系方式、密码或支付凭据。
6. 单纯发通知可直接打开「发公告」。不勾选站内信时，公告只在勾选的位置展示。顶部用于首页、会员页、我的、活动中心和消息中心。相同公告在首页或消息中心避免重复显示。公告、活动提示在重新打开页面时刷新，已打开的可见页面也会定时更新。

## 核对赠送 AI 额度的期限

| 奖励 | 后台填写 | 用户看到的期限 |
| --- | --- | --- |
| 直接送 AI 额度 | 「额度有效期（天）」 | 从实际发放起算。需要审核时，从通过审核并发放起算。 |
| 送 AI 额度券 | 「兑换期限（天）」 | 从发券起算，须在截止时间前兑换。兑换成功后，到账额度从兑换时起有效 30 天。 |

两个输入框填 0 都沿用 30 天的默认规则。需要限时参与时，另填活动开始和结束时间。活动结束不改变已发奖励的期限。手写标题、副标题和介绍时，避免把活动时间、券的截止时间和到账额度的有效期混用。保存和发布前，对照表单说明、发布确认和活动入口。

用户在「活动中心」查看规则，在「我的参与记录」查看原申请或实际到账的到期时间，时间按设备本地时区显示。待审核申请沿用提交时的天数。未兑换时也可在「我的优惠券」查看截止时间。到期时不再提供兑换按钮，最终以服务端校验为准。遇到“待核对”时，按参与编号核查原快照、券记录和对应钱包流水，不按现行规则补算历史期限。

## 1. 活动模型

`marketing_campaigns` 保存受控配置，不执行任意脚本：

- 活动编码、类型、标题、副标题、介绍、封面、横幅和图标。
- 封面 `cover_key` 和横幅 `banner_key` 可留空。新增或更换图片时使用已上传的公开运营素材（`biz=ops`）。旧活动发布或恢复发布时会重新核对两张图片。若校验失败，请替换为运营素材或清空对应字段。旧活动仍引用的个人附件会保留原有访问权限，解除引用前不会被个人空间回收。
- 状态：`draft | published | paused | ended | archived`；
- 开始/结束时间、参与人群（全体、指定用户、会员、新用户、分群）、每人限领、总名额；
- 奖励类型：会员天数、会员体验、Token、优惠券、功能权益、人工审核；
- 预算与单份成本、自动/人工发放、优先级、展示位置、按钮文案与跳转目标；
- `config` 仅接受白名单条件：`new_user_days`、`condition.vip_required`。

领取流程：

1. 用户列表读取进行中的活动；可参与用户记录一次按日去重的曝光事件。
2. `POST /api/v1/marketing/campaigns/{id}/claim` 必须带 `idempotency_key`。新版页面同时提交展示时的 `expected_version`。活动已变更时，新申请返回 409 并刷新，用户核对后再领取。原幂等键重试仍返回原申请。
3. 规则校验：活动时间、人群、每人限领、总名额、预算、奖励配置；不合格返回 403/409。
4. 自动发放：会员天数延长 `vip_until`；Token 写入 `ai_wallet_buckets`，`grant_key=campaign:{campaign_id}:{claim_no}`；优惠券生成一次性券码；功能权益写入 `user_feature_grants`。
5. 人工奖励进入 `pending`，管理员在 `/admin/marketing` 待审核区通过或驳回；通过时才履约。
6. 领取记录、奖励快照、成本、审核人、时间全部落库；重复幂等键返回同一记录，重复领取受每人限领限制。

## 2. 优惠券

活动奖励可生成 `marketing_coupons`：

- `membership_days`：兑换后增加会员有效期；
- `token_units`：兑换后写入 Token 钱包；
- `discount`：活动中心点「去使用」，在会员中心选商品、看实付、确认下单。人工和在线订单均由服务端重算；
- 状态 `active | locked | used | revoked | expired`；管理员可撤销未使用券；已使用券不可撤销。

用户 `GET /api/v1/marketing/coupons` 查看自己的券，`POST /api/v1/marketing/coupons/{code}/redeem` 兑换；券码按用户归属校验。

已登录用户可向 `POST /api/v1/commerce/quotes` 提交 `sku` 与可选的 `coupon_code`。预览不锁券，不下单。确认时将返回的 `confirmation` 与同一商品、券及本次提交的唯一编号传入人工或在线订单。商品版本、支付方式、优惠与金额变化须重新确认。旧客户端仍按服务端当前条件计算。未收到结果时重试原请求或查订单。已关闭和已取消、驳回的订单不占限购次数。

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
- 浏览器证据：`docs/specification-baseline/evidence/20261208-marketing-browser/`。
- 真实短信/推送供应商、生产消息送达回执仍未完成；当前站内消息与页面轮询是可用闭环，不冒充外部推送成功。
- 赠送/活动额度不计现金营业收入；活动预算成本按后台配置累计，不是财务决算。

## 定时活动与站内信

后台编辑时可切换有效会员限制、新用户天数、起止时间和站内信。复制会清空编码和时段并关闭站内信，需确认新编码、受众及奖品预算，保存为新草稿。暂停或过期不发送，已发送活动恢复时不重复通知。调整时间和发送策略请先暂停，改后再恢复。现有活动类型与编码不支持改写。升级及回退见 docs/notice-operation.md。
