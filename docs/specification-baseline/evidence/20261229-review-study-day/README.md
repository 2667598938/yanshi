# REV-T36、REV-T37 跨设备复习时间核对

关联 [#331](https://github.com/2667598938/yanshi/issues/331)，接续 [#330](https://github.com/2667598938/yanshi/pull/330)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `498f7aabd2b8b4d27388ae4e3edcb5900dba08c9`，代码候选为 `e1e125ded217474aafdf924d719fce06bd1f1c35`。

## 用户看到的变化

[现行学习日期](../../../../README.md)和复习历史均按北京时间（UTC+8）归日。当前账户资料没有可配置的 IANA 时区。本次仅让错题本的筛选、下一次提醒、卡片、详情与这一规则一致。[档案时区、可选日界线](../../spec/26-r0-06-focus-domain.md)仍需另行核定。未改 UTC 到期时间、间隔、历史、旧版日期迁移、数据结构或其他模块的时间显示。

同一合成账号上传 4 道题，到期时间分别为 2026-12-29 的 14、15、16、17 时 UTC。同步服务时钟固定在当日 14:00 UTC，两端分别使用 390 和 1280 像素宽度。

| 检查 | 上海窗口 | 纽约窗口 |
|---|---|---|
| 直父版本的今天稍后 | 1 道，下一次 23:00 | 3 道，下一次 10:00 |
| 修复后北京时间 22:00 | 待复习 1 道，稍后 1 道，下一次 23:00 | 同左 |
| 跨过北京时间零点 | 待复习 3 道，稍后 1 道，下一次 01:00 | 离线切换至奥克兰时区后同左 |

17:00 UTC 到期的题显示为次日 01:00。断网后关闭纽约标签页，阻断网络请求，重开页面并核对 Service Worker 响应、离线状态、列表和详情。在打开的页面切换时区并触发焦点刷新，再推进两小时。使用 Chromium 时区模拟和加速时钟，物理设备、真实等待及独立审计另验。

## 复验方法

在仓库根目录用锁定依赖构建。后端使用 Python 3.12、Playwright、Chromium 156 和本机测试站点，合成数据不发往外部服务。默认临时 SQLite，PostgreSQL 使用项目隔离的 17.12 迁移模板，版本 `d2b619a4ef83`。

```bash
(cd web && npm ci --no-audit --no-fund && npm run build)
(cd web && npm test -- --maxWorkers=3 --testTimeout=30000 --hookTimeout=30000)
for zone in America/New_York Asia/Shanghai Pacific/Auckland; do
  (cd web && TZ="$zone" node_modules/.bin/vitest run tests/mistake-review-subject-filter.test.js --maxWorkers=1)
done
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
(cd web && AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" AI_ADMIN_CHROMIUM="$MISTAKE_CHROMIUM" node_modules/.bin/vitest run tests/ai-admin-browser.test.js --maxWorkers=1)
cd server
.venv/bin/ruff check app/tests/mistake_review_browser_check.py
.venv/bin/ruff format --check app/tests/mistake_review_browser_check.py
.venv/bin/python -m pytest -q app/tests/mistake_review_browser_check.py --tb=short
```

- 构建和 Ruff 通过。Node 5 项通过，Vitest 1,073 项通过，默认跳过 1 项。全量运行有测试环境本机端口连接提示。跳过的管理端用例在模拟网关上单独运行，1280 和 390 像素两种宽度均通过。
- 三个设备时区各 7 项通过，按同一组用例计数。覆盖纽约春季跳时、秋季重复小时、零点前一毫秒、整点到期、筛选、历史和同步队列不变。直父在纽约时区的两项跨日对照均失败。
- SQLite 与迁移后的 PostgreSQL 17.12 各 2 项通过，含原八轮前进、回退、重连后 11 条历史以及新增的跨端复验。PostgreSQL 运行前将 `YANSHI_TEST_ROOM_SOCKET` 设置为隔离实例的私有套接字目录。FastAPI 有遥测依赖弃用提示。
- 复验期间修正了测试中重复设置 Chromium 时区以及离线响应来源校验不充分的问题。最终用同一调试会话切换时区，并核对离线导航响应确由 Service Worker 提供。
