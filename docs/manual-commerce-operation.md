# 人工交易与运营联系方式运行说明

对应提交：`0648f7ad` 之后的人工交易切片。默认运营模式为 `manual`，真实在线支付保持关闭。

## 1. 三种运营模式

`system_config.commerce_payment_mode` 支持：

| 模式 | 用户端行为 | 后台行为 |
| --- | --- | --- |
| `disabled` | 商品只展示，创建订单返回 403 | 免费运营，保留邀请码/管理员赠送 |
| `manual` | 创建人工订单，展示官方联系方式，上传付款凭证 | 管理员确认实际收款后履约 |
| `sandbox` | 仅非生产；在线沙箱支付与回调链路 | 用于本地/测试，不产生真实扣款 |
| `wechat` / `alipay` | 真实渠道未联调时返回 503，不生成可支付订单 | 配置检查与阻断状态 |

后台 `/admin/commerce` 切换，写入 `system_config`，无需改代码或重新构建前端。生产环境禁止 `sandbox`。

## 2. 运营联系方式

后台 `/admin/contacts`：

- 类型：微信号、微信二维码、QQ、QQ 二维码、客服邮箱、电话、官方群、群二维码、公众号、企业微信、自定义外链。
- 字段：名称、用途、账号、联系人、图标、二维码、说明、服务时间、排序、启停、展示位置、可见人群、生效/失效时间。
- 二维码使用管理员 `ops` 附件上传，经图片校验、转 JPEG、私有存储；用户端通过鉴权接口查看。
- 用户端在会员中心、Token/人工订单、客服中心、个人中心展示；支持复制账号、查看二维码、打开合法外链。
- 可见人群：全部、普通用户、会员；展示位置：会员、Token、客服、个人中心、活动、全部。

## 3. 人工购买闭环

1. 用户选择商品，`POST /api/v1/commerce/manual-orders` 创建订单，需 `idempotency_key`。
2. 订单状态 `awaiting_contact`，快照保存当时可见的联系方式。
3. 用户通过官方联系方式联系管理员；确认已联系后点击“标记待付款”，`POST /api/v1/commerce/manual-orders/{order_no}/contacted` 将状态从 `awaiting_contact` 推进到 `awaiting_payment`。
4. 用户按约定人工付款，在订单详情上传付款凭证：`POST /api/v1/commerce/manual-orders/{order_no}/proof`，附件类型 `proof`，仅本人可用，最多 6 张。
5. 状态变为 `awaiting_review`；**上传凭证不会自动确认收款**。
6. 管理员在 `/admin/manual-orders` 核对凭证与实际到账，点击“确认已收款” → `confirmed`，再“开通/发放” → `fulfilled`。
7. 会员履约增加 `vip_until` 天数；Token 履约写入 `AIWalletBucket` 与流水，`grant_key=manual:{order_no}`。
8. 退款：管理员在已履约订单点击“退款并收回”；未使用 Token 可自动收回，已使用/预占返回 409 转人工；会员按商品天数回退有效期。现金冲正写入独立人工流水。

状态：`awaiting_contact`、`awaiting_payment`、`awaiting_review`、`confirmed`、`fulfilled`、`rejected`、`cancelled`、`closed`、`refunding`、`refunded`。

## 4. 赠送与收入边界

- 管理员可赠送会员/Token：`POST /api/v1/admin/commerce/manual-orders/gift`。
- 赠送订单 `source=gift`、`amount_cents=0`、直接 `fulfilled`；只写会员/Token 权益流水，不写现金流水，不计营业收入。
- 人工订单实收只在管理员确认并履约后写入 `commerce_manual_ledger` 的 `cash` 账户；退款写反向 `debit`。
- 财务汇总把在线与人工流水合并展示，并同时给出 `online_*` / `manual_*` 拆分；净额不等于利润，未扣渠道手续费。

## 5. 权限与安全

- 所有人工订单一律按 `user_id` 校验；跨用户读取/提交凭证返回 404/403。
- 联系方式仅管理员可增删改；二维码 `ops` 附件用户可读、不可写。
- 付款凭证 `proof` 附件仅上传者本人和管理员可读。
- 管理操作写审计：`admin.operation.contact.*`、`admin.commerce.manual.*`。
- 订单金额取商品快照，手机号/密码/商户凭据不进入前端或仓库。

## 6. 接口

用户：

- `GET /api/v1/operation/contacts?placement=vip|token|support|me|activity`
- `POST/GET /api/v1/commerce/manual-orders`
- `GET /api/v1/commerce/manual-orders/{order_no}`
- `POST /api/v1/commerce/manual-orders/{order_no}/contacted`
- `POST /api/v1/commerce/manual-orders/{order_no}/proof`
- `POST /api/v1/commerce/manual-orders/{order_no}/cancel`

管理员：

- `GET/POST /api/v1/admin/operation/contacts`
- `PATCH/DELETE /api/v1/admin/operation/contacts/{id}`
- `GET /api/v1/admin/commerce/manual-orders`
- `GET /api/v1/admin/commerce/manual-orders/{order_no}`
- `POST /api/v1/admin/commerce/manual-orders/{order_no}/transition`
- `POST /api/v1/admin/commerce/manual-orders/gift`

## 7. 验证

- 后端：`app/tests/test_operations.py` 覆盖默认人工模式、联系方式可见性/停用、待付款流转、凭证审核、确认收款、履约、幂等、赠送不记收入、Token 未使用退款。
- 浏览器：`docs/specification-baseline/evidence/20261208-manual-commerce-browser/`，真实 Chromium 完成“会员页人工购买 → 上传凭证 → 管理员确认 → 开通 → 用户看到已履约 → 客服页展示联系方式”。
- 前端构建通过；后端全量与前端全量结果以 `PROJECT-STATUS.md` 为准。

## 8. 外部阻断

真实微信/支付宝收款、退款、渠道账单仍需商户号/API v3 密钥/证书/应用私钥及联调；当前不开放真实扣费。短信、邮件、AI 供应商等未配置能力继续按真实原因提示，不生成虚假结果。

### 人工下单重试与稽核
同一买家网络重试应保留原幂等键、商品、买家备注与优惠码。相同请求返回原订单；同键更改以上任何一项返回 409，不改原单、不占第二张券。备注忽略首尾空白，优惠码额外忽略大小写。下单锁定这名买家的创建流程，检查限购、保存订单、锁券及唯一创建审计属于同一事务；失败不留孤立订单或券锁。订单数量不是到账凭证。并发回归位于 `server/app/tests/test_manual_order_idempotency.py`：SQLite 默认运行；PostgreSQL 另需已迁移至 head 的隔离数据库 `yanshi_manual_idem_synthetic`，测试变量 `YANSHI_TEST_MANUAL_IDEMPOTENCY_URL` 仅允许本机。禁止使用现行业务数据或商户服务。
