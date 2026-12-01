# F2 会员、范围化Token、活动及支付 · 字段字典
状态：Proposed（ENG-D01–06方向Approved）。45个候选逻辑表。所有字段默认NOT NULL，?为可空；公共字段及类型见69。字段逐项列明，物理列长度、枚举成员、保留期、约束实现及索引实测仍需冻结。无DDL。
## commerce.membership_tiers
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| tier_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：tier_key。候选索引：state。约束：基础款+其他等级可配置。

## commerce.tier_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| tier_id | UUID | NO | FK→membership_tiers.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| effective_from | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：tier_id,version。候选索引：tier_id,state。约束：版本化承诺。

## commerce.entitlement_definitions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| entitlement_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| schema_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| value_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| merge_rule | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| baseline_protected | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：entitlement_key,schema_version。候选索引：entitlement_key。约束：18组权益目录不是固定18字段。

## commerce.tier_entitlements
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| tier_version_id | UUID | NO | FK→tier_versions.id |
| definition_id | UUID | NO | FK→entitlement_definitions.id |
| value | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：tier_version_id,definition_id。候选索引：definition_id。约束：基础功能/数据权利不能锁定。

## commerce.quota_scope_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| scope_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| route_class | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：scope_key,version。候选索引：scope_key,state。约束：local_only/general/指定用途，不随新配置改已发范围。

## commerce.quota_scope_meters
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| scope_version_id | UUID | NO | FK→quota_scope_versions.id |
| meter_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：scope_version_id,meter_key。候选索引：meter_key。约束：显式能力资格集合；通用范围语义需注册。

## commerce.tier_grant_policies
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| tier_version_id | UUID | NO | FK→tier_versions.id |
| grant_slot_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scope_version_id | UUID | NO | FK→quota_scope_versions.id |
| amount | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expiry_rule | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：tier_version_id,grant_slot_key。候选索引：scope_version_id。约束：稳定slot跨政策版本；基础月额仅本地，额度未定。

## commerce.products
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| product_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：product_key。候选索引：kind,state。约束：会员/Token包独立。

## commerce.sku_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| product_id | UUID | NO | FK→products.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| tier_version_id | UUID | YES | FK→tier_versions.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| price_minor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| service_months | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| grant_scope_id | UUID | YES | FK→quota_scope_versions.id |
| grant_amount | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| terms_version | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：product_id,version。候选索引：product_id,state。约束：按产品类型约束，真实价格待核。

## commerce.order_quotes
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| sku_version_id | UUID | NO | FK→sku_versions.id |
| campaign_version_id | UUID | YES | FK→campaign_versions.id |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| payable_minor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| terms_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| quote_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| accepted_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,expires_at。约束：锁定真实购买承诺、优惠、条款。

## commerce.purchase_orders
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| quote_id | UUID | NO | FK→order_quotes.id |
| order_no | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| payable_minor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| paid_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| closed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：order_no;quote_id。候选索引：account_id,created_at;state,created_at。约束：订单不等于支付或履约。

## commerce.payment_channels
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| channel_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| merchant_namespace | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| readiness | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| secret_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：channel_key,merchant_namespace。候选索引：readiness。约束：微信/支付宝候选分批真实验证，不存密钥。

## commerce.payment_attempts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| order_id | UUID | NO | FK→purchase_orders.id |
| channel_id | UUID | NO | FK→payment_channels.id |
| attempt_no | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| external_order_no | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| dispatched_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| checked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：order_id,attempt_no;channel_id,external_order_no。候选索引：state,created_at。约束：未知不盲重下单。

## commerce.payment_inbox
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| channel_id | UUID | NO | FK→payment_channels.id |
| provider_event_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| payload_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| signature_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| receipt_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| received_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：channel_id,provider_event_key。候选索引：state,received_at。约束：原始敏感报文受限保留；验签后持久入站。

## commerce.payment_transactions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| order_id | UUID | NO | FK→purchase_orders.id |
| attempt_id | UUID | YES | FK→payment_attempts.id |
| channel_id | UUID | NO | FK→payment_channels.id |
| provider_txn_id | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| amount_minor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| verified_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：channel_id,provider_txn_id。候选索引：order_id,state;verified_at。约束：真实到账唯一；重复付款与履约分开。

## commerce.order_fulfillments
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| order_id | UUID | NO | FK→purchase_orders.id |
| benefit_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| cycle_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| fulfilled_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| receipt_id | UUID | YES | FK→command_receipts.id |
| payment_transaction_id | UUID | YES | FK→payment_transactions.id |
| fulfillment_basis | TEXT | NO | verified_payment；authorized_zero_order仅在独立政策验收后允许 |

业务唯一键：order_id,benefit_key,cycle_key。候选索引：state,created_at。约束：唯一履约，不等待日终对账；正价订单必须引用同owner同order的真实核验交易，重复支付不得重复履约；零价权益不伪造付款，独立授权零价路径未验收则关闭。

## commerce.subscriptions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| tier_id | UUID | NO | FK→membership_tiers.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| anchor_day | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| anchor_local_time | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| anchor_timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| renewal_mode | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state。约束：首期手动续费；跨等级并行策略未核。

## commerce.subscription_terms
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| subscription_id | UUID | NO | FK→subscriptions.id |
| order_id | UUID | YES | FK→purchase_orders.id |
| tier_version_id | UUID | NO | FK→tier_versions.id |
| starts_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| ends_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| terms_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：subscription_id,starts_at;order_id。约束：同订阅不重叠；按公历月锚点顺延，已售承诺保护。

## commerce.entitlement_grants
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| definition_id | UUID | NO | FK→entitlement_definitions.id |
| tier_version_id | UUID | YES | FK→tier_versions.id |
| term_id | UUID | YES | FK→subscription_terms.id |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| value | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| valid_from | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,source_kind,source_key,definition_id。候选索引：account_id,definition_id,expires_at。约束：历史永久权益经证据确认；不可无声缩减。

## commerce.cycle_grants
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| subscription_id | UUID | NO | FK→subscriptions.id |
| term_id | UUID | NO | FK→subscription_terms.id |
| grant_policy_id | UUID | NO | FK→tier_grant_policies.id |
| cycle_start | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| cycle_end | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| grant_slot_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：subscription_id,cycle_start,grant_slot_key。候选索引：account_id,cycle_start。约束：不能因scope/policy版本变化重复发放；追加独立事件。

## commerce.wallet_accounts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id。候选索引：account_id。约束：唯一用户Token钱包，不属于Owner主体。

## commerce.wallet_buckets
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| wallet_id | UUID | NO | FK→wallet_accounts.id |
| scope_version_id | UUID | NO | FK→quota_scope_versions.id |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| cycle_grant_id | UUID | YES | FK→cycle_grants.id |
| order_id | UUID | YES | FK→purchase_orders.id |
| granted | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| available | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| reserved | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| refund_frozen | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| consumed | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expired | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| refunded | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| valid_from | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：wallet_id,source_kind,source_key。候选索引：wallet_id,expires_at,state;order_id;cycle_grant_id。约束：各余额非负；购买包无固定到期；来源及范围不可静默改；守恒。

## commerce.meter_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| meter_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| route_class | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| unit | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| numerator | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| denominator | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| min_charge | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| rounding_rule | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：meter_key,version。候选索引：meter_key,state。约束：费率与舍入待核；分母正数；整数Token。

## commerce.ai_quotes
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| route_version_id | UUID | NO | FK→ai_route_versions.id |
| model_version_id | UUID | YES | FK→ai_model_versions.id |
| context_scope_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| policy_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| quote_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| estimated_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| max_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| accepted_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| audience | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：principal_id,expires_at。约束：用户/Owner报价分离；无隐藏付费理解。

## commerce.ai_quote_budgets
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| quote_id | UUID | NO | FK→ai_quotes.id |
| meter_version_id | UUID | NO | FK→meter_versions.id |
| budget_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| max_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| estimated_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：quote_id,budget_key。候选索引：meter_version_id。约束：按用途独立预算，总额校验。

## commerce.quota_reservations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| wallet_id | UUID | NO | FK→wallet_accounts.id |
| run_id | UUID | NO | FK→ai_runs.id |
| quote_id | UUID | NO | FK→ai_quotes.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reserved_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| closed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id。候选索引：wallet_id,state。约束：每run唯一预约；Owner无此行；run_id及quote_id为p作用域；account.principal_id必须等于run/quote.principal_id且kind=user，禁止Owner使用普通钱包。

## commerce.reservation_authorizations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| reservation_id | UUID | NO | FK→quota_reservations.id |
| quote_id | UUID | NO | FK→ai_quotes.id |
| authorization_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| accepted_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| authorization_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：reservation_id,authorization_key。候选索引：quote_id。约束：原预算与追加预算分别显式授权，不重复。

## commerce.reservation_allocations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| reservation_id | UUID | NO | FK→quota_reservations.id |
| authorization_id | UUID | NO | FK→reservation_authorizations.id |
| bucket_id | UUID | NO | FK→wallet_buckets.id |
| quote_budget_id | UUID | NO | FK→ai_quote_budgets.id |
| reserved_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| consumed_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| released_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expired_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：authorization_id,bucket_id,quote_budget_id。候选索引：reservation_id,bucket_id;bucket_id。约束：整数全局可行分配；逐项范围兼容，余额守恒；allocation的reservation/authorization/bucket同account，quote_budget经授权quote及principal桥校验；不能用不同报价或账户的预算占桶。

## commerce.meter_events
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| observation_id | UUID | YES | FK→ai_usage_observations.id |
| meter_version_id | UUID | NO | FK→meter_versions.id |
| event_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| quantity | NUMERIC（精度待核） | YES | 按字段名及本表规则；JSON须注册schema |
| certainty | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| billable_tokens | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| delivery_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id,event_key。候选索引：run_id,meter_version_id。约束：归一化计量、未知不造值；同源不双计。

## commerce.usage_settlements
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| run_id | UUID | NO | FK→ai_runs.id |
| reservation_id | UUID | YES | FK→quota_reservations.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| charged_tokens | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| metered_tokens | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| finalized_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| receipt_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：run_id。候选索引：principal_id,finalized_at。约束：一次终结；Owner无预约且扣0；未知未终结；用户run的reservation通过account.principal_id核验，Owner run禁止有reservation；账本写入和计量结算独立而原子关联。

## commerce.settlement_allocations
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| settlement_id | UUID | NO | FK→usage_settlements.id |
| allocation_id | UUID | NO | FK→reservation_allocations.id |
| consumed | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| released | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expired | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：settlement_id,allocation_id。候选索引：allocation_id。约束：不得超原预约；释放过期桶不复活。

## commerce.wallet_ledger
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| bucket_id | UUID | NO | FK→wallet_buckets.id |
| event_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_granted | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_available | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_reserved | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_frozen | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_consumed | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_expired | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_refunded | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| run_id | UUID | YES | FK→ai_runs.id |
| order_id | UUID | YES | FK→purchase_orders.id |
| reverses_id | UUID | YES | FK→wallet_ledger.id |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| policy_hash | BYTEA | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：bucket_id,event_key。候选索引：bucket_id,occurred_at;account_id,occurred_at;run_id;order_id。约束：追加不可编辑；整数守恒；补偿关联原事件。

## commerce.refund_requests
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| order_id | UUID | NO | FK→purchase_orders.id |
| quote_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| amount_minor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| requested_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| reviewed_by | UUID | YES | FK→principals.id |
| submitted_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| payment_transaction_id | UUID | NO | FK→payment_transactions.id |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：order_id,state;account_id,requested_at。约束：真实合同/法定退款规则待核；累积不超实付；核对同订单同账户同渠道原交易，单笔已退+未决申请不超实际交易金额；重复到账退款不挪用正常履约桶。

