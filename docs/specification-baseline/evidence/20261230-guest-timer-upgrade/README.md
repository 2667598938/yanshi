# #197 游客计时升级与本机存储复验

本次用同源的隔离 Chromium 156 页面，加载各自版本的 Pinia 计时器和 Dexie 模块。浏览器直接使用 Web Locks、localStorage 和 IndexedDB。仅测试合成数据，页面无外网请求，未增加公开游客计时入口。账号切换使用本地数据层，未调用登录或同步服务。此处是开发自测，仍待独立审查和主线核对。

- 规范基线为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码父提交为 [#392](https://github.com/2667598938/yanshi/commit/c7372b0a2a6763ab9f6e6dd0132f9f71bc5f19fa)。
- 升级前的页面取自工单指定的[第七段](https://github.com/2667598938/yanshi/commit/bf11453b745250df9af8fd2da0fd942212fa503d)，旧版和候选分别安装各自的前端锁文件。Node 24.22.3，Python 3.12.14。
- 新增测试先在父版本得到 2 项失败。兼容键写入失败时，启动返回失败，主记录已经写入。兼容键清理失败时，已结算的计时仍在等待保存。父版在 Chromium 实际配额耗尽时也复现了第一项。

## 可复验的边界

| 场景 | 核对方式 |
| --- | --- |
| 同版和升级前已打开的旧页 | 保留第一页，用第二页接管、结算第一轮并开始第二轮。关掉第二页，第一页依次分案执行暂停、恢复、保存和结束。旧版前三种操作确实把旧键写回第一轮。关闭旧页再打开候选，第二轮 ID 和兼容键一致，第一轮在游客库只有一条，待同步队列为空。 |
| 配额只够一份计时 | 按首轮计时长度预留空间，填充隔离浏览器的 localStorage，直到写入兼容副本真实触发 `QuotaExceededError`。主记录成功后仍能开始和暂停。释放空间重开，核对第二轮 ID、暂停状态和兼容键，再结算。两轮各有一条，待同步队列为空。 |
| 迁移写入中断 | 以 900 秒旧记录分别触发两版的原生 IndexedDB 事务中止，记录实际中止次数。候选回滚后没有收据或完成标记。连续两次重开只恢复一条。健康导入、成功后主动删除另做对照。 |
| 旧版误标完成 | 旧版中止与旧版导入后删除的可见状态相同，都有完成标记、有本地原文、没有收据或计时。两次重开均保留原文，保持零条。不能仅凭旧标记推断用户意愿，也不能靠清除标记强制重导。 |
| 账号隔离 | 每组迁移实验后切换到两个本机账号，再回到游客库。两个账号的计时、迁移收据和待同步队列保持为空，游客记录与切换前相同。 |

仅兼容副本失败时可稍后修复。游客主记录和本人账号记录写入失败时仍上报错误。

## 重放

准备服务端锁定依赖及 Playwright，安装 Chromium，在当前和旧版的 `web` 下分别执行 `npm ci`。从候选仓库根目录运行下列命令。将 `GUEST_PREVIOUS_WEB` 指向上述固定旧版的本机可信目录。构建测试模块时不写入产品构建目录。

```bash
(cd web && npx --no-install vitest run tests/guest-timer-two-tabs.test.js tests/legacy-guest-migration.test.js)
export ROOM_CHROMIUM="$(command -v chromium)"
export GUEST_PREVIOUS_WEB=/path/to/bf11453b/web
(cd server && python -m pytest -q app/tests/guest_timer_browser_check.py -vv --tb=short)
```

单独运行隔离浏览器脚本时，未设置 `GUEST_PREVIOUS_WEB` 仅执行当前版本的 8 项。按上文设置旧版目录后会额外执行 7 项。可用以下命令单独选择这组检查。该命令会准备临时 PostgreSQL，游客数据始终保存在浏览器本机。

```bash
bash server/scripts/check_postgres_room_migration.sh --browser -k guest_timer_browser_check -vv --tb=short
```

## 默认集成的混版检查

[#397 的集成日志](https://github.com/2667598938/yanshi/actions/runs/52602370571)只包含当前版 8 项。以 [#399](https://github.com/2667598938/yanshi/commit/263b863391c9dfe0f57a3c956770ac3188bcf710) 为父提交的补丁在隔离浏览器作业中检出固定旧版 `bf11453b745250df9af8fd2da0fd942212fa503d` 的 `web` 目录，使用该版本的锁文件独立安装依赖，并只为浏览器测试设置旧版路径。候选前端构建仍使用当前锁文件。

检查 `postgres-integration` 产物的 `browser.xml`。暂停、恢复、保存、结束和迁移中断、主动删除、迁移成功七个场景须分别包含 `current` 和 `previous`，再加一项兼容副本写入中断。缺少任一场景、跳过或执行失败都会阻断集成。

本地回放核对了旧版前端树 `d6416e2518b18eb40ff138b4559477cbdb7b7082`。隔离 Chromium 15 项通过，JUnit SHA-256 为 `20b481c348cd0762de266faa16fb91532186b30e629a4427406ec4a130ed18e3`。将原 8 项名称重建为报告、逐一用重复用例替换旧版场景，以及注入跳过、失败和错误，检查均拒绝。正式 CI 需按候选提交另行回读。

## #393 本地结果

| 本地检查 | 结果 | 输出 SHA-256 |
| --- | --- | --- |
| 父版定向测试 | 2 失败、17 通过，退出 1 | `312f9cadd16e64bc8e621be676f3db3af3066c6475b712ffc3495e2ceb862b84` |
| 修复后定向测试 | 19 通过，退出 0 | `9ee58d7b16afd4b5e9f0f3e71e9338e016c93d1ef208745c65b2c04818cc4f94` |
| 隔离浏览器脚本，含旧版 | 15 通过，另有 28 项不在本次筛选内，退出 0 | `6d9dfc7fe754cc3c9459cf47475e6341ac61d5f5c17772ecf3805135dacc4387` |
| 前端全量，2 个工作进程 | Node 5 通过，Vitest 1442 通过，管理员浏览器默认跳过 1 项，退出 0 | `16fce9131157c13eea89b48344925ac3f826cfc30fdbce439dfe88562863e64b` |

早期回放脚本缺少 UTF-8 声明，浏览器未能加载测试模块。补充编码并核对页面加载异常后重新运行，上表为修正后的浏览器结果。日志摘要对应本机本轮输出，重跑的耗时与目录可能变化。
