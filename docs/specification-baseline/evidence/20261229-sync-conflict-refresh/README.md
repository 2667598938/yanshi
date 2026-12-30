# 跨窗口刷新冲突与首次同步原子入队

[草稿 #342](https://github.com/2667598938/yanshi/pull/342) 接续 [#341](https://github.com/2667598938/yanshi/pull/341)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `87d4f26dd9a6a5a2893fb0edfc0b388971c78c5e`，修复提交为 `ede74289cc6b4c2600dcd7af186a7d734c07d9d5`。

## 复现

同一账户打开两个页面，断网完成任务。另一设备在服务端更新任务后恢复网络产生冲突。第二个页面选择云端并关闭。再次更新云端标题时，旧窗口的弹窗仍在，且可能推进共享游标并跳过后续版本。另一个独立场景中，两个窗口同时首登使 2 个预置科目产生了 4 条待发记录。中断第二次写入会残留第一条。

## 修复

- 将弹窗保留为用户决策时看到的快照。合并、重发与旧数据修复在各自事务内核对当前库的冲突。同步开始及拉取结束后重新读取冲突列表，处理已解决和新增的冲突。用户操作前原有的版本比对继续生效。
- 首登先拉取，随后在一个写事务内复核完成标记，排除待裁决、已入队和仅本机使用的条目。新增内容各自获得变更版本，和初始化标记一起提交或回滚。
- 保留旧队列原有记录。历史重复项需要单独核对与恢复。

## 开发验证

父版本上 7 个新增前端检查均失败。SQLite 与 Chromium 也复现另一标签页已完成裁决，原页面仍在显示旧冲突。修复后 61 项同步边界检查通过，扩大至前端 17 个文件 269 项通过。生产构建通过。

修复后的 Chromium 双标签页检查在 SQLite 和 PostgreSQL 各通过 1 项。原窗口结束待裁决状态并显示另一设备后续编辑的新标题，服务端仍为版本 3、未完成状态。仅使用本地合成账户。独立审查及集成 CI 尚未完成。

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/sync/engine.js tests/sync-boundaries.test.js
  node_modules/.bin/vitest run tests/sync*.test.js tests/mistake-delete-retry.test.js tests/mistake-legacy-outbox-roundtrip.test.js tests/attachments.test.js tests/auth-switch.test.js tests/session-issues.test.js tests/mistake-review-*.test.js tests/mistakes.test.js tests/learning-settings.test.js tests/*profile*.test.js tests/task-conflict-dialog.test.js tests/ai-view.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
.venv/bin/ruff check app/tests/sync_conflict_browser_check.py
.venv/bin/ruff format --check app/tests/sync_conflict_browser_check.py
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q app/tests/sync_conflict_browser_check.py --tb=short
test -n "$YANSHI_TEST_ROOM_SOCKET" && .venv/bin/python -m pytest -q app/tests/sync_conflict_browser_check.py --tb=short
```
