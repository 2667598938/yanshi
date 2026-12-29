# 复习节点与离线回传复验

直父 #323 `0351b08a334880aba076381678dfbd6c09097095`，代码 `43d1969e88f98be65f87f71228b1224b123a1cd4`。

使用锁定依赖及隔离测试数据库。先构建前端，再在配置好项目测试模板的 PostgreSQL 17.12 环境中运行下列浏览器检查。YANSHI_TEST_ROOM_SOCKET 指向测试实例的私有 socket 目录。省略此变量会改用临时 SQLite。浏览器仅访问本机站点。

```bash
(cd web && npm run build && node_modules/.bin/vitest run tests/{mistake*,sync*,clock*,p2-*,backup,restore}.test.js --maxWorkers=2 --testTimeout=30000)
cd server
ruff check app/tests/mistake_review_browser_check.py
COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium python -m pytest -q app/tests/mistake_review_browser_check.py --tb=short
```

- 构建及 Ruff 通过，前端 18 文件 132 项通过。覆盖本机快慢钟、跨日、到期边界、同阶段重排、冲突、关闭详情及补传。修复前同阶段的旧窗口可误确认另一轮，重放已发出的建题请求后也可能长时间只看到建题版本。
- Chromium 与 PostgreSQL 浏览器检查 1 项通过。手机宽度断网建题，推进浏览器时钟验证 5 分钟、30 分钟、12 小时、1、2、4、7、15 天。首轮未记住仍等 5 分钟，第二轮未记住回退一轮。联网后检查服务器上唯一的题目、11 条历史的阶段与间隔及结果，另开桌面宽度独立会话确认周期完成、待复习为零。
- 这是加速时钟下的开发自测。未进行真实时长等待、真机后台唤醒、独立验收或生产验证。
