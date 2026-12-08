# 游客专注双标签单写复验 · 2026-12-08

修复提交：`31456788` + `f7665155`（`fix(focus): 计时锁不可用或残留超限时拒绝重复开始`）。

复验方法：沿用 [serial-handoff 探针](../serial-handoff-20261207/guest-timer-two-tabs.py)，在真实 Chromium 的同一游客上下文打开两个标签页，同时调用计时 store 的 `start()`，2 秒后各自 `finish()`，回读 IndexedDB 与 localStorage。

本机执行：

```bash
sed 's#/usr/bin/chromium#/usr/local/bin/chromium#' \
  docs/specification-baseline/evidence/serial-handoff-20261207/guest-timer-two-tabs.py > /tmp/guest-timer-two-tabs.py
python3 /tmp/guest-timer-two-tabs.py
```

结果（`run.json`，SHA-256 `23416c057e26fb528c3d159446d59952e7fa68a9246443986f5dd6e55a24003e`；最终实现连续 3 次复跑一致）：

- 两个标签并发开始：仅一个 `started=true`，另一个被拒；Web Locks 不可用或调用失败时拒绝开始，不降级成双写；
- 最终 IndexedDB 只有 1 条 `guest_local` 专注记录，无重叠记录；
- `outbox` 计数为 0，游客数据仍只留在本机；
- 结算后 localStorage 进行中快照已清空。

浏览器：Chromium `146.0.7680.31`。该证据同时覆盖 `F5` 原子验收中游客计时单写、游客本地结算与同步队列隔离的运行侧场景；独立审计状态不变。
