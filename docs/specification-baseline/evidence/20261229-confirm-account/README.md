# 换号撤销旧弹窗与计时裁决

[草稿 #348](https://github.com/2667598938/yanshi/pull/348) 接续 [#347](https://github.com/2667598938/yanshi/pull/347)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `e7f4ab48bd4b01cfeb763d6d0e7339d32ef1f2ee`，修复提交为 `031455b4e76af0cc141de7f494f3190093cadbea`。

## 复现与边界

直父版本在换号、退出和同账号重新登录后仍显示旧的输入框，后续还有排队的删除确认。计时记录确认后才读取账号，可能使用新会话发送旧墓碑或处理同编号的新冲突。四个测试文件定向复现 11 失败、14 通过。

会话变化时取消当前和排队的对话框并重置旧内容，资料更新保留弹窗。计时裁决从用户点选起冻结提交内容，使在途轮询失效。确认和等待同步后核对账号与会话，卸载或弹窗换项后忽略旧选择。切库过程中隐藏旧计时和学习冲突。未修改服务端裁决规则。

## 开发复验

- web 目录运行 `node_modules/.bin/vitest run tests/auth-switch.test.js tests/session-issues.test.js tests/task-conflict-dialog.test.js tests/confirm-dialog.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000`，原复现集 25 项全部通过。补充正常删除及迟到轮询、正常放弃仅一次两项场景。
- web 目录运行 `node_modules/.bin/vitest run tests/*auth*.test.js tests/*session*.test.js tests/*confirm*.test.js tests/*dialog*.test.js tests/sync*.test.js tests/room-*.test.js tests/ai-view.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000`，含上述补充场景，25 文件 387 项通过。使用模拟会话、临时 IndexedDB 与模拟 DOM，未对真实账号操作。
- `node_modules/.bin/prettier --check src/App.vue src/components/ConflictDialog.vue src/components/SessionIssues.vue src/composables/useConfirm.js src/stores/auth.js tests/auth-switch.test.js tests/session-issues.test.js tests/task-conflict-dialog.test.js` 和 `npm run build` 通过。构建仍有动态导入提示。
- #345 保留原验收样本，#343 跟踪全量 CI 与保护规则。本候选独立审核、正式门禁与发布验收仍待完成。
