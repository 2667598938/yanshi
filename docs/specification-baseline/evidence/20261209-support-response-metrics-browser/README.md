# 客服首次响应与解决时长浏览器验收（2026-12-09）

真实本地 Chromium 流程：

1. 管理员创建测试会员。
2. 用户提交学习类工单，接口确认 `first_response_at=null`。
3. 管理员发送公开回复，接口确认首次响应时间写入。
4. 管理员将工单改为 `resolved`，接口确认解决分钟写入。
5. 管理员打开 `/admin/cockpit`，客服卡显示“平均首响”“平均解决”和未响应数。

## 结果

`run.json` 记录 `first_response_minutes=0`、`resolution_minutes=0`（本地瞬时操作）、驾驶舱均值 `0.0`、`unresponded=18`（开发库已有历史工单），`passed=true`。这是真实接口与页面数据，不是模拟支付或财务流水。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-support-response-metrics-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```
