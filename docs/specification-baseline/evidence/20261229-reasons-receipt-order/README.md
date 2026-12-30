# T17 多窗口错因删除与迟到回执

关联 [#322](https://github.com/2667598938/yanshi/issues/322)，接续 [#325](https://github.com/2667598938/yanshi/pull/325) 和台账草稿 [#333](https://github.com/2667598938/yanshi/pull/333)。本次[草稿 #334](https://github.com/2667598938/yanshi/pull/334) 基于规范 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `39ced9d71c29af0840beae8ac9e711444e2299c1`，修复提交为 `144c67ac1231a2ad70512ad068890276eb25db1a`。

## 复现与修复

| 同账号操作 | 直父表现 | 修复后 |
|---|---|---|
| 暂扣新增成功回执，另一窗读取并删除该项，断网后释放回执 | 删除的“单位换算”重新进入缓存 | 缓存保持为空，离线编辑页没有旧名称 |
| 暂扣删除成功回执，另一窗读到编号相同、名称不同的新错因，断网后释放回执 | 新名称“量纲分析”丢失 | 新名称保留 |
| Chromium 在线截留一次已提交的新增，另开管理页读取并删除“临时错因”，再释放回执 | 管理页从两项回到三项，出现“临时错因” | 两个管理页和接口保持两项，断网后可选原有两项 |

在直父代码上只加入前两个回归用例，专项测试 13 项通过、2 项失败。新增浏览器场景在直父构建上断言失败。修复后，列表刷新和删除回执均在同一账号的 IndexedDB 写事务中登记消失的编号及版本，最多保留 30 条，不保留已删名称。写请求以发出时的版本为准。若同一编号已被删除、被不同名称替代或回执早于保留范围，客户端保留已有列表并在联网时重读。其他编号的并发新增、后续合法复用和历史题目原标签均有回归覆盖。

## 复验方法

使用合成账号、同源浏览器上下文、临时 SQLite 和隔离 PostgreSQL 17.12。PostgreSQL 测试模板迁移至 `d2b619a4ef83`。已按锁文件安装依赖，Node 24.22.3、Python 3.12.14、Chromium 156。下方 Python 命令在服务端虚拟环境内执行，`YANSHI_TEST_ROOM_SOCKET` 指向隔离测试实例。

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/composables/useMistakeReasons.js tests/mistake-reasons.test.js
  node_modules/.bin/vitest run tests/mistake-reasons.test.js --maxWorkers=1
  npm test -- --maxWorkers=3 --testTimeout=30000 --hookTimeout=30000
  COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True AI_ADMIN_BROWSER=1 AI_ADMIN_CHROMIUM=/usr/bin/chromium AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" node_modules/.bin/vitest run tests/ai-admin-browser.test.js --maxWorkers=1
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
ruff check app/tests/mistake_reasons_browser_check.py
ruff format --check app/tests/mistake_reasons_browser_check.py
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q app/tests/mistake_reasons_browser_check.py --tb=short
python -m pytest -q app/tests/mistake_reasons_browser_check.py --tb=short
# 以下两组回归在直父执行
cases=(app/tests/test_attachment_recovery.py app/tests/test_attachment.py app/tests/test_security_review_20261030.py::test_repeated_upload_delete_cannot_bypass_physical_disk_quota app/tests/test_mistake_reasons.py app/tests/test_account_ai.py::test_error_type_crud)
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q "${cases[@]}" --tb=short
python -m pytest -q "${cases[@]}" --tb=short
```

- 构建、Prettier 和 Ruff 通过。错因专项 17 项通过。常规全量测试中 Node 通过 5 项，Vitest 通过 1077 项，默认跳过 1 项后台浏览器测试。另行开启该项，1280 和 390 像素下的合成后台流程均通过。专项包含在全量测试内。
- Chromium 在两个数据库上各通过 1 项。浏览器测试保留原先的逆序新增、改名与新增交错、离线保存、恢复网络及旧题原标签断言。另测完整列表发现删除、删除记录截断和重新联网校准。
- 在直父上另行回归附件中断恢复、附件接口、物理配额及错因接口，SQLite 和 PostgreSQL 各通过 20 项。本次未改后端业务代码。
- 范围限同一浏览器的同源窗口。离线由 Playwright 模拟，服务工作线程已禁用。未覆盖跨物理设备同时写入、系统级断网、独立审计、项目集成 CI 或生产验收。
