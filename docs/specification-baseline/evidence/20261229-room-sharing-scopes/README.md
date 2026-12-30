# ROOM-03 房间分项授权与共学排行

2026-12-29 更新。[草稿 #309](https://github.com/2667598938/yanshi/pull/309) 以 [#308](https://github.com/2667598938/yanshi/pull/308) 为父分支。单执行者整改和回归已记录，独立审计待办，实际扣费关闭。未合并、部署或批准协议文案。

- 规范 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`，[SOC-D05](../../spec/44-r0-11-community-privacy.md) 和[共学归属](../../spec/43-r0-11-social-rooms.md)
- PR 父提交 `68bfa2f9e8b1f02c9179b01c3500b035f55c8ee0`，恢复点 `e67bac04b682f9d2cbb7ebe2261fcc53805717cc`
- 分支 `integration/room-sharing-scopes-dec29`，后端和首轮前端 `1c87f3949958b57c88a6b58a9ff42b7669a6ff47`，其后只改房间页和测试。最终代码 `b8f24602bab0462a2aa198e0d01f9d7b542b1e6d`，树 `db1c1a50ebb1677c80597d2b9566084cff8e4772`。独立 Git 副本回读一致。[任务状态检查](https://github.com/2667598938/yanshi/actions/runs/52410932148)成功，完整集成 CI 另验。

## 复现及修复结果

在恢复点上按反馈重建三个场景，另加过期旧页。原 4 项通过，新增 4 项失败。随后扩充为 10 项，覆盖以下结果。

| 场景 | 已核验结果 |
|---|---|
| 同账号切换设备又切回 | 手机和电脑接管时，失去主设备资格的旧心跳不能接续排行。手机在后台上报或静默两种情况均只计三段各 10 秒。原后台上报场景误计 40 秒。 |
| 两次心跳之间开关隐私 | 即使隐私期间没有心跳，进入隐私时也中断所有活跃设备的排行计时。原来计 40 秒，现在只计前后两段各 10 秒。 |
| 被移出后重新入房 | 退出或被移出时清除本房设备关联和状态。房外设备心跳不再恢复旧位置，旧版本返回 409，重新授权只计新入房的 10 秒。 |
| 过期的旧表单 | 过期后的可编辑版本变化。旧版本从 200 改为 409，刷新后仅能重新选择，不能默许旧字段。 |
| 跨日、跨周 | 北京时间周日 23:59:40 开始，连续 35 秒。周一日榜和周榜各 15 秒，累计榜 35 秒。 |
| 旧页面和后台 | 原切后台测试失败。切后台立即清除额外字段与排行，前台重新读取，旧响应不能回填。请求失败立即清理，网络挂起时按最早授权到期时间和 15 秒上限中较早者清理，扣除请求耗时。15 秒是当前三轮轮询的缓存上限，待复核。 |
| 告知与旧小组入口 | 修订仍要求默认分享历史、任务明细的旧断言及提示。旧入口只请求本人的学习档案，其他成员的全量、增量和个人游标均不开放。 |

## 运行记录

Python 3.12.14、Node 24.22.3、Chromium 156。合成账号，临时库，`COMMERCE_ONLINE_ENABLED=false`。以下最终检查均退出 0。[结果摘录及本机输出摘要](results.txt)。

- 在 server 执行 `.venv/bin/python -m pytest -q -n 3 app/tests/test_room*.py app/tests/test_{group_incremental,group_v1,current_workflows,migration_consistency,admin_overview_scope,self_audit}.py app/tests/test_student_workflows.py::test_pauses_excluded_from_room_display_and_background_keeps_co_study app/tests/test_beta_end_to_end.py::test_private_room_code_presence_privacy_and_global_timer app/tests/test_phase0.py::test_default_room_writes_cannot_rejoin_after_leaving --tb=short`，SQLite 89 项通过。变动的 8 个 Python 文件通过 Ruff 检查和格式检查。
- 在 server 激活虚拟环境后执行 `bash scripts/check_postgres_room_migration.sh --tb=short`。项目固定 PostgreSQL 17.12 镜像，禁用网络，使用 Unix 套接字。将先前报告的 106 条成员记录检查纳入自动回归并复跑通过。7 个合成房间从 `e75bac8149df` 升级至 `0be9d199cb37`，回退后再升级。逐条核对成员 ID、房间与账号。检查旧授权无版本、无额外字段、无期限，待审申请需重新同意。模拟新授权后回退，旧服务读到的共享确认全部关闭。
- 另在隔离 PostgreSQL 17.12 逐例创建独立 schema，临时 pytest 夹具仅替换测试应用数据库工厂并断言方言、版本与 schema。`test_room_scopes.py` 和 `test_room_device_presence_projection.py` 合计 15 项通过。与 SQLite 有重合，不累加。
- 在 web 执行 `node_modules/.bin/vitest run tests/{room-*,group-*,study-room-session,p4-study-together}.test.js --maxWorkers=2`，15 文件 71 项通过。`npm run build` 通过。启用本地模拟网关和 Chromium，`AI_ADMIN_BROWSER=1 AI_ADMIN_CHROMIUM=/usr/bin/chromium AI_ADMIN_PYTHON=/workspace/yanshi/server/.venv/bin/python npm test -- --maxWorkers=3`，Node 5 项、Vitest 155 文件 955 项通过。专项已含在全量内。全量日志有 localhost:3000 连接拒绝输出，构建有动态导入分块提示，Python 依赖有弃用提示。
- 仓库根目录 `python3 -m unittest discover -s tools -p 'test_codex_*.py'`，28 项通过。任务队列静态校验通过。

## 双端联调与剩余门禁

本地 FastAPI 和生产构建使用两个合成账号、两个私密房间、三个隔离的 Chromium 会话。390 像素视口选择本周、排行及 2026-02-01 至 02-07 的汇总，有效期三天。1280 像素视口经轮询看到 12 分钟，切到另一个房间看不到。清空天数仍可撤销，1024 像素旧窗口提交收到 409 并刷新为仅状态。再次授权，在合成库把期限缩短为 4 秒，另一端刷新后断网，历史和周时长按期消失。页面无横向溢出或未捕获脚本异常。

浏览器视口不能代替实体设备。长时间弱网、系统休眠和跨端位置接管仍待真机复核。旧清单 T69、T102 中默认读取他人档案的前提与 SOC-D05 冲突，未按原步骤签收。T103 只记录本次验证的撤销、后台与迟到响应。父分支和本候选仍需独立审计。

## 原始开发检查点

2026-12-29，单执行者保存检查点。依据 [SOC-D05](../../spec/44-r0-11-community-privacy.md) 和[共学归属](../../spec/43-r0-11-social-rooms.md)。代码为开发草稿，工程参数待复核。

- 仓库 2667598938/yanshi，规范 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`
- [#308](https://github.com/2667598938/yanshi/pull/308) 父提交 `68bfa2f9e8b1f02c9179b01c3500b035f55c8ee0`
- [#309](https://github.com/2667598938/yanshi/pull/309) 分支 `integration/room-sharing-scopes-dec29`，候选 `1c6e4b0163742cd4e1b7b44fab45c91ee7a36f29`，树 `cfc8dfdb939b78e9f86cb1810d7a028b0c8de6f4`。26 个文件的提交差异与分支已回读。

## 当前范围

- 旧同意不自动沿用，席位保留，重新确认后只开放最低状态。兼容的学习档案接口对其他成员返回空结果，不暴露个人同步游标。本人数据不受影响。
- 复用房间成员、心跳和已校验学习记录。当前科目、当前任务标题、精确计时、个人今日和本周时长、连续天数、指定日期汇总和排行分开选择。有效期按天设置，过期自动隐藏。仅授权本房，更新校验版本，退出重入不能重放旧授权。
- 排行只取连续共学心跳与有效学习事实的交集。休息、离房、失联期间不以个人历史补齐。未接入真实扣费，未合并、发布或批准用户协议。

## 已运行

- 临时 SQLite，合成账号，`COMMERCE_ONLINE_ENABLED=false .venv/bin/python -m pytest -q app/tests/test_room_scopes.py` 在原实现上 4 项失败，修改后 4 项通过。覆盖默认字段、跨房与到期、重新确认、版本过期、隐私模式、撤销和在房计时。Ruff 检查通过。
- 前端 `vitest run tests/{room-sharing-consent,room-create-confirm,room-presence-unknown,group-incremental,group-presence,room-lifecycle}.test.js --maxWorkers=2` 6 文件 33 项通过。`npm run build` 通过，存在动态导入分包警告。未据此判定新设置表单通过端到端验收。
