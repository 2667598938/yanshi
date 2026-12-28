# 用户分群运行说明

后台入口 `/admin/segments`，接口前缀 `/api/v1/admin/segments`。分群按受控规则动态计算当前成员，不保存用户名单快照；公告和营销活动可以直接用分群标识触达。

## 1. 规则白名单

所有条件为 AND：

- `vip`：`active`（有效会员/永久会员）、`expired`（会员已过期）、`never`（从未开通）。
- `registered_days_min` / `registered_days_max`：注册天数范围，0-3650。
- `last_seen_days_max`：最近活跃天数，没有 `last_seen_at` 的用户不命中。
- `ai_requests_min`：累计 AI 请求次数下限，来自 `ai_usage_daily`。
- `token_balance_min`：当前有效 Token 余额下限，来自 `ai_wallet_buckets` 的 `available-reserved`。
- `has_purchase`：有过 `confirmed` 或 `fulfilled` 的人工订单。
- `has_support`：提交过任意客服工单。
- `onboarding`：`done` / `not_done`。

未知字段直接 400，不接受脚本、SQL 或任意表达式。

## 2. 接口

- `GET /api/v1/admin/segments?include_disabled=true`
- `POST /api/v1/admin/segments`
- `POST /api/v1/admin/segments/preview`：只算人数和前 10 个样例，不落库。
- `PATCH /api/v1/admin/segments/{id}`
- `DELETE /api/v1/admin/segments/{id}`：软停用，不删除规则。
- `GET /api/v1/admin/segments/{id}/members?offset=&limit=`

分群成员只包含 `status=active`、`role=member` 的账号；管理员不计入。

后台预览对应发起时的筛选规则。修改规则后，页面清除旧人数和样例，并提示重新预览。保存仍使用编辑器当前规则。

## 3. 精准触达

- 公告 `audience=segment` 时，`audience_value` 是分群 code 列表；发布 fanout 与 active 展示都会重新计算成员。
- 营销活动 `audience=segment` 时，同样使用分群 code 列表；领取资格、站内通知和统计目标人数都按当前成员计算。
- 分群停用后，不再命中；已发送的站内消息不会撤回。
- 定向公告在用户公告条中优先于全体公告展示，最多同时展示 3 条。

## 4. 统计与边界

- 分群人数是查询时实时计算，不是历史快照；用户行为变化会立即影响人数。
- AI 请求和 Token 余额按累计/当前有效额度计算，不含已过期钱包桶。
- 当前最多扫描 10,000 个活跃成员；超过后需要改为 SQL 预筛或离线人群包。
- 分群规则没有版本历史；编辑只保留当前版本号和更新时间。
- 这不是用户画像标签系统，没有任意标签、事件序列、漏斗或跨时间窗口条件。
