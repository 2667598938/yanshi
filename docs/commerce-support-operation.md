# 商业化与客服工单运行说明

本文件对应提交 `0648f7ad` 起的会员/Token 商品、订单、支付、履约、退款、财务流水和客服工单能力。未完成真实商户联调前，在线收款保持关闭。

## 1. 支付模式

后台路径：`/admin/commerce`。支付模式写入 `system_config.commerce_payment_mode`，默认 `manual`。人工交易完整流程见 [manual-commerce-operation](manual-commerce-operation.md)。

| 模式 | 行为 |
| --- | --- |
| `disabled` | 商品只展示，不创建订单；保留邀请码与管理员发放 |
| `manual` | 默认；创建人工订单，展示运营联系方式，用户上传付款凭证，管理员确认到账后履约 |
| `sandbox` | 仅非生产环境；可走完整订单→支付→回调→履约→退款链路，不产生真实扣款 |
| `wechat` / `alipay` | 在线总开关和商户配置均满足才提供入口。实际渠道验收仍未放行 |

生产环境设置 `sandbox` 会被后端拒绝（`403`）。商品接口按服务端配置分别返回人工和在线购买状态。

## 2. 用户链路

1. `GET /api/v1/commerce/products` 获取商品与购买开放状态。
2. `POST /api/v1/commerce/orders` 创建订单，必须带 `idempotency_key`；同一用户同一键重复请求返回同一订单，换商品返回 `409`。
3. `POST /api/v1/commerce/orders/{order_no}/pay` 保留唯一待核实的支付记录，首次成功返回 `payment_url`。支付结果不明时刷新原单并查对账，切勿重发。
4. 沙箱：`POST /api/v1/commerce/orders/{order_no}/sandbox-pay` 写支付成功事件并履约。
5. 会员履约增加 `vip_until`；Token 履约写入 `AIWalletBucket` 与 `AIWalletEvent`，额度有效期取商品快照。
6. 订单、支付流水、退款流水和财务流水均落库；`GET /api/v1/commerce/orders` 可查看自己的订单。

订单明细出现「优惠已失效」后，未付款者取消后重选，已付款者从「联系订单客服」说明情况。客服页先按当前账号重读该单，用户补充说明后自行提交。未发起支付的优惠券超时可以重选。已发起支付、提交凭证待审或已确认收款的订单保留用券资格，直到有明确结论，后台不可直接撤销锁定券。

微信及支付宝通知入口为 `POST /api/v1/commerce/webhooks/{provider}`。只采信核验后的交易记录，不凭浏览器返回标记付款。发起前保存原商户订单号。原渠道、同一待付记录且链接仍在本地许可期内方可继续。未返回链接或状态不明不得另发支付请求，需查原流水。未商用联调。

## 3. 退款与财务

- 用户 `POST /api/v1/commerce/refunds` 提交退款申请；后台 `POST /api/v1/admin/commerce/refunds/{refund_no}/review` 审核。
- 沙箱退款可自动成功并收回会员天数/未使用 Token；Token 已使用或存在预占时返回 `409`，进入人工处理。
- 真实退款尚未联调。处理中的退款只查询原渠道结果，凭证不全或未开放时不发起真实退款。
- `GET /api/v1/admin/commerce/finance` 返回订单数、履约数、实收、退款和净额；净额不等于利润，未扣渠道手续费。

## 4. 客服工单

用户端：`/support`。

- `POST /api/v1/support/tickets` 创建工单（账号/学习/AI/支付/会员/其他），可绑定本人附件 ID。
- `GET /api/v1/support/tickets`、`GET /api/v1/support/tickets/{ticket_no}` 查看列表与对话。
- `POST /api/v1/support/tickets/{ticket_no}/messages` 用户补充回复。

后台：`/admin/support`。

