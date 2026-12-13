# 收藏墙与跨日计时

[开发导航](../README.md) · [分支和名片冲突](../verify-inventory.md#成就收藏墙增量) · [依赖审计](../dependency-audit-2026-12-13.md#收藏墙的依赖变化) · [#197 旧标签回放](../replay-197/README.md#升级时保留旧标签)

**接入 #237 和 #236 的计时改动时，先统一连续天数、打卡天数和明细的日期。** 2026-12-13 对照中，Git 能自动合并，两次专注却能出现“连续学习 2 天、明细只列 1 天”。第八、十段审阅分支分别与 #237 组合也有相同结果。以下为本地试合的前端数据测试，未改业务代码。

## 从哪一天算起

[FOCUS-D06](../../specification-baseline/spec/16-decision-log.md#L55) 和[学习日规则](../../specification-baseline/spec/26-r0-06-focus-domain.md#L29)区分有效时长和完成次数。时长按有效区间切分，一次番茄只计入完成日。历史数据保留旧口径。

- [#237 的计时器](https://github.com/2667598938/yanshi/blob/caa509e921e071d6bf28f5706c5544162b1552a2/web/src/stores/timer.js#L175-L185)按原始 `date` 算连续天数。[收藏墙](https://github.com/2667598938/yanshi/blob/caa509e921e071d6bf28f5706c5544162b1552a2/web/src/components/achievements/collection.js#L15-L37)取 `timer.streak` 当作连续天数，却用原始日期筛选记录。[打卡天数](https://github.com/2667598938/yanshi/blob/caa509e921e071d6bf28f5706c5544162b1552a2/web/src/components/achievements/collection.js#L78-L86)和[明细去重](https://github.com/2667598938/yanshi/blob/caa509e921e071d6bf28f5706c5544162b1552a2/web/src/components/achievements/collection.js#L118-L149)也用原始日期。
- [#236 仍写入开始日](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/stores/timer.js#L531-L544)，有完整规则和时间证据时，[今日番茄与连续天数](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/stores/timer.js#L165-L195)采用 [projectFocusDays 的完成日](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/utils/focusDays.js#L24-L96)。组合后，同一个贴纸的计数和明细按不同日期计算。

将今天固定为 12 月 13 日，时区为上海。每例只有两次完整的 25 分钟倒计时，无暂停、无冲突，累计 3,000 秒、2 颗番茄。跨午夜的一次从 12 日 23:50 到 13 日 00:15。只有两次记录，未触及明细最多五条的限制。

| 输入 | 按完成日应有的打卡天数 | 试合后连续天数 | 连续学习明细条数 | 打卡天数及其明细条数 |
| --- | ---: | ---: | ---: | ---: |
| 12 日中午和跨午夜的一次 | 2 | 2 | 1 | 1 天、1 条 |
| 跨午夜的一次和 13 日中午 | 1 | 1 | 1 | 2 天、2 条 |

对照组为两天各在中午完成一次，以及第一例去掉跨午夜记录的 `focusDay`。前者算两天，后者沿用开始日算一天。两组均通过。

## 复测命令

在整理分支根目录执行，先备齐四个可信提交。使用 Bash、支持 `git merge-tree --write-tree` 的 Git、Node.js 22.12 以上和本地 npm 缓存。[脚本](run.sh)将单个提交或两者试合的树解包到临时目录，复制[测试文件](attribution.js)，退出时清理。每条命令单独运行，后面三条在固定版本应各有两项断言失败。

```bash
probe=docs/development/replay-237/run.sh
wall=caa509e921e071d6bf28f5706c5544162b1552a2
bash "$probe" start "$wall"
bash "$probe" completion "$wall" 9a89aa829fca8bf29982ea04f6562b4abd1bd34e
bash "$probe" completion "$wall" c0bfff9c425a4fc28d894793a5123146b6ca59f6
bash "$probe" completion "$wall" 0fb4da41a97b8a457e907e0101f81b5b0265f262
```

默认用 `npm ci --offline --ignore-scripts`。也可以先将 `WEB_DEPS` 导出为本机已安装依赖的可信 web 目录绝对路径。实测用 Node.js 24.24.0、Vitest 4.1.12 和主线依赖副本。脚本核对锁文件后才复制依赖，仅容许缺少数据测试未引用的 `matter-js`。完整组件、动画和构建必须按 #237 的锁安装。

| 输入 | Git 树前缀 | 通过 / 失败 | 退出码 |
| --- | --- | --- | ---: |
| [#237 单独](https://github.com/2667598938/yanshi/commit/caa509e921e071d6bf28f5706c5544162b1552a2)，按开始日 | `a4d3533f` | 5 / 0 | 0 |
| #237 与 [#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | `8a169790` | 6 / 2 | 1 |
| #237 与[第八段](https://github.com/2667598938/yanshi/commit/c0bfff9c425a4fc28d894793a5123146b6ca59f6) | `7e10141e` | 6 / 2 | 1 |
| #237 与[第十段](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262) | `06122867` | 6 / 2 | 1 |

三次组合同时执行候选原有的[三项切日回归](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/tests/focus-day-projection.test.js)。失败应只在 `same start day` 和 `same completion day`，分别收到 `[1,1,1]` 和 `[1,2,2]`。缺少提交、合并冲突、安装失败或其他断言失败均需另查。

## 修复后如何验收

1. 将正式集成候选的完整提交号赋给 `candidate` 后用 `bash "$probe" completion "$candidate"` 复核，八项均应通过。连续天数、打卡、范围筛选和每日明细去重应共用完成日，保留原始日期与旧记录回退。明细仍要能辨认真实开始时间。不要把切日后的两段时长当成两次完成。
2. 四版均通过游客 → A → B → A → 游客的本地切换。用相同任务 ID、不同标题及独立计时 ID，核对当前库、收藏墙数据和空待同步队列。测试调用实际账号切换与 Pinia、Dexie 逻辑，使用 fake-indexeddb 和模拟同步、认证接口。游客态只检查数据，不推断游客可以访问个人名片。仍须在完整页面验证切换及服务端同步，保留 [#197 失败导入与旧页测试](../replay-197/README.md)。
3. 对照[详情页面](https://github.com/2667598938/yanshi/blob/caa509e921e071d6bf28f5706c5544162b1552a2/web/src/components/achievements/AchievementWall.vue#L180-L193)和统计页，用同一账号核对两组日期、明细、累计秒数与番茄数。单分支 CI 通过不覆盖这三种组合，独立审查另记。
