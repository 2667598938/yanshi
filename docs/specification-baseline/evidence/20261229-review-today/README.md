# 复习队列分时与组合筛选复验

直父 857459e3e494ce71c49c2eea514648cd0e3f4560，代码 331c6ee63d3310ddeda81f371aeb9aa61954ed0c。

使用锁定依赖、临时账号和已迁移的 PostgreSQL 17.12 隔离测试库。为浏览器检查配置 YANSHI_TEST_ROOM_SOCKET 和 Chromium。浏览器只连接本机，不接入真实服务。

```bash
(cd web && npm run build && npm test -- --maxWorkers=3 --testTimeout=30000 --hookTimeout=30000)
(cd web && TZ=America/New_York node_modules/.bin/vitest run tests/mistake-review-subject-filter.test.js --maxWorkers=1)
cd server
COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium python -m pytest -q app/tests/mistake_review_browser_check.py --tb=short
```

- 直父不会区分现在到期和今日稍后，也不能选错因，新增的两种场景失败。修复后现在到期包含逾期，今日稍后不含下一天零点。按到期时间排序，科目、错因和搜索可以组合。按状态切换列表不会抹掉其他状态的数量。历史自定义错因按每道题保存的名称显示。
- 纽约时区 4 项测试通过，覆盖 2026 年 3 月和 11 月的两个夏令时切换日，包含跨午夜、未排期、无效阶段、已完成、动态到期及清除筛选。沿用当前客户端的本地时区和校准时钟，未增加跨设备档案时区配置。
- Chromium 手机宽度下，模拟时钟在次日上午断网收录，确认筛选稍后、现在、错因及横向宽度，在稍后列表打开的卡片进入到期时仍可作答。八轮和回退后检查 11 条记录及另一会话的完成状态，PostgreSQL 联调 1 项通过。独立审计、物理设备和实际等待时长另验。
- 构建与 Ruff 通过。最终候选全量前端 Node 5 项、Vitest 158 个文件 1070 项通过，另有 1 项管理员浏览器测试按环境开关跳过。原先失败的跨日时钟测试保持原断言并通过。管理员浏览器测试在上一批单独复跑通过，此次未重复运行该选测。