## commerce.refund_freezes
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| refund_id | UUID | NO | FK→refund_requests.id |
| bucket_id | UUID | NO | FK→wallet_buckets.id |
| frozen_tokens | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：refund_id,bucket_id。候选索引：bucket_id,state。约束：仅原订单可退余额；不冻无关桶。

## commerce.refund_attempts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| refund_id | UUID | NO | FK→refund_requests.id |
| channel_id | UUID | NO | FK→payment_channels.id |
| request_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| provider_refund_id | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| checked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：channel_id,request_key。候选索引：refund_id,state;state,created_at。约束：渠道唯一退款意图，未知不重发；provider id非空唯一。

## commerce.reconciliation_cases
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| case_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| subject_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| subject_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| discrepancy_schema | JSONB（注册结构） | YES | 按字段名及本表规则；JSON须注册schema |
| resolved_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：status,created_at;subject_kind,subject_ref。约束：支付/AI/账本异常独立核对。

## commerce.channel_statement_rows
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| channel_id | UUID | NO | FK→payment_channels.id |
| statement_day | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| row_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| provider_txn_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| amount_minor | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| fee_minor | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| match_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：channel_id,statement_day,row_key。候选索引：match_state,statement_day。约束：渠道财务对账，不替代实时付款核验。

## commerce.cost_observations
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| run_id | UUID | YES | FK→ai_runs.id |
| auth_delivery_id | UUID | YES | FK→verification_deliveries.id |
| provider_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| currency | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| amount_minor | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| certainty | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| observed_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：provider_key,source_ref。候选索引：observed_at;run_id。约束：原币成本/估计/未知；不等于用户Token或利润。

## commerce.campaign_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| campaign_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| scope_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| eligibility_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| discount_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| starts_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| ends_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：campaign_key,version。候选索引：state,starts_at。约束：活动版本锁定，预算与优惠不混。

## commerce.campaign_budgets
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| campaign_version_id | UUID | NO | FK→campaign_versions.id |
| budget_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| unit | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| limit_amount | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| reserved | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| spent | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：campaign_version_id,budget_kind,unit。候选索引：campaign_version_id。约束：用户减免与真实成本预算分别记量；非负不超限。

## commerce.campaign_reservations
作用域：认证主体（用户/Owner/服务按权限）。PK=id；另UNIQUE(principal_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| principal_id | UUID | NO | FK→principals.id |
| budget_id | UUID | NO | FK→campaign_budgets.id |
| run_id | UUID | YES | FK→ai_runs.id |
| order_id | UUID | YES | FK→purchase_orders.id |
| reservation_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reserved_amount | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| spent_amount | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| released_amount | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：budget_id,reservation_key。候选索引：run_id;order_id。约束：活动预算与钱包原子协调；run/order用途互斥。

## commerce.campaign_claims
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| campaign_version_id | UUID | NO | FK→campaign_versions.id |
| qualification_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| benefit_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：campaign_version_id,account_id,qualification_key。候选索引：account_id,state。约束：注册礼包/试用/邀请达成不重复发。

## commerce.commercial_codes
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| campaign_version_id | UUID | YES | FK→campaign_versions.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| scope_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| max_uses | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| used_count | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：digest。候选索引：kind,state,expires_at。约束：兑换码/券与身份/房间码分用途。

## commerce.commercial_redemptions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| code_id | UUID | NO | FK→commercial_codes.id |
| redemption_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| fulfillment_id | UUID | YES | FK→order_fulfillments.id |

业务唯一键：code_id,account_id,redemption_key。候选索引：account_id,created_at。约束：预检不核销；额度次数原子。

## commerce.referral_attributions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| inviter_id | UUID | NO | FK→accounts.id |
| campaign_version_id | UUID | NO | FK→campaign_versions.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| attributed_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：campaign_version_id,account_id。候选索引：inviter_id,state。约束：单层防自邀，归因窗口待核。
