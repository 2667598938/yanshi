# 保护未发送的 AI 草稿与附件

[草稿 #338](https://github.com/2667598938/yanshi/pull/338) 接续 [#337](https://github.com/2667598938/yanshi/pull/337)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `618a38910f405e456e16c4ef6357b6ee4a90e7e8`，修复提交为 `f467a48f8d87af9a3b95c0c31f4798be62ed52d7`。

## 用户行为

- 目标草稿包含文字、图片或文档时，先让用户选择保留或替换。取消时保留原有输入，离开页面或切换会话时撤销确认。
- 确认期间不占用写锁。写入前在同一事务内再次核对本机草稿及当前窗口的临时文字。若内容已变化，提示核对，不覆盖也不跳转。
- 默认草稿和历史会话仍使用各自的键。浏览器窗口内文字和数据库草稿不一致时，仅恢复当前窗口文字，防止发出另一份问题的附件。其他窗口已有的数据库草稿在此读取过程中保留。

## 验证

父版本上新增的 6 个用例均失败，涉及取消保留、确认期间变化、换号、空文字遮挡、另一窗口的附件和院校资料入口。修复后 4 个文件 136 项通过。生产构建、Prettier 和 Ruff 检查均通过。前端全量回归 Node 5 项、Vitest 1095 项通过。默认未启用的后台管理员浏览器测试 1 项跳过。专项已包含在全量统计内。

SQLite 配合 Chromium 156 的跨端图片检查通过。手机宽度录入错题、离线恢复、上传回执丢失后重试及桌面修改均保留。随后桌面模拟存在未写入本地数据库的会话文字。取消替换仍在原题，原文仍在。再次确认后核对输入框完整题干、思路和解析，依次看到宽度 112、134、123 像素的两张题图及一张解析图。本机合成账号，禁止站外请求，未点击发送、调用模型生成或使用真实账号。独立审计和真机另验。

## 复验命令

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/composables/useAiDraftTransfer.js tests/ai-view.test.js tests/mistake-book-session.test.js tests/school-management.test.js
  node_modules/.bin/vitest run tests/mistake-book-session.test.js tests/mistake-ai-images.test.js tests/ai-view.test.js tests/school-management.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
  npm test -- --maxWorkers=3 --testTimeout=30000 --hookTimeout=30000
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
.venv/bin/ruff check app/tests/mistake_images_browser_check.py
.venv/bin/ruff format --check app/tests/mistake_images_browser_check.py
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q app/tests/mistake_images_browser_check.py --tb=short
```
