# FOCUS-01 专注循环与统计核验

2026-12-29，接续 [#305](https://github.com/2667598938/yanshi/pull/305)，交付 [#306](https://github.com/2667598938/yanshi/pull/306)。仓库 2667598938/yanshi，单执行者。QA-03、QA-06 为部分覆盖。

- main 规范 `89aee4c75d0fcfc61aec987359e27d28b3112d67`
- 代码父提交 `b53ff83e1185ef5732db25585a259addf4d2137e`
- 分支 `integration/focus-cycle-dec29`，代码候选 `afc95b78d7cc7c69aa2930b6ea176c3305373eca`
- 代码树 `d4fed676fa5f2e3cc4a288104ed2097400eb972f`，本地重算与远端一致，回读父子差异 9 个文件。

## 复现与修复

长休息原先只能按 5 分钟调整，降至下限 1 分钟后下一步只能到 6 分钟。新增微调保留快调和预设，沿用原设置存储及计时器。修改前设置专项 1 项失败，6 项通过。

在东京时区，设备的本地零点重复换算为北京时间，2024 年 2 月筛选变为 1 月 31 日到 2 月 28 日。月末或年末恰逢周一时，热力图可能漏掉最后一列。现在直接使用学习日与已有月末工具。默认日期跨天更新，选中历史日期时保留选择，切换周期重置单项高亮。空态和读屏标签按所选范围显示。

## 本地运行

- 在 web 下运行 `node_modules/.bin/vitest run tests/{p2-mistakes-stats,crud-w1,learning-cycle,focus-quick-start,focus-v3,focus-results,focus-paused-reload,focus-save-retry,focus-finish-recovery,timer-lease,timer-lost-ownership,task-focus-local-roundtrip,guest-timer-two-tabs,timer,stats-activity-share,stats-csv-classification,stats-heatmap-day-detail,stats-subject-share,stats-week-goal}.test.js --maxWorkers=2 --testTimeout=15000`，19 个文件，95 项通过。部分 DOM 用例记录本地 3000 端口无监听的连接告警，浏览器联调另接临时服务。
- `TZ=Asia/Tokyo node_modules/.bin/vitest run tests/{p2-mistakes-stats,learning-cycle}.test.js --maxWorkers=2`，修复前 3 项失败，修复后 18 项通过，已计入上述范围。生产构建 `npm run build` 成功。未重排统计页原有样式，整页 Prettier 检查仍提示历史格式差异。
- Chromium、本地 FastAPI、临时 SQLite 和合成账号，真实扣费关闭。没有真实资金、外部通知服务、生产变更。

| 清单 | 操作和结果 |
|---|---|
| T11、T65 | 320、390、1280 像素视口检查设置页无横向溢出。通过设置页保存并重载 5 分钟专注、1 分钟短休、2 分钟长休、每 2 轮长休。在临时 HTTPS 上断网并推进浏览器时钟，第一轮 60 秒短休，第二轮 120 秒长休，结束后再等 30 秒均待手动开始。离线统计为 10.0 分钟。两次自然完成各观察到一次获授权的浏览器 Notification 构造调用。 |
| T12 | 独立页面计时断网推进 180 秒，刷新前剩余 120 秒，重载后 115 秒，完成后再次刷新仍在短休，统计只计 5.0 分钟。 |
| T13 | 东京时区浏览器读回服务端 2 月 28 日、3 月 1 日、3 月 30 日、3 月 31 日和 4 月 1 日五条记录，分别为 40、20、5、10、15 分钟。选择 3 月 31 日，日、周、月、年分别显示 10、30、35、90 分钟，各分片数量和明细一致。选到 2023 年显示对应年份的空态。接口拒绝早于 2026 年的计时样本，跨年排除另由组件测试覆盖。 |
| T14 | 年度热力图点击四个日期核对时长、专注次数和明细。新建任务、完成、重开，分别刷新并读回同步接口，完成位依次为 1 和 0，只有一条任务。 |

## 剩余门禁

浏览器加速时钟没有覆盖物理设备锁屏、系统通知实际送达和跨午夜记录完整归属。父分支及此候选仍需集成 CI、准确 SHA 上的独立审计和发布验收。下一步核对房间与隐私，旧版默认完整共享步骤与已批准 SOC-D05 分开记录。
