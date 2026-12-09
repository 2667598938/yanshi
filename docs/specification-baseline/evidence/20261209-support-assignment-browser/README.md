# 客服工单分配浏览器验收（2026-12-09）

真实本地 Chromium 流程：

1. 管理员创建测试会员，用户经 API 建一张新工单。
2. 管理员登录 `/admin/support`，列表按“未分配”筛选，能搜到该工单，处理人为空。
3. 打开详情，处理人下拉框为“未分配”；发送公开回复“我来处理这张工单。”后，下拉框自动变为“管理员”。
4. 返回列表，按“我的工单”筛选，能搜到同一工单。

## 结果

- `run.json`：`assignee_before=0`、`assignee_after=10`、未分配可见 1、我的工单可见 1，`passed=true`。
- 截图 01：自动认领后的详情；02：我的工单筛选结果。
- 该证据只证明分配与筛选，不证明自动轮询派单或客服绩效工时。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-support-assignment-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```

依赖本地后端 `127.0.0.1:8000`、前端 `127.0.0.1:27341` 与 Chromium `/usr/local/bin/chromium`。
