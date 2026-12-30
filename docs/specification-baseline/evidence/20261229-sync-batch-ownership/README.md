# 多窗口学习同步批次与回执保护

[草稿 #339](https://github.com/2667598938/yanshi/pull/339) 接续 [#338](https://github.com/2667598938/yanshi/pull/338)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `d329070b9ff5999b6f54cca1bbe524e833300aba`，修复提交为 `713410d366c6880923a5cfcbc2fc34cbe14ff129`。

## 场景与修改

- 在同一个 IndexedDB 写事务中读取或创建待确认命令。多窗口、丢回执、重启重发都复用同一操作编号和原始正文。
- 收到成功、冲突、操作编号被占用或无效计时的响应时，先在写事务中核对当前批次。若已被另一窗口确认，保留其后续批次。冲突、基准版本、队列和批次释放原子提交，写入失败可重试。
- 核对回执中的操作编号（如有）、记录编号集合、版本、类型和删除标记。拒收错配或重复条目，保留待确认命令。分页扫描可发送记录，最多取 200 条，跳过待补传图片的错题。
- 浏览器用同一账号打开两个窗口，离线复习后另一窗口尝试删除，再同时恢复网络。拦下两次提交并逐字段比对，服务端处理后逆序交还响应。两个页面都开始拉取更新，服务端版本由 1 升至 2，复习历史恰好一条。

## 开发验证

第一轮新增检查失败 7 项，涵盖双实例并发、迟到成功和三类错误、重复编号及错误操作编号。第二轮失败 6 项，涵盖无效正文或版本及前 200 条均等待上传。修复后加测释放批次写入失败时的回滚。最终前端 11 个文件 107 项通过，生产构建通过。SQLite 与 PostgreSQL 同步接口各 17 项通过。

Chromium 上 SQLite 复习检查 3 项通过，含八轮复习与离线重试、跨时区与离线重开、双窗口乱序回执。PostgreSQL 上双窗口乱序回执 1 项通过。加强两窗收件验证后并行检查时，SQLite 曾在点击尚未稳定的题卡时超时，未进入断网步骤。保留原断言及超时时间，单独复跑整个文件通过。全部使用本地合成账号与隔离数据库，未使用生产数据。独立复核和集成 CI 待办。

## 复验命令

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/sync/engine.js tests/sync-boundaries.test.js
  node_modules/.bin/vitest run tests/sync*.test.js tests/mistake-delete-retry.test.js tests/mistake-legacy-outbox-roundtrip.test.js tests/attachments.test.js tests/auth-switch.test.js tests/session-issues.test.js tests/mistake-review-*.test.js tests/mistakes.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
.venv/bin/ruff check app/tests/mistake_review_browser_check.py
.venv/bin/ruff format --check app/tests/mistake_review_browser_check.py
tests="app/tests/test_sync.py app/tests/test_sync_conflict.py app/tests/test_sync_cursor.py"
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q $tests --tb=short
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q app/tests/mistake_review_browser_check.py --tb=short
# 仅设置隔离的 PostgreSQL 测试套接字后执行
test -n "$YANSHI_TEST_ROOM_SOCKET" && .venv/bin/python -m pytest -q $tests --tb=short
test -n "$YANSHI_TEST_ROOM_SOCKET" && .venv/bin/python -m pytest -q app/tests/mistake_review_browser_check.py::test_stale_tab_cannot_delete_new_review --tb=short
```