- `GET /api/v1/admin/support/tickets` 按状态筛选；`GET .../{ticket_no}` 查看含内部备注的完整记录。
- `POST .../messages` 公开回复会写站内消息通知；`internal=true` 只进内部备注。
- `PATCH .../{ticket_no}` 更新状态、优先级、指派客服；`resolved/closed` 后用户不能继续回复。

内部备注对用户接口不可见；附件只允许使用当前用户自己的、未删除附件。工单号码格式 `TKYYYYMMDDXXXXXXXX`。

## 5. 验证

- 后端定向测试：`app/tests/test_commerce.py`、`app/tests/test_support.py`、`app/tests/test_migration_consistency.py`。
- 后端全量：`500 passed, 1 skipped`（2026-12-08，人工交易切片追加后）。
- 前端全量分片：`745 passed, 1 skipped`；`npm run build` 通过。
- 空库迁移：`DATABASE_URL=sqlite:////tmp/commerce-mig.sqlite alembic upgrade head`，已验证创建六张 commerce 表与两张 support 表。
- 浏览器闭环：`docs/specification-baseline/evidence/20261208-commerce-support-browser/`，覆盖会员购买、沙箱支付、履约、客服工单、后台查看。
- 真实浏览器/接口验收仍受外部凭证与生产权限限制，不能以沙箱结果替代真实商户验收。

## 6. 外部阻断

真实微信/支付宝需要商户号、应用 ID、API v3 密钥、证书序列号/私钥或支付宝应用私钥/平台公钥；当前均未配置，因此真实收款、真实退款、渠道账单对账不可验收。配置后需补齐验签、主动查单、关闭订单、渠道账单下载和沙箱/生产分离，再开放对应模式。

## 商品上架与日常调整

在「商品与收款」进入「商品」。点「新增商品」，填写名称、售价和会员天数或 AI 额度，先对照用户预览再保存。可展开选择购买人群和限购次数。编号可自动生成，原价仅填写可核实的历史价格。保存到未上架后，点击「上架」核对价格与适用范围，收款方式和开放权限仍单独控制。

「调整展示」可改名称、介绍、推荐、标签、亮点、购买范围和限购次数。推荐商品排在前面。当前页保留最近一次修改的撤销入口，刷新或离开后需手动调整。上架和下架也适用。并发修改出现提醒时，先保留自己的文案再读取新版本。已创建的订单保留商品快照。会员中心调用 `GET /api/v1/commerce/my-products` 按账号展示，公开商品列表仍是公开内容，请勿填入私密资料。

## 额度包的购买与赠送

同一商品有两种发放方式。用户通过在线或人工渠道新下单，购买的额度无固定到期日，会员到期后仍可用。后台赠送时按商品的赠送天数发放。新增额度包时可展开「仅后台赠送时有效」来设置天数，赠送前在人工订单页核对期限。限期额度优先使用，同一到期时间按发放记录 ID 升序使用，无期限额度排在最后。退款仍按原单核对。

- 商品目录、报价和订单快照中，额度包的 `token_valid_days` 为 `null` 表示无固定到期。旧单继续使用快照中的天数，历史快照缺少该字段时沿用原来的 365 天。不会回填已发额度或改写旧订单。
- 为兼容原有客户端，后台新增和修改商品时仍用 `token_valid_days` 设置**赠送**天数（1 到 3650）。后台读取商品的 `gift_valid_days` 可核对当前赠送期限。赠送订单保存当时的具体天数。
- 对外开放前核对存量商品的标题、介绍及亮点，移除与新购买期限矛盾的手写文案。先备份、暂停下单和履约、停止旧钱包进程，再执行迁移 `b31a4d8e76c2` 与 `alembic check`。所有服务、后台任务和页面使用同版后再恢复写入。
- 未产生这类订单或额度时，可回退到 `260d67ce1f81`。一旦产生此类订单，即使尚未履约，旧服务也会错误套用一年期限。降级脚本会拒绝回退。此时保留新结构及快照，暂停相关写入并向前修复，不要强改到期日或单独切回旧服务。
