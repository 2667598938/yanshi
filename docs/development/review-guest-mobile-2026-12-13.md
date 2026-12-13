# 审阅链第九、十段

[开发导航](README.md) · [前五段](review-2026-12-13.md) · [第六至八段](review-followup-2026-12-13.md) · [逐文件清单](review-guest-mobile-2026-12-13.csv)

**接手 [#197](https://github.com/2667598938/yanshi/issues/197) 时把两类用户分开。** 首次导入在第九段及之后中止，重开能补回一条记录。第八段已写入错误完成标记的历史样本，升级后仍无记录。不能按完成标记判断用户是否曾主动删除或认领，也不能直接清除标记或批量补传。

## 接入顺序

2026-12-13 取样时共 216 个分支、29 个开放 PR、9 个开放 Issue。下列两个尖端均未查到对应的开放 PR 或 Actions 运行。接手前先[刷新远端](verify-inventory.md#当前分支和开放-pr)。

| 顺序与固定提交 | 相对上一段的改动 | 人工复核重点 |
| --- | --- | --- |
| 9　[review/yanshi-guest-migration-20261212](https://github.com/2667598938/yanshi/commit/4b9cb1d56879118e3831b8e754716f356a27a7b2) | 在[第八段](https://github.com/2667598938/yanshi/commit/c0bfff9c425a4fc28d894793a5123146b6ca59f6)上改动 3 个文件 | [游客导入](https://github.com/2667598938/yanshi/blob/4b9cb1d56879118e3831b8e754716f356a27a7b2/web/src/db/index.js#L185-L261)和对应测试可配合第八段的计时保护评估。另有一项钱包测试查询调整，单独审阅。 |
| 10　[review/yanshi-mobile-fit-20261212](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262) | 在第九段上改动 4 个文件 | 复盘导航与 #230 冲突，帮助中心与 #230 和 #236 均冲突，搜索状态测试与 #236 冲突。只需窄屏修复时对照第九至十段的差量。 |

两段完整版本与 #230、#231、#232、[#235 第十一批](https://github.com/2667598938/yanshi/commit/74c8b99872217d71523c4276ac10c1b25856ee64)、#236 分别有 **109、4、7、1、85** 个冲突路径，集合与第八段相同。第十段虽未增加冲突数，仍修改了三处既有冲突文件。#235 仅根目录 README 冲突。[表中](review-guest-mobile-2026-12-13.csv) `*_change` 是本段改动，`*_conflicts` 是完整版本的冲突 PR。7 个改动路径和 160 个仅冲突路径合计 167 个。

与整理分支接续时先[对照两版根说明](readme-conflict-2026-12-13.md)，再核对[跟随改名的手册和新增页面](readme-conflict-2026-12-13.md#检查自动合并后的文档)。

按[取回分支的方法](review-2026-12-13.md#查找逐文件差异)补齐固定提交。在整理分支运行 `python tools/check_inventory.py reviews`，依次校验三张表、十段祖先关系和 50 组试合。显示零差异表示记录与 Git 吻合。两段均未更改第八段的服务端业务代码、正式迁移或依赖锁。[旧券问题与三头迁移](review-followup-2026-12-13.md#迁移与恢复)仍按原证据跟进。

## 准备临时副本

从整理仓库根目录用 Bash 运行。仅对已核实的固定提交执行。使用 Node 24、Python 3.12、Playwright 1.62 和 Chromium 158。本次复用了锁文件一致的已安装依赖和本地 Chromium。下列命令提供全新安装方式。若已有浏览器，可跳过安装并在各回放命令后追加 `--chromium /浏览器可执行文件的绝对路径`。

```bash
work=$(mktemp -d)
py="$work/venv/bin/python"
(
  set -eo pipefail
  python3.12 -m venv "$work/venv"
  "$py" -m pip install playwright==1.62.0
  "$py" -m playwright install chromium
  for ref in c0bfff9c425a4fc28d894793a5123146b6ca59f6 4b9cb1d56879118e3831b8e754716f356a27a7b2 0fb4da41a97b8a457e907e0101f81b5b0265f262; do
    dest="$work/${ref:0:7}"
    mkdir "$dest"
    git archive "$ref" web | tar -x -C "$dest"
    cp -R docs/development/{replay-197,replay-mobile} "$dest/web/"
    (cd "$dest/web" && npm ci)
  done
)
old="$work/c0bfff9/web"
guest="$work/4b9cb1d/web"
mobile="$work/0fb4da4/web"
```

## 游客跨版本回放

在同一终端运行。两个目录依次为首次打开的旧版与升级后的目标版本。[跨版本脚本](replay-197/upgrade.py)沿用[原生事务中止探针](replay-197/entry.js)。每组独立浏览器上下文，组内三次开页保留同源存储，仅首次放入合成的 900 秒记录。页面和脚本由本地拦截返回，其他请求被阻止。

```bash
"$py" docs/development/replay-197/upgrade.py "$old" "$guest"
"$py" docs/development/replay-197/upgrade.py "$old" "$mobile"
(cd "$mobile" && "$py" replay-197/run.py)
```

| 场景 | 首开、重开两次的记录数 | 完成标记与本机收据 |
| --- | --- | --- |
| old-abort　旧版首次写入中止，再升级 | 0、0、0 | 三次标记均为 1，无收据，源数据保留 |
| old-ok　旧版正常写入，再升级 | 1、1、1 | 三次标记均为 1，无收据，无重复 |
| new-abort　全程使用目标版本，首次写入中止 | 0、1、1 | 首次均未写入，重开后标记为 1，收据含 s900 |
| lost-flag　全程使用目标版本，正常导入后模拟标记丢失 | 1、1、1 | 只移除测试上下文内的完成标记，原收据一直存在，重开后补回标记 |

两次跨版本对照均吻合，所有场景源记录完整、游客身份不变、待同步队列为零。脚本退出 0 表示重现了上表，包含历史缺口。退出 3 时按输出逐项复核，行为改善也会产生差异。将新旧目录反过来作为反例，四项均出现差异。注入次数不符、版本包相同或浏览器异常时不能判为复现。

[单版本九项回放](replay-197/README.md#复测命令)在第九段和第十段均全部通过，退出 0。它只覆盖该版本首次打开时的行为。后续[完整构建回放](replay-197/README.md#公开入口与重试)补测了登录页进入游客任务时的再次初始化，并发现[桌面标题零宽](replay-197/README.md#游客任务桌面布局)。历史记录的处置策略和上线验收仍需单独确认。

## 窄屏对照

```bash
(cd "$mobile" && ./node_modules/.bin/vitest run --maxWorkers=3 tests/{legacy-guest-migration,focus-paused-reload,focus-save-retry,timer-active-fence,guest-timer-two-tabs,timer-lease,timer-lost-ownership,timer,help-search-state,responsive-shell}.test.js)
(cd "$guest" && "$py" replay-mobile/run.py --observe)
(cd "$mobile" && "$py" replay-mobile/run.py)
```

第十段 10 个文件共 47 项通过。[组件入口](replay-mobile/entry.js)挂载真实 WorkspaceSection、HelpCenterView、内存路由及候选全局样式。[构建脚本](replay-mobile/build.mjs)使用空帮助数据和空图片组件。[Chromium 检查](replay-mobile/run.py)在搜索框输入“会员”，再核对可见示例与输入框的关联、标签排列和横向溢出。两版在 375 像素均可按顺序遍历六个标签，点击第三项后当前页为“错题本”。

| 视口宽度（CSS 像素） | 第九段 | 第十段 |
| --- | --- | --- |
| 247 | 一排，六个标签文字均换行 | 三排，每排两项 |
| 248、320、375 | 一排，六个标签文字均换行 | 两排，每排三项 |
| 430 | 一排，五个标签文字换行 | 两排，每排三项 |
| 685 | 一排，文字不换行 | 两排，每排三项 |
| 686、1024 | 一排，文字不换行 | 一排，文字不换行 |

第十段八种宽度均无标签文字换行或横向溢出，输入后示例仍可读。第九段仅有占位文字，输入后示例不可读。`--observe` 只报告相对第十段的布局差异，正常检查有差异时退出 3。实际断点由容器内容宽度 216、630 像素决定。全站外壳、设备字体和缩放可能改变结果，仍需在最终页面验收。
