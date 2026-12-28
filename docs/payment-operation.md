# 在线支付适配器与真实扣费开关

## 当前状态

- 默认支付模式仍是 `manual`：人工订单、人工确认收款、人工履约。
- 微信支付 API v3 Native 与支付宝电脑网站支付适配器已接入：下单签名、回调验签、回调解密、商户/应用号/金额/订单号核验、查单均已实现。
- 真实渠道退款已接入：后台审核通过后调用微信/支付宝退款接口；微信异步退款进入 `processing`，后台可查询渠道结果，成功后才收回会员/Token 权益。
- **真实扣费默认关闭**：`COMMERCE_ONLINE_ENABLED=false`。没有商户凭证、没有平台公钥、没有完成小额联调时，不得打开该开关。
- 沙箱模式只在非生产环境可用，生产环境选择 `sandbox` 会被拒绝。

## 支付模式

| 模式 | 用途 | 用户能否下单 |
| --- | --- | --- |
| `disabled` | 关闭购买 | 否 |
| `manual` | 人工交易（默认） | 创建人工订单，联系官方客服 |
| `sandbox` | 本地/测试联调 | 非生产可用，模拟支付不扣款 |
| `wechat` | 微信支付 | 总开关开启且凭证齐全时可创建真实支付单 |
| `alipay` | 支付宝 | 总开关开启且凭证齐全时可创建真实支付单 |

凭证齐全的判定在服务端完成；后台 `GET /api/v1/admin/commerce/config` 会返回 `online_enabled`、`wechat_configured`、`alipay_configured`，用于核对，不返回任何密钥内容。

会员页与订单详情使用 `GET /api/v1/commerce/products` 的 `purchasable` 决定是否显示在线支付操作。渠道关闭或状态读取失败时，待支付订单仍可查看。

## 环境变量

```dotenv
COMMERCE_PAYMENT_MODE=wechat
COMMERCE_ONLINE_ENABLED=false

WECHAT_PAY_MCH_ID=
WECHAT_PAY_APP_ID=
WECHAT_PAY_API_V3_KEY=
WECHAT_PAY_CERT_SERIAL=
WECHAT_PAY_PRIVATE_KEY=
WECHAT_PAY_PLATFORM_PUBLIC_KEY=
WECHAT_PAY_NOTIFY_URL=

ALIPAY_APP_ID=
ALIPAY_PRIVATE_KEY=
ALIPAY_PUBLIC_KEY=
ALIPAY_NOTIFY_URL=
```

- 私钥/公钥支持标准 PEM；若部署平台只能放单行变量，可把换行写成字面量 `\n`，适配器会还原。
- `WECHAT_PAY_API_V3_KEY` 必须是 32 字节；不足 32 字节视为未配置。
- 微信还需要平台公钥用于回调验签；缺少平台公钥时即使有商户私钥也不允许创建支付单。
- 支付宝公钥是**支付宝平台公钥**，不是应用公钥；填错会全部验签失败。
- 回调地址不填时按 `PUBLIC_ORIGIN + /api/v1/commerce/webhooks/{provider}` 生成；生产必须是公网 HTTPS 且能被渠道访问。
- 密钥只放密钥管理/部署平台环境变量，禁止提交到仓库、日志、工单或聊天记录。

## 回调端点

- 微信：`POST /api/v1/commerce/webhooks/wechat`
  - 校验 `Wechatpay-Timestamp`、`Wechatpay-Nonce`、`Wechatpay-Signature`，时间窗 300 秒。
  - 用平台公钥验签，用 API v3 密钥 AES-256-GCM 解密 `resource`。
  - 校验 `mchid`、`appid`、`out_trade_no`、`transaction_id`、`amount.total`、`amount.currency`。
  - 成功返回 `{"code":"SUCCESS","message":"成功"}`；验签/解密失败返回 400，微信会重试。
- 支付宝：`POST /api/v1/commerce/webhooks/alipay`
  - 对回调参数（去掉 `sign`、`sign_type`）按字典序拼接，RSA2 验签。
  - 校验 `app_id`、`out_trade_no`、`trade_no`、`total_amount`。
  - 成功返回纯文本 `success`；失败返回 400，支付宝会重试。

幂等：同一渠道的 `event_id` 唯一；重复回调只补履约，不会重复加会员或 Token。支付金额、币种或流水归属不一致会拒绝，不履约。

