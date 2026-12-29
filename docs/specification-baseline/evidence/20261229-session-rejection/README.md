# 计时校验与排除时长

[草稿 #347](https://github.com/2667598938/yanshi/pull/347) 接续 [#346](https://github.com/2667598938/yanshi/pull/346)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `36bdb825b5c6da5d7e6fe4f2f1cee675146f17e7`，修复提交为 `9768d99a426affa03b93d1b97c4d891b1425c3c1`。

## 复现与约束

直父版本补查云端时修改计时或删除，旧 42201 会挂起新操作。向墓碑返回时长错误时也会生成无效计时冲突。统计提示把旧格式 30 分钟和已经归零但保留原时长的 10、5 分钟合计显示为 30 分钟。加入回归后两文件 4 失败、82 通过。

在确认批次的写事务内校验当前行、版本和正文。只挂起原计时，更新或删除按原基准在新命令中重试，删除收到不适用的校验错误保留原命令。40902 仍交给用户裁决最新本机内容。提示显示 45 分钟，有效时长和番茄数的过滤规则不变。

## 开发复验

- web 目录运行 `node_modules/.bin/vitest run tests/sync*.test.js tests/mistake-delete-retry.test.js tests/mistake-legacy-outbox-roundtrip.test.js tests/attachments.test.js tests/auth-switch.test.js tests/session-issues.test.js tests/mistake-review-*.test.js tests/mistakes.test.js tests/learning-settings.test.js tests/*profile*.test.js tests/task-conflict-dialog.test.js tests/ai-view.test.js tests/p2-mistakes-stats.test.js tests/stats*.test.js tests/timer*.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000`，26 文件 322 通过。网络交互使用桩，含模拟 DOM 对本机 3000 端口的连接拒绝日志，断言均通过。
- web 目录运行 `npm run build` 通过。同步引擎和两份测试的 Prettier 检查通过，StatsView.vue 仍列在 #343 原格式清单中。
- server 测试环境关闭真实支付，运行 `.venv/bin/python -m pytest -q app/tests/test_sync.py app/tests/test_sync_conflict.py app/tests/test_sync_cursor.py`，17 通过。生产构建配合隔离 SQLite 和本地 Chromium 运行 `MISTAKE_CHROMIUM=/usr/bin/chromium .venv/bin/python -m pytest -q app/tests/sync_conflict_browser_check.py`，跨页冲突与旧队列重开 2 通过。两个进程均有遥测依赖弃用提示。
- 延迟校验、墓碑及统计提示由定向自动化覆盖。未变动工作流、依赖或生产服务。#345 的 CI 仅覆盖原候选，本次仍须集成验证和独立复核。
