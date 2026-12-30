# 校验云端学习记录并隔离本机草稿键

[草稿 #340](https://github.com/2667598938/yanshi/pull/340) 接续 [#339](https://github.com/2667598938/yanshi/pull/339)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `e4fd9bb7d9aae10daa579ab9c58c84bf8b9f533a`，修复提交为 `7aacaa9eb2a409026ee8432c848d806c2d182017`。

## 复现与修复

- 先验证整个响应，再合并和推进游标。缺少记录数组、编号重复、正文与外层编号不一致、非法版本或分页不前进时保留原数据。下一次从原游标重试。保留无游标旧快照、服务器还原备份后游标较小的完整快照以及有效分页。
- 删除必须是显式 `null`。冲突中记录不存在时仍允许版本 0。首次拉取失败不会抢先上传本机预置数据。无效计时取回的云端快照、旧错题迁移和冲突正文也需校验。
- 本机键值表同时保存同步设置与未发送草稿。只允许云端个人资料和学习偏好使用各自的固定键。普通记录删除不会清理同名草稿，涵盖下行拉取、删除回执和采用云端版本。
- 首轮前端复现 18 项失败，补测同名任务删除及设置键错配又复现 5 项失败。修复后 17 个文件 262 项通过，生产构建通过。

## 浏览器复验

在本地 SQLite、Chromium 和合成账号上，手机离线录入带图错题，桌面修改后将题目和解析转入 AI。通过真实同步接口创建并删除编号为 `ai:draft` 的任务。先核对服务端版本 2 的墓碑，再等下一次增量请求携带已消费的游标。打开没有旧页面内存和会话缓存的新标签页。父版本构建的输入框为空，修复后完整题干、思路和解析均保留，图片宽度依次为 112、134、123 像素。第一次修复后运行在上传纯图片题时出现 SQLite 写锁超时，未进入草稿检查。保持原有断言单独复跑，上传并发问题另行跟进。未发送提问或调用生成模型，未连接生产服务。独立审计、集成 CI 和真机复验仍待进行。

## 复验命令

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/sync/engine.js tests/sync-boundaries.test.js
  node_modules/.bin/vitest run tests/sync*.test.js tests/mistake-delete-retry.test.js tests/mistake-legacy-outbox-roundtrip.test.js tests/attachments.test.js tests/auth-switch.test.js tests/session-issues.test.js tests/mistake-review-*.test.js tests/mistakes.test.js tests/learning-settings.test.js tests/*profile*.test.js tests/task-conflict-dialog.test.js tests/ai-view.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
.venv/bin/ruff check app/tests/mistake_images_browser_check.py
.venv/bin/ruff format --check app/tests/mistake_images_browser_check.py
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q app/tests/mistake_images_browser_check.py --tb=short
```
