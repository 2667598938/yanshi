# 游客专注双标签单写复验 · 2026-12-08

修复提交：`31456788`（`fix(focus): 跨标签页互斥游客计时，避免重叠专注记录`）。

复验方法：沿用 [serial-handoff 探针](../serial-handoff-20261207/guest-timer-two-tabs.py)，在真实 Chromium 的同一游客上下文打开两个标签页，同时调用计时 store 的 `start()`，2 秒后各自 `finish()`，回读 IndexedDB 与 localStorage。

本机执行：

```bash
sed 's#/usr/bin/chromium#/usr/local/bin/chromium#' \
  docs/specification-baseline/evidence/serial-handoff-20261207/guest-timer-two-tabs.py > /tmp/guest-timer-two-tabs.py
python3 /tmp/guest-timer-two-tabs.py
```

结果（`run.json`，SHA-256 `9938bfa41ac60136c1d3090036418d87c816278dd6139a2566b178bc14a65041`）：

- 两个标签并发开始：仅一个 `started=true`，另一个被拒；
- 最终 IndexedDB 只有 1 条 `guest_local` 专注记录，无重叠记录；
- `outbox` 计数为 0，游客数据仍只留在本机；
- 结算后 localStorage 进行中快照已清空。

浏览器：Chromium `146.0.7680.31`。该证据同时覆盖 `F5` 原子验收中游客计时单写、游客本地结算与同步队列隔离的运行侧场景；独立审计状态不变。
