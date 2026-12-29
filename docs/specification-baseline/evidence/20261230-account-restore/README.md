# #354 启动恢复中断与双账号同步复验

代码父提交为 [#393](https://github.com/2667598938/yanshi/commit/2e5dc04a77b49b9dc2267bd0a7ff6cd95b2ee9ab)，规范取自 [main](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)。本次为开发自测，仅使用隔离账号和合成学习任务。未接触线上用户数据。候选的独立审查、实际主线和真机复验均保留。

## 验收范围

手动登录、启动恢复和离线缓存进入同一套同步检查。恢复时如果本机无法保存会话，应用清理未完成的登录状态，停在「重新确认登录状态」。临时断网仍保留本人的缓存。每次恢复都等待本机账号库和学习数据载入完成，已打开的同账号数据库也需要完成这一步。较早会话的迟到结果不能替当前会话解除等待。

| 检查 | 实际观察 |
| --- | --- |
| 父版本启动回放 | 4 项定向失败，另有 29 项通过。缓存中断后仍然进入数据载入，读取完成前可能开始同步。单独的浏览器回放也未在预期环节停下。此观察不证明发生过线上串号。 |
| 断网、拒绝、重试与迟到响应 | 本人离线缓存可用，缓存写入失败后必须重试，原账号待发记录完整。自动与手动同步在载入期间均未发起。旧读取不能提前开放新会话。 |
| 浏览器中断与重开 | 两个合成账号在同一 Chromium 环境分别离线完成各自的任务。连续三次中断时逐次回读两份本机任务和待发记录，内容不变，页面不显示学习内容，未发出同步请求。 |
| 先恢复甲，再恢复乙 | 甲完成恢复后，服务端只有甲的任务变为已完成，修订号从 1 到 2。乙仍为 1，待发记录不变。切换到乙后，乙的任务也变为已完成，修订号为 2。两份任务各提交一次，各自待发记录清空。 |
| 双窗口交叉回归 | 在另一窗口解决冲突后，原窗口可继续编辑并回读新的服务端版本。 |

## 复验命令

从仓库根目录运行。按锁文件安装前后端依赖、Playwright、Chromium。隔离 PostgreSQL 脚本另需 Docker。测试使用本机 HTTP、浏览器原生 IndexedDB 和服务端 API 交叉回读，不向外部服务请求数据。

```bash
(cd web && npx --no-install vitest run tests/auth-switch.test.js tests/startup-entry.test.js --maxWorkers=2)
(cd web && npm run build)
export MISTAKE_CHROMIUM="$(command -v chromium)"
export ROOM_CHROMIUM="$MISTAKE_CHROMIUM"
(cd server && python -m pytest -q -vv --tb=short app/tests/account_restore_browser_check.py)
bash server/scripts/check_postgres_room_migration.sh --browser \
  app/tests/sync_conflict_browser_check.py \
  -k 'test_account_retry_preserves_both_queues or test_resolving_elsewhere_allows_next_task_edit' \
  -vv --tb=short
```

## 本地结果与日志摘要

环境为 Chromium 156、Node 24.22.3、Python 3.12.14。定向验证后补入断网及同账号迟到读取两项。各次样本有交集，未将用例数叠加。

| 检查 | 结果 | 输出 SHA-256 |
| --- | --- | --- |
| 父版本定向 | 4 失败，29 通过，退出 1 | `f840d8ad2569db357dc8e2346288e16b8089afe3571b78dc565b12447c120b57` |
| 父版本 SQLite 浏览器 | 1 失败，退出 1 | `ee1db3e75d1ac5215dc6ad4f0e7fd31027096de7cc2973f63c00fa10b17ff522` |
| 修复后定向 | 33 通过，退出 0 | `77e7b41fc21b6e157def7c9b933f80431bf492f5fb6737bda776adbbfdf24008` |
| 扩展账号及同步回归 | 11 文件 251 通过，退出 0 | `03af52407df3a19f9a4949f0df7d5154736b69a8fb3e5496054ec384dcb105ef` |
| 修复后 SQLite 浏览器 | 1 通过，退出 0 | `66ee2e3e1b1ffd3d7fd0323d6cf6d84de1e562dfc092cdc16c88ad21322cc80d` |
| 隔离 PostgreSQL 浏览器 | 2 通过，40 项未选择，退出 0 | `88e4d9a2532d81b2aada127eda9036ebb76fd317fde24442696c5d61a103be2d` |
| 生产前端构建 | 通过，退出 0 | `de6ab63faf825a636a56c9300e1dcc7d22b5832f482d690821965a18fe097bc5` |
