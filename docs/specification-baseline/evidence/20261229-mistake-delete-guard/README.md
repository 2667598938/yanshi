# 错题删除与跨窗口复习保护

[草稿 #336](https://github.com/2667598938/yanshi/pull/336) 接续 [#335](https://github.com/2667598938/yanshi/pull/335)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `fab866b5a067a417835853447b90289bb821ce91`，修复提交为 `72aa4f32008414d1eae96c47f9664d65c70be97f`。

## 复现与结果

在直父加入回归用例，原有删除失败重试通过，新增的编辑、复习、冲突和重复删除四项失败。旧详情删除会移除另一窗口的新数据，把未裁决冲突的本地记录改为空，或改写已经排队的删除。Chromium 中两个窗口同开第一轮错题，断网后一个完成复习，旧窗口点删除，原构建的详情消失。

现在对照打开的详情与 IndexedDB 当前行，在同一写事务中核对、删除和更新待发队列。内容或排期改变时刷新详情，核对后仍可主动删除。单纯更新同步版本号不影响正常操作。编辑时间单调递增，避免同一毫秒替换题图时误判。未改变复习推进、同步请求或数据表。

- 7 文件 95 项通过。包含同一毫秒更换等长题图、失败重试和多窗口覆盖回归。等长图片用例使用 Node 的原生 Blob，避免模拟 DOM 的 Blob 被测试库克隆成普通对象。
- 同源 Chromium 双窗口在 SQLite、PostgreSQL 各通过 1 项。断网复习后旧窗口的删除操作显示第二轮，恢复联网后核对服务端仍保留原题，历史恰好 1 条。
- 构建、下方格式检查和 Ruff 通过。浏览器使用合成账号、临时本机站点，关闭服务工作线程。未覆盖跨物理设备并发和真机休眠。

## 复验命令

使用 Node 24、Python 3.12 和 Chromium 156。服务端使用虚拟环境，PostgreSQL 测试模板迁移至 `d2b619a4ef83`，`YANSHI_TEST_ROOM_SOCKET` 指向隔离实例。

```bash
(
  cd web
  npm run build
  node_modules/.bin/prettier --check src/stores/mistakes.js tests/mistake-delete-retry.test.js tests/sync.test.js
  node_modules/.bin/vitest run tests/mistake-delete-retry.test.js tests/sync.test.js tests/mistakes.test.js tests/mistake-edit.test.js tests/mistake-review-*.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
ruff check app/tests/mistake_review_browser_check.py
ruff format --check app/tests/mistake_review_browser_check.py
case_id=app/tests/mistake_review_browser_check.py::test_stale_tab_cannot_delete_new_review
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q "$case_id" --tb=short
python -m pytest -q "$case_id" --tb=short
```
