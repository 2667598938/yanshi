# R0-12 支付、订单、退款及财务对账
状态：R0-12产品原则 Approved；派生工程细则 Proposed；未接真实商户，未运行测试。不构成法律/税务合规结论。
## 渠道
首期规划中国大陆网页微信支付、支付宝候选，按真实经营主体、商户资质、支付场景及费率审批分批启用；不使用个人收款码自动判付，不由前端截图确认。未验证渠道隐藏购买入口或明确暂不可用；兑换码/人工授予独立，不伪造付费订单。微信支付官方APIv3验签 https://pay.wechatpay.cn/doc/v3/merchant/4012365352 及接入检查 https://pay.wechatpay.cn/doc/v3/merchant/4061594146 支持验签及订单归属金额核对；支付宝官方完整商户产品合同及接口仍待核验。各渠道adapter独立签名、查询、退款及账单；禁止自存银行卡敏感数据；密钥掩码轮换隔离，测试/生产隔离。
## 订单状态与幂等
order created→pending_payment→paid→fulfillment_pending→fulfilled；failed/closed及异常paid_after_close独立处理，不将未支付发放。支付attempt、transaction、fulfillment、refund独立状态；quote锁user/SKU/version/amount/currency/权益/活动/expiry；前端返回只触发查单，绝不直接标paid。回调先校验原文签名/证书、解密与渠道状态，核对商户、app、订单号、金额币种、用户归属及交易号唯一；事件先持久化inbox再应答，重复/乱序安全处理；丢通知主动查单，超时未知不盲重下单。已支付的履约通过事务outbox按(order_id,benefit_kind,cycle)唯一，失败可重试并提示用户已付待发；补偿与人工客服可查。订单关闭后真实到账不能丢弃，独立核对并按授权履约或原路退款；重复付款非重复发放，单列超额退款。支付二维码/跳转有效期及订单状态可见。
## 退款
未付款取消免费；已付款按购买时公示条款及适用消费者权利办理，不默认全部不可退；会员期限、已消费Token、已使用增值权益及可退余额按明确公式，不能仅按剩余Token机械决定法定退款。购买包候选按同订单可退未使用额度比例及实际支付金额计算，赠额无现金价值、折扣按原订单分摊，具体四舍五入及法定例外另审。会员候选按未履约服务期及已兑现权益核算，不随意用原价追回折扣；试算展示原因、金额、受影响权益。退款申请→审核→冻结可退余额→提交渠道→处理中/未知→成功/失败；部分退款累积不超实付。退款成功才扣回该订单相应未消费额度及终止/缩短明确的未来权益，失败释放，已消耗不负余额、不动其他桶；争议人工按合同及法定权利处理。异步退款未知状态保持待核对，不重复发起，原路退款，不许Owner改成成功；退款完成收据与审计。
## 续费与消费者权益
首期手动续费；自动续费另行用户主动选择，非默认勾选，清晰展示周期、价格及下一次扣款，随时显著简便取消，依法提供提前提醒；取消保留已付期限。现行市场监管总局《网络交易监督管理办法》 https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2025/art_4b47c79b8d994a42bba4835997688faa.html 及其修订 https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2025/art_9a25ec2d27654df8b1c1eba936f4be7a.html 为候选合规依据；具体提醒期限、消费者权益保护法实施条例、数字服务退款、未成年人、发票/税务及地域资质上线前由合格专业人士复核。产品候选提前至少5日提醒（若适用规则更严格从其规定）；通知失败不视作用户已同意。
## 财务
每日支付/退款账单按商户、渠道、交易、订单、金额、币种和时间核对，分已支付未履约、履约未付款异常、重复到账、退款差异、手续费、未知；异常队列含证据、责任人、处理及审计。现金收款、待履约权益、退款、渠道实际结算及AI成本分表；收入确认由财务政策确定，不把钱包充值自动当已实现收入。提供订单凭证、发票申请候选（待主体税务核定）、导出和权限隔离；Owner可暂停新收款但保留查询、退款及历史。沙箱及真实小额付款/回调/查单/退款/对账必须通过，真实商户和经营资质未批准不得上线。
## 候选实体/接口
orders/quotes/payment_attempts/provider_transactions/webhook_inbox/fulfillment_events/refunds/refund_allocations/reconciliation_batches/cases/financial_events；POST /orders、/orders/{id}/payment-attempts、/refunds/quote、/refunds/confirm；GET /orders/{id}、/refunds/{id}；回调按渠道独立；Owner财务专权，禁止AI直接支付、退款或调账，AI只读授权数据/草稿并按批准流程。