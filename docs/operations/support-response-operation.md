# 客服首次响应与解决时长

后台驾驶舱和客服工单现在记录真实服务时长，不依赖客服手工填写，也不把内部备注当成对用户的响应。

## 口径

- **首次响应**：工单创建后，管理员发出的第一条非内部（用户可见）回复时间。内部备注、状态修改、分配动作都不算首次响应。
- **首次响应分钟**：`first_response_at - created_at`，向下取整分钟。未公开回复前为 `null`。
- **解决分钟**：`closed_at - created_at`，向下取整分钟。工单改为 `resolved` 或 `closed` 时写入 `closed_at`；重新打开会清空该值。
- **未响应工单**：状态为 `open/processing/waiting_user` 且 `first_response_at` 为空的工单数。
- **平均首响/平均解决**：驾驶舱对全部有样本工单取算术平均，保留 1 位小数；没有样本返回 `null`。统计最多读取 5,000 张工单。

这些是运营观测值，不是对用户的合同 SLA；`/admin/support/report` 已提供按客服拆分的工作量/解决/评分/低分/活跃天数/打卡工时与 SLA 超时统计。详见 [support-worktime-sla](support-worktime-sla.md)。

## 数据

`support_tickets` 新增 `first_response_at datetime null`，迁移 `b4d6f8a0c2e4_support_first_response.py`，依赖 `a2c4e6b8d0f2`。

## 接口

- 工单 payload（用户/后台）新增：
  - `first_response_at`
  - `first_response_minutes`
  - `resolution_minutes`
- `GET /api/v1/admin/cockpit` 的 `queues.support` 新增：
  - `first_response_avg_minutes`
  - `resolution_avg_minutes`
  - `unresponded`

## 已验证

- 后端 `app/tests/test_support_response_metrics.py`：内部备注不触发首响；公开回复写入首响；解决写入解决时长；重开清空解决时长但保留首响；驾驶舱未响应数与均值同步。
- 浏览器 `docs/specification-baseline/evidence/20261209-support-response-metrics-browser/`：真实工单公开回复并解决后，驾驶舱显示“平均首响”“平均解决”和未响应数。

## 未做

- 已提供按客服账号拆分的工作量与打卡工时；仍未按优先级拆分时长。
- 已提供可配置首响/解决阈值与报表超时统计；仍没有超时自动提醒、自动升级或排班。
- 平均时长按创建时间直接相减，不含工作时间、节假日或暂停计时。
