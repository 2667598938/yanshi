# R0-12 Token钱包、计量与成本
状态 Proposed；BILL-D01 Approved。所有例数非正式价；not_run。
## 三量及桶
provider usage exact/estimated/unknown、local_units、研时Token、实际成本分开；星光独立不可互换。用户每次主动AI默认计量，本地低档、接入模型较高档；普通非AI及同run重连/确认不收费，显式活动例外；Owner专用AI只统计，不扣个人钱包或产生应付账款。所有账户拥有独立钱包，不允许共享余额或角色逃费。
bucket来源：subscription_cycle（当服务月结束未用到期）、purchased（建议无固定到期且会员过期不影响，退款/终止服务按合同处理）、registration/promotion/manual（明确领取时有效期和规则）。赠额不得伪装已购；同一注册资格幂等，绑定/重新引导不重复赠送。最早到期优先，无期限最后，同到期按已发布固定排序；付费/赠送分桶，消费收据逐桶可查。余额available/reserved/consumed/expired/refunded分开；整数单位及整数分、定点有理倍率，不浮点。
## 计量
每能力meter_key、计量源、最低正额度（成功AI且非免扣活动）、倍率分子分母、单位、上限、组合及舍入规则、版本。外部input/output/cache/reasoning是否重叠按协议归一，累计usage取最终可靠值，不逐delta累加；无外部调用不得伪造provider token。按run汇总可收费组件后依发布规则舍入；本地和外部组合不重复计同一能力。会员折扣和活动规则明确不叠加/叠加，免费活动不免限流及成本。报价显示最大额度、实际估算、route/model、政策、折扣及余额；低档/高档是同类费档，不保证任意复杂本地请求比任意极短外部便宜。价格更新不影响已接受run及未过期有效报价。
## 并发及结算
报价→认证/授权/模型可用→钱包及有效桶原子预占→持久run/outbox→attempt/tool→可验证usage→结算→释放→收据。每run唯一预约、每meter event唯一、每结算唯一；request hash不同拒绝重用幂等键；钱包与桶锁固定顺序，任意available/reserved非负。供应商网络不持长DB事务；未知发送不盲重发，独立reconciliation。预约过期不自动释放仍在合法run中的额度；失联核对后限时终结；桶过期后已授权run可结算原预约，剩余释放直接过期、不复活；无余额不得调用收费模型（已授权零扣活动除外）。超预算暂停/结束或明确追加授权；不强行负余额。
失败策略：未交付有效结果全释放（已证上游成本由平台承担），可见且可用部分按公示可核验计量结算；用户取消同理，禁止把预约上限当用量。未知usage优先保守核对，候选24h到期未核实释放不无期限冻结，不事后未经授权补扣。重复重连不重发；主动重新生成新报价及run。所有扣减可通过收据追溯；客服争议走补偿/反向账本，不能直接改balance。
## 对账及反例
账本事件GRANT/PURCHASE/RESERVE/SETTLE/RELEASE/EXPIRE/REFUND/ADJUST/REVERSAL，关联bucket、run/order、actor、reason、policy、idempotency、原事件；事件不可编辑，投影可重建，逐桶守恒。例月桶100、活动桶30（先到期）、购买桶200，预约120=活动30+月90，实际70按同序消耗30+40，释放月50；总可用260，原购买200不变。并发两个700预算仅一可用1000时成功。活动与钱包预算要分别预留、结算和回收，防免费活动超支。退款冻结指定购买桶未用份额、不能冻结无关订阅桶；若并发预约阻断退款或等待结算，不强制释放合法run。历史次数不推算Token余额。
## 经营成本及产品定价
Owner可设置每模型/能力费率及成本预算，但正式价格须真实供应商usage/账单、汇率、税费、支付手续费、存储、带宽、媒体、客服等成本验证。订阅收入、充值收款、未履约负债、退款、实际结算成本、优惠补贴、收入确认区分；Token数不是人民币；同一订阅收款不能按月重复计收入。示例假设月收入20元、渠道费0.2、模型成本6、其他可变成本2，贡献11.8元（未含税及固定成本），非利润承诺；低/中/高消费情景、会员额度充分使用、促销/退款/重度用户压力测试。Owner后台AI独立成本预算、并发熔断，不涉及用户扣费。
## 接口候选
wallet_accounts/buckets/ledger/reservations/allocations、meter_events、pricing_versions、usage_receipts、cost_observations、reconciliation_cases；GET /wallet、/wallet/buckets、/wallet/ledger、/ai/runs/{id}/receipt；POST /ai/quotes、/ai/runs；Owner调账专门预览、MFA/审批、原因、审计及唯一命令。