# OPS-06 离线启动、整站备份与隔离恢复

接续 [#304](https://github.com/2667598938/yanshi/pull/304)。规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码父提交 `09b28003ba14f2533a9d69da40d3dc2e09565802`，候选 `f29032335029114e738d7849249167785a547eaa`，候选树 `71678b03292c66ead58abb59c38a799d0da16f04`。GitHub 与本地逐文件重建的树相同，候选涉及 4 个文件。对应 T65、T68 及 QA-30 的部分容灾要求。

## T65 离线启动

- 使用临时 HTTPS 站点、FastAPI、SQLite、本地 Chromium，视口为 390 像素。第一次注册 Service Worker 时浏览器拒绝自签名证书，随后在临时测试进程中信任该环回测试证书。未改动系统证书库。启用原生 Service Worker 和 Cache Storage。
- 旧构建完成安装后可以离线创建任务，关闭所有标签，再断网打开任务页，仍显示一条。联网同步后在新标签直接打开 `/favicon.svg`，读取缓存中的 `/index.html` 得到 `image/svg+xml`，缺少应用根节点。再次断网打开任务页时是空白，40 秒未出现新建按钮。4 条新增回归分别复现图标、脚本、帖子详情和带查询参数的登录页直接覆盖首页。
- 新构建只在安装时写入静态资源清单。网络请求不会覆盖预缓存首页。版本计算包括首页内容，单独更新首页时可触发新安装。相同步骤复测，静态缓存有 418 个条目，无 API 或健康接口，查看图标后首页仍为 HTML。断网关闭所有页面并再次打开任务页成功，同名任务仍只有一条。
- 在 web 运行 `node_modules/.bin/vitest run tests/{offline-pages,tasks-offline-roundtrip,auth-restore,global-audit}.test.js --maxWorkers=2`，4 个文件 29 项通过。`npm run build` 及 `git diff --check` 通过。未验证操作系统实际通知、物理设备断电或公网证书。

## T68 恢复演练

仅使用临时目录、测试管理员、合成 SQLite 数据库和仓库内的测试图片。真实扣费关闭。独立进程设置 `DATABASE_URL`、`IMAGE_STORAGE=local`、`IMAGE_DIRECTORY` 与测试配置，执行迁移和种子初始化。

1. 在 server 目录执行 `python scripts/backup.py --output 临时备份目录 --verify-restore`。隔离恢复校验通过，随后运行 `python scripts/restore.py 备份包`，返回 verified 为真，restored 为假。
2. 增加 `--target 新目录` 后恢复成功。用相同目标再次恢复返回失败，提示禁止覆盖。校验本地图片逐字节一致。独立查询 `PRAGMA integrity_check` 返回 ok，`foreign_key_check` 为空，迁移版本为 `e75bac8149df`。
3. 将另一个本地 API 进程的目录指向恢复副本，使用独立环回端口，不启动后台维护任务。`GET /health/ready` 返回 200 和 ready，测试管理员登录成功。完成后停止该进程，释放临时目录。未切换生产数据库，未使用真实用户、七牛对象或生产密钥。

## 上一候选全量测试结论

在 #304 所对应的独立前端源码副本运行 `npm test -- --maxWorkers=3 --testTimeout=20000`。Node 5 项通过。Vitest 154 个文件 935 项通过，1 个文件内 1 项默认跳过。该用例在 #304 生产构建上使用 `AI_ADMIN_BROWSER=1` 及系统 Chromium，指定包含后端测试依赖和 Playwright 的 Python 环境，独立执行 `tests/ai-admin-browser.test.js`，1 项通过。覆盖 1280 和 390 像素的管理员工作流，使用本地模拟网关，不请求真实供应商。上次后端 1,012 项的编号核对结果见[社区与全量回归](../20261229-community-conflicts/README.md)。本轮专项与全量结果按版本分列，不累加。

## 下步

T11 验收要求设置 2 分钟长休息。现有设置界面从 15 分钟开始，每次只能加减 5 分钟，预设也没有 2 分钟，当前状态无法按清单完成配置。优先修复并验证两轮专注及统计。独立审计、真实设备和发布门禁保持待核对。
