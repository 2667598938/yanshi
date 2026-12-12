# 游客计时与旧记录回放

[开发顺序](../next.md) · [问题 #197](https://github.com/2667598938/yanshi/issues/197) · [首次复测](../regression-2026-12-12.md#仍能复现的游客问题) · [原双标签证据](../../specification-baseline/evidence/20261208-guest-timer-two-tabs/README.md)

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
