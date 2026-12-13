# 游客计时与旧记录回放

[开发顺序](../next.md) · [问题 #197](https://github.com/2667598938/yanshi/issues/197) · [首次复测](../regression-2026-12-12.md#仍能复现的游客问题) · [原双标签证据](../../specification-baseline/evidence/20261208-guest-timer-two-tabs/README.md)

**计时升级先跑[保留旧标签的回放](#升级时保留旧标签)。** 两个标签都更新后通过，不能说明升级前仍打开的页也安全。

完整构建另见[公开入口与重试](#公开入口与重试)和[游客任务桌面布局](#游客任务桌面布局)。

**[第九、十段](../review-guest-mobile-2026-12-13.md#游客跨版本回放)均通过单版本九项回放。** 旧版已错误写入完成标记时，升级后不会自动补回记录。请同时运行跨版本对照。

[第八段 c0bfff9c](../review-followup-2026-12-13.md#第八段复测)已通过全部七项计时场景和正常导入，仅首次导入中止后的重试失败。以下保留修复前的对照。

**2026-12-13，三个版本各有 5 项通过、4 项失败。** 旧标签的暂停、恢复和直接保存都会覆盖新计时。旧记录首次导入中止后，重开两次仍有遗漏。并发开始和旧标签结束均能正确处理，修复时请保留这两项行为。

## 复测命令

从整理分支根目录用 Bash 执行。下面只把目标提交的 `web/` 解包到临时目录。先核对要执行的提交，确保本地具有对应 Git 对象。一次准备环境后，可依次回放不同提交。已有 Chromium 时可跳过浏览器安装，在最后一行 `run.py` 后追加 `--chromium /浏览器可执行文件的绝对路径`。

```bash
work=$(mktemp -d)
python3.12 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install playwright==1.62.0
"$work/venv/bin/python" -m playwright install chromium
git fetch --no-tags origin main feat/unbound-full-design fix/local-candidate-recovery

replay_guest() (
  set -eo pipefail
  ref=$(git rev-parse --verify --end-of-options "$1^{commit}")
  echo "$ref"
  dest=$(mktemp -d "$work/replay.XXXXXXXX")
  git archive "$ref" web | tar -x -C "$dest"
  cp -R docs/development/replay-197 "$dest/web/"
  cd "$dest/web"
  npm ci
  ./node_modules/.bin/vitest run --maxWorkers=3 tests/guest-timer-two-tabs.test.js tests/timer-lease.test.js tests/timer-lost-ownership.test.js tests/timer.test.js
  "$work/venv/bin/python" replay-197/run.py
)
replay_guest 89aee4c75d0fcfc61aec987359e27d28b3112d67
```

在同一终端用 `replay_guest` 加下表中的完整提交号检查另一版。修复后换成正式修复提交。建议保留命令输出和退出码。临时副本和虚拟环境保留在 `$work`。

| 目标 | 提交号 | 原有四个 Vitest 文件 | 新增 Chromium 用例 |
| --- | --- | --- | --- |
| [主线](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) | `89aee4c75d0fcfc61aec987359e27d28b3112d67` | 16 通过 | 5 通过，4 失败 |
| [#230](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb) | `82329decb6ee7ae238042fa256ab4f87926cc8eb` | 16 通过 | 5 通过，4 失败 |
| [#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | `9a89aa829fca8bf29982ea04f6562b4abd1bd34e` | 18 通过 | 5 通过，4 失败 |

实测使用 Node 24.24.0、Vite 8.4.2、Python 3.12.16、Playwright 1.62.0 和 Chromium 158.0.8127.0。三个前端锁文件相同，本次复用了对应的已安装依赖和本机 Chromium。不同版本的 Vitest 用例集有差异。

[构建脚本](build.mjs)把[应用入口探针](entry.js)与目标版本的 Pinia、计时 store 和数据库模块打包到内存。[浏览器脚本](run.py)使用独立上下文和同源标签，拦截页面和脚本请求并直接返回内容，其他请求被阻止。无需启动 API 或 Vite 服务。使用浏览器原生 Web Locks、localStorage 和 IndexedDB。本次覆盖本地状态逻辑，未验证公开游客路由或已登录账号的服务端行为。

## 升级时保留旧标签

[独立复验](https://github.com/2667598938/yanshi/issues/197#issuecomment-7668454427)在 Chromium 156 发现第七段旧页暂停可覆盖第二轮。[混版脚本](mixed.py)在 Chromium 158.0.8127.0 增加恢复、直接保存与结束，并补测主线和 #236 旧页。与下方单版本用例不同，**发起第一轮的 A 始终不刷新，接管、结算和开启第二轮的 B 使用目标版本**。

| A 留在原版 | B 和重开所用版本 | A 暂停、恢复、直接保存（各自独立） | A 结束 | 每组退出码 |
| --- | --- | --- | --- | --- |
| 第七段 | 第八段、第十段 | 三项均写回第一轮，重开为空 | 保留第二轮 | 3 |
| 主线、#236 | 第十段 | 三项均写回第一轮，重开为空 | 保留第二轮 | 3 |
| 第八段 | 第八段、第十段 | 均保留第二轮 | 保留第二轮 | 0 |
| 第十段 | 第十段 | 均保留第二轮 | 保留第二轮 | 0 |

七组共 28 项，16 过、12 败。每项均只结算第一轮一次，游客待同步队列为空。恢复用例先让 A 暂停，B 恢复后再结算。A 仍持有第一轮时执行指定操作，检查共享快照，然后关闭两页并用目标版本重开。[第七段保存](https://github.com/2667598938/yanshi/blob/bf11453b745250df9af8fd2da0fd942212fa503d/web/src/stores/timer.js#L261-L264)直接写本机快照。[第十段保存](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/web/src/stores/timer.js#L263-L270)会检查快照，但不能约束旧页。重开时[已结算的第一轮被清除](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/web/src/stores/timer.js#L352-L366)，第二轮无法恢复。

沿用上方虚拟环境和浏览器。准备下列提交，缺对象时用 `git fetch --no-tags origin <完整提交号>`。从整理分支根目录执行，实测五版锁一致，复用同一套依赖。脚本只在本机同源浏览器运行计时和存储模块。

```bash
(
  set -eo pipefail
  for ref in bf11453b745250df9af8fd2da0fd942212fa503d c0bfff9c425a4fc28d894793a5123146b6ca59f6 \
    0fb4da41a97b8a457e907e0101f81b5b0265f262 89aee4c75d0fcfc61aec987359e27d28b3112d67 \
    9a89aa829fca8bf29982ea04f6562b4abd1bd34e; do
    dest="$work/${ref:0:8}"
    mkdir "$dest"
    git archive "$ref" web | tar -x -C "$dest"
    cp -R docs/development/replay-197 "$dest/web/"
    (cd "$dest/web" && npm ci)
  done
)
mixed_timer() {
  "$work/venv/bin/python" docs/development/replay-197/mixed.py "$work/$1/web" "$work/$2/web"
}
mixed_timer bf11453b c0bfff9c
mixed_timer bf11453b 0fb4da41
mixed_timer 89aee4c7 0fb4da41
mixed_timer 9a89aa82 0fb4da41
mixed_timer c0bfff9c c0bfff9c
mixed_timer c0bfff9c 0fb4da41
mixed_timer 0fb4da41 0fb4da41
```

逐行查看退出码，使用本机浏览器时在函数内的 Python 命令末尾加 `--chromium /绝对路径`。退出 3 表示存在失败，0 要求四次快照都未变、重开时内存与存储都指向第二轮且首轮仅一条游客记录、无待同步命令。若新版已主动同步旧页，脚本因旧状态不成立而中止，需另验接管过程。保留升级前未关页的测试，不能只测新版两个标签。

[同一工单](https://github.com/2667598938/yanshi/issues/197#issuecomment-7668454427)另在第九段完整构建与本机 API 验证两次登录。两个账号均未上传游客记录，退出后原 900 秒记录和收据仍在。旧版误标后未导入、用户主动删除两种历史样本重开均为零条，不能据此统一补录。

## 计时交接

A 开始第一轮，B 打开并恢复该轮。A 放弃第一轮并开始第二轮，确认共享快照变为新 ID，再让 B 执行一项操作。关闭两页后在同一上下文重开，执行 `initDb()` 和 `resumeOnLoad()`。每行独立运行。三个提交结果一致。

| 用例 | 动作 | B 写回后的快照 | 重开并完成恢复 |
| --- | --- | --- | --- |
| `pause` | B 暂停第一轮 | 第一轮 | 无计时 |
| `resume` | A 在 B 打开前先暂停，等 B 持有暂停快照后恢复，随后按上面步骤换轮。B 再恢复第一轮 | 第一轮 | 无计时 |
| `save` | B 直接调用 `saveCurrent()` | 第一轮 | 无计时 |
| `finish` | B 再次结束第一轮 | 第二轮 | 第二轮 |

上次回放读取了 store 初始载入的旧 ID。本次进一步执行了[启动恢复](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/stores/timer.js#L294-L324)，发现第一轮已经结算，旧快照随后被清掉。丢失发生在这之前的[快照写入](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/stores/timer.js#L249-L252)。[结束后的清理](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/stores/timer.js#L29-L31)已有 ID 比对。

验收要求是第二轮快照保持完整，重开后实际恢复第二轮，第一轮只结算一条 `guest_local` 记录，待同步队列为空。输出中的 `held` 表示操作前 B 持有哪一轮。若新版已主动切换或清空 B 的旧计时，脚本跳过旧操作，避免误操作第二轮。三个对照用例也必须通过。

- `concurrent` 两页并发启动，恰有一次成功，结束后只留一条游客记录。
- `owner` 当前标签可以正常暂停、恢复并结束，防止禁止所有写入造成误判。
- `takeover` A 直接关闭，B 可接管同一 ID 并完成结算。

## 旧记录导入

仅放入一条已完成的 900 秒合成记录。每次重开保留同一浏览器上下文，用新页面重新初始化。

| 用例 | 首次事务中止次数 | 首次完成标记 | 初次和两次重开的记录数 |
| --- | ---: | --- | --- |
| `import` 无故障 | 0 | 1 | 1、1、1 |
| `retry` 首次写入目标记录时中止 | 1 | 1 | 0、0、0 |

[旧数据迁移](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/db/index.js#L186-L220)捕获写入异常后仍设置完成标记。因此 `init_error` 为 null 也可能没有导入任何记录。检查 `aborts`、`first_flag` 和 `rows`。修复后失败时应保留原数据且不标完成，记录数依次为 0、1、1，时长仍为 900 秒。两组的 `outbox` 都应始终为零。

浏览器脚本在九项都通过时返回 0，有场景不符合预期时返回 3 并列出失败项。当前三版均返回 3，失败项为 `pause, resume, save, retry`。依赖、构建、浏览器或故障注入异常应先排除，不能计作同一问题的复现。

## 公开入口与重试

**2026-12-13 实测，游客能通过登录页的“体验本机任务”创建任务。直接访问 `/focus` 会转到登录页。** 在第九、十段，未写入完成标记的旧计时有机会在同一页重试。已由旧版误写完成标记的记录仍不会自动补回。

### 使用完整构建

先在仓库根目录按[准备临时副本](../review-guest-mobile-2026-12-13.md#准备临时副本)设置 `py`、`old`（第八段）、`guest`（第九段）、`mobile`（第十段）。继续在同一 Bash 终端执行。仅用已核实的候选，不在原工作区构建。

```bash
probe=docs/development/replay-197/public_entry.py
(
  set -e
  for dir in "$old" "$guest" "$mobile"; do
    (cd "$dir" && npm run build)
  done
)
"$py" "$probe" "$guest/dist" --old "$old/dist"
"$py" "$probe" "$mobile/dist" --old "$old/dist"
"$py" "$probe" "$mobile/dist" --layout
```

已有 Chromium 时在各条 Python 命令后追加 `--chromium /浏览器可执行文件的绝对路径`。复测主线、#230 和 #236 的布局时，按[固定提交表](#复测命令)用 `git archive` 分别提取 `web/`，在各自目录安装锁定依赖、运行 `npm run build`，将最后一条命令的目标换成对应的 `dist/`。本次复用了锁文件一致的已安装依赖，版本同上，未验证全新安装。

[入口脚本](public_entry.py)用 Chromium 打开构建产物，保留应用自己的启动、路由、表单和 IndexedDB 逻辑。Playwright 在本地提供静态资源，模拟刷新会话、站点外观、协议和公开配置，阻止外部请求及 Service Worker。未连接真实 API。每组使用独立上下文，同组重开保留原存储。

1. 首次在 375 × 812 视口放入一条 900 秒旧记录。从 `/focus` 开始，刷新会话返回 401。检查 `/login` 保留原跳转目标，并在点击[登录页入口](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/web/src/views/auth/AuthView.vue#L859-L861)之前读库。
2. 进入 `/guest/tasks` 后保存“本机任务197”，检查页面没有任务专注按钮或指向 `/focus` 的链接。[启动流程](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/web/src/main.js#L116-L119)和[游客路由](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/web/src/router/index.js#L448-L453)先后调用 `afterLogout()`，各自可触发[游客库初始化](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/web/src/sync/account.js#L30-L47)。只在任务页读库会漏掉第一次中止。
3. 同源重开目标版本，刷新会话先返回 503。出现“重新确认登录状态”时比较读数，点击后返回 401。再次重开时直接返回 401。核对同一条 `guest_local` 任务、原始旧记录、零待同步项及没有账号库。脚本未模拟账号登录或游客数据认领。

下表按**旧计时条数**记录，不含新建的任务。`old` 组首次用第八段，重开两次都用目标版本。`new` 组始终用目标版本。仅在首次页面中止写入 `s900` 的事务，次数以实际触发为准。

| 场景 | 登录页 | 进入任务并保存后 | 重开并重试后 | 再次重开 | 标记和收据 |
| --- | ---: | ---: | ---: | ---: | --- |
| old-abort | 0 | 0 | 0 | 0 | 标记一直为 1，无收据 |
| old-ok | 1 | 1 | 1 | 1 | 标记一直为 1，无收据 |
| new-abort | 0 | 1 | 1 | 1 | 点击入口后才有标记和收据 |
| new-abort-twice | 0 | 0 | 1 | 1 | 两次初始化都中止，重开后才有标记和收据 |
| new-ok | 1 | 1 | 1 | 1 | 首次就有标记和收据 |

两组目标各五项符合快照，`--old` 退出 0，包含旧版遗漏。输出 `states` 每项依次为记录列表、完成标记、收据 ID 列表。用第九段替换旧版并保留第十段目标时，前两项都与基线不同，退出 3。改进后的行为也可能导致差异，不能将对照命中当作修复通过。

## 游客任务桌面布局

**同一条已保存任务在宽屏下可能没有标题显示空间。** `--layout` 从登录页进入游客任务，创建一条任务后连续调整窗口。下表是任务标题元素的宽度，单位为 CSS 像素。不是旧计时条数，也不能由此推断任务被删除。

| 视口宽度 | 主线、#236、第九段、第十段 | #230 |
| --- | ---: | ---: |
| 375 | 260 | 233 |
| 520 | 405 | 378 |
| 768 | 584 | 610.09 |
| 959 | 656 | 672.16 |
| 960 | 0 | 8.09 |
| 1024 | 0 | 4.78 |
| 1280、1440 | 0 | 0 |
| 回到 375 | 260 | 233 |

五版都退出 3。标题或正文容器宽度为零、标题未通过 Playwright 可见性检查都会触发。#230 的 8.09 与 4.78 像素仍算可见，实际可读性须人工检查。依赖、定位器、请求或故障注入异常应分开排查。

- 在第十段，视口达到 960 时，[外壳](../../../web/src/assets/styles/responsive.css#L96-L114)限宽 520。扣除[任务双栏](../../../web/src/assets/styles/responsive.css#L333-L350)的左右内边距 56、间隔 24 和右栏 320，列表仅剩 120。任务行内按钮和间距继续挤占空间，标题与正文容器宽度均为零。
- 临时对照仅在第十段测试页面内为 `.app-main[data-view="guest"] .task-workspace` 设置宽屏单列 `grid-template-columns: minmax(0, 1fr)`。四个宽屏样本的列表均为 464、标题为 336，移除临时样式后标题均回到零。未改仓库样式。
- 修复时在最终页面复查列表、编辑、日历、键盘操作及登录后的双栏布局。保留[原窄屏用例](../review-guest-mobile-2026-12-13.md#窄屏对照)，该用例只覆盖复盘导航和帮助搜索，无法签收游客任务。
