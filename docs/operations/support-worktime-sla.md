# 客服工时与 SLA 运行说明

客服绩效报表在原有“分配/未结束/解决/首响/解决时长/评分/低分/公开回复/活跃天”基础上，新增真实上下班打卡与 SLA 超时统计。

## 1. 打卡

表 `support_shifts`：

- `admin_id`：客服账号；
- `started_at / ended_at`：上班、下班时间；
- `note`：最多 200 字备注；
- 同一客服同时只能有一条未结束记录。

接口：

- `GET /api/v1/admin/support/shifts/current`：当前未结束打卡或 `null`；
- `POST /api/v1/admin/support/shifts/clock-in`：`{"note":"早班"}`；已有未结束记录返回 409；
- `POST /api/v1/admin/support/shifts/clock-out`：结束当前打卡；没有记录返回 409。

后台 `/admin/support` 顶部提供“上班打卡/下班 · 已上 X 分”按钮。工时只来自打卡记录，不用公开回复日期冒充工时；未打卡不产生工时。

## 2. SLA

配置：

```dotenv
SUPPORT_FIRST_RESPONSE_MINUTES=30
SUPPORT_RESOLUTION_MINUTES=1440
```

口径：

- 首响：工单创建到第一条管理员公开回复；内部备注、改状态、分配都不算首响；
- 解决：工单创建到 `closed_at`；未关闭工单按当前时间判断是否已超过解决阈值；
- 首响超时、解决超时分别统计；同一工单可以同时命中两项；
- 工单 payload 新增 `sla`：两个阈值、两个截止时间、两个超时布尔值；
- 报表新增 `sla` 总览和每个客服的 `first_response_breaches`、`resolution_breaches`、`sla_breached`、`sla_compliance_rate`；
- 报表新增 `work_minutes`、`clocked_in`，按统计窗口裁剪打卡区间，未结束打卡按当前时间累计。

## 3. 边界

- 这是运营观测值，不是对用户的合同 SLA；没有自动提醒、自动升级、排班、请假、跨时区班次或薪资结算。
- 自然时间计算，不扣除午休、节假日；如果需要“工作时间 SLA”，要另做班次日历和暂停计时。
- 打卡可由任一管理员操作；没有管理员角色细分或主管审批。
- 报表最多读取 90 天、10,000 条工单、10,000 条打卡；超出窗口需缩小范围。

## 4. 验证

- 后端 `app/tests/test_13456_features.py`：
  - 上班→当前打卡→重复上班 409→改早班时间→报表工时≥60 分→下班→当前为空；
  - 3 小时未首响工单在默认 30 分阈值下被标记首响超时；
- 后台报表 UI 显示工时/SLA 列，工单详情显示首响与解决 SLA 徽标。