## 退款

- 用户提交退款申请后，管理员在 `POST /api/v1/admin/commerce/refunds/{refund_no}/review` 审核。
- 沙箱订单继续本地模拟退款，用于测试；真实微信/支付宝订单调用渠道退款接口，退款单号复用申请单号，渠道侧幂等。
- 微信返回 `PROCESSING` 时，退款单进入 `processing`，权益暂不收回；管理员用 `POST /api/v1/admin/commerce/refunds/{refund_no}/sync` 查询，只有 `SUCCESS` 才收回权益并记为完成。
- 渠道失败单会标记 `failed`，可重试或人工核对；金额与申请不一致直接标记失败，不静默少退/多退。
- 会员/Token 权益仍在退款成功时按现有规则收回；Token 已被使用会拒绝自动退款并转人工。

## 开启真实扣费前的检查清单

1. 商户号/应用已开通对应支付产品，签约主体与网站主体一致。
2. 微信：API v3 密钥、商户证书序列号、商户私钥、平台公钥全部配置；回调域名可公网访问。
3. 支付宝：应用私钥、支付宝平台公钥、应用网关/正式网关、回调地址配置完成。
4. 先在 `COMMERCE_ONLINE_ENABLED=false` 下完成代码部署与健康检查。
5. 选一个最小可售 SKU，做 0.01 元真实支付；确认渠道后台、订单页、回调日志、履约结果四方一致。
6. 再做一次重复回调/断网重试，确认不会重复履约。
7. 做一笔真实渠道退款：确认后台审核、渠道退回、权益收回、财务流水四方一致；微信异步单还要点一次“同步渠道结果”。
8. 以上通过后，才把 `COMMERCE_ONLINE_ENABLED` 改为 `true`，并观察 24 小时。

## 关闭与回滚

- 把 `COMMERCE_ONLINE_ENABLED` 改回 `false` 并重启服务：新支付单立即停止创建，用户端显示在线支付不可用；已支付订单不受影响。
- 不要用删除支付记录的方式“回滚”；已履约订单只能走退款/人工调整流程。
- 渠道回调在总开关关闭时返回 503，渠道会重试；恢复开关后可继续处理。若订单已通过其他方式关闭，需人工核对后再决定是否履约。

## 故障排查

| 现象 | 优先检查 |
| --- | --- |
| 用户点击支付提示 503 | `commerce_online_enabled`、凭证是否齐全、`payment_mode` 是否与渠道一致 |
| 微信回调 400 验签失败 | 平台公钥是否为微信支付平台证书公钥、时间戳是否超窗、原始 body 是否被网关改写 |
| 微信回调解密失败 | API v3 密钥是否 32 字节、是否与商户号匹配 |
| 支付宝回调验签失败 | 是否误填应用公钥、参数是否被 URL 解码后重排、`sign_type` 是否 RSA2 |
| 订单一直待支付 | 渠道是否真的成功、回调是否到达、金额是否与订单一致；以渠道后台为准，不要手工会话确认“已付” |
| 重复履约 | 检查 `commerce_payment_events` 的 `(provider,event_id)` 唯一约束与回调日志 |

## 未完成边界

- 真实商户凭证、平台证书、回调域名尚未提供，因此没有做过真实小额支付与真实退款联调；当前只完成可验证的适配器、签名/验签测试与关闭状态验收。
- 微信退款通知复用微信回调地址，支付宝退款通知只触发签名查单。若异步结果未知，管理员应使用“同步渠道结果”，禁止重复提交。
- 真实退款失败后的自动补偿/告警仍靠人工核对。
- 支付渠道的证书轮换、密钥托管、告警联动属于生产运维配置，不在本次代码切片内。

## 退款通知核对

微信退款回调校验原文签名、时间窗和密文，核对商户、原订单、交易号、商户及渠道退款号、总额和本次退款额。主动请求同样验平台签名。异常退款保持处理中。支付宝用签名通知中的 out_biz_no 与原订单号查单，退款通知累计金额不可代替单笔确认。缺少退款标识时须人工核对。已成功退款收到迟到的失败通知不降级。

发往渠道前先持久化处理中状态。超时后不重复发起，先查单。若渠道没有对应流水，核对外部账单后由授权人员处理。部分退款权益换算未定案，禁止把部分退款作为真实商用验收样本直接放行。
