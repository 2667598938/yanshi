# 恢复旧版首次同步留下的重复记录

[草稿 #344](https://github.com/2667598938/yanshi/pull/344) 接续 [#342](https://github.com/2667598938/yanshi/pull/342)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `03f6047707c3dd480b720df08ed65300f1e40978`，修复提交为 `0f788255c76b91117d15813d79155c4c277734d2`。

## 边界

旧版首次登录可能把同一内容写入两次。服务端在写入前拒绝同一命令内的重复编号。仅修复同时满足旧初始化形态、没有变更版本、起始版本为零、记录编号与类型一致、待提交正文相同的多余副本。

- 旧命令只含一个副本时保留原操作编号和正文，允许服务器确认早已执行的请求。只有命令本身有已核实的重复项时才重新选取当前队列内容并生成新编号。
- 如果原命令能证明第一行就是旧副本，允许第一行已经有新版本。保留其最新编辑或删除。移除冗余行与新命令落库同一事务提交，失败全部回滚。
- 正文不一致或有独立版本的副本保留，不推测用户希望丢弃哪一项。此类异常数据仍可能被服务端拒绝，需要另行核对。

## 验证

第一轮 6 个用例在父版本失败。修复后补充合法单条旧命令的原样重放与独立版本保护。同步边界文件 70 项通过，含命令丢回执后重启、后续任务、编辑与删除、事务失败。

生产构建通过。前端默认测试 5 项 Node 和 1,151 项 Vitest 通过，另有 1 项管理员浏览器检查默认跳过。单独启用该检查后通过，覆盖本地模拟网关、1280 和 390 像素宽度。未调用真实模型或计费服务。

Chromium 在 SQLite、PostgreSQL 两种配置上各通过 2 项。先实测服务端拒绝双份同编号的命令。测试账号完成真实初始化后离线写入两份旧格式副本及原命令，关闭原页面并重新联网，在新页面观察到一次新命令，内容只有一份任务，服务端版本为 1。另一项复验双窗口处理冲突后继续接收版本 3。最初测试夹具在账号库就绪前尝试写入，改为等待真实云端任务可见及下一次拉取，并为本地夹具事务补充报错。独立审计和集成 CI 待办。

## 复验命令

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/sync/engine.js tests/sync-boundaries.test.js
  node_modules/.bin/vitest run tests/sync-boundaries.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
  npm test -- --maxWorkers=3 --testTimeout=30000 --hookTimeout=30000
  unset YANSHI_TEST_ROOM_SOCKET
  export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True
  export AI_ADMIN_BROWSER=1 AI_ADMIN_CHROMIUM=/usr/bin/chromium AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python"
  node_modules/.bin/vitest run tests/ai-admin-browser.test.js --maxWorkers=1
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
.venv/bin/ruff check app/tests/sync_conflict_browser_check.py
.venv/bin/ruff format --check app/tests/sync_conflict_browser_check.py
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q app/tests/sync_conflict_browser_check.py --tb=short
# 仅设置隔离的 PostgreSQL 测试套接字后执行
test -n "$YANSHI_TEST_ROOM_SOCKET" && .venv/bin/python -m pytest -q app/tests/sync_conflict_browser_check.py --tb=short
```
