# ROOM-11 多端撤销共享与迟到的编辑

[草稿 #317](https://github.com/2667598938/yanshi/pull/317) 基于 [#316](https://github.com/2667598938/yanshi/pull/316)。覆盖 [SOC-D05、SOC-D13](../../spec/43-r0-11-social-rooms.md) 和 [INV13 隐私撤权](../../spec/67-f1-invariants-protocols.md)。

| 基线 | Git 对象 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| #316 父提交 | `3cf79cf7aedc540ca10156979981043a2383008f` |
| 代码候选 | `69b5e34a9c65bb6dc04ef031ade7aa4951d338f0` |
| 代码文件树 | `e0b1fc5af3723e67f3602df74c3712d4f892d51e` |

## #316 对照

同一账号在两个独立 Chromium 会话打开房间。桌面端先勾选今日时长并提交，暂缓发送保存请求。两端各保留一份撤销前生成的真实房间响应。窄屏端撤销成功后，桌面端的旧编辑才到达服务器。撤销返回 200，旧编辑返回 409，另一位成员已无法读取历史区间。桌面端在随后的 2 秒断言窗口内仍显示 2026-01-01 至 2026-01-02。

前端对照在 25 项中失败 4 项。成功保存、撤销、版本冲突时的刷新都可能排到未结束的旧轮询之后。冲突后新读取断网也会保留旧表单。服务端已有成员锁和版本核对，本次保留其写入规则。

## 修复边界

- 将页面可见性、轮询和请求有效性判断从房间详情页移到 `useRoomReads`。普通刷新合并排队，授权变化或切回前台时立即独立读取。旧响应及旧错误均不能影响新一轮。房间详情的单次网络读取设置 15 秒超时，挂起的请求不再永久阻塞后续轮询。
- 保存成功或收到版本冲突后，核对当前登录、成员状态和原授权版本。先收起旧表单、本人历史和本人排行，再等服务端的新版本，保留本人基础统计和仍有效的同伴信息。同步失败可手动重读，旧编辑不会自动重发。输入校验失败保留可修正的草稿。
- 进入共学需要有效的授权版本。等待同步或授权过期时不发起新的位置接管，已在共学的成员仍可离开。
- 两端用同一版本同时提交时，服务端只接受其中一次写入。若编辑先提交成功，另一端需要核对新设置后再决定是否撤销。其他未操作的会话仍通过轮询获知变更，离线期间无法得知远端撤销。

## 复验

测试均使用本地合成账号，关闭真实扣费。前端生产构建通过，整理格式后在独立目录重建，425 个产物逐项匹配。前端变更文件及房间页面脚本通过 Prettier 检查，服务端测试文件通过 Ruff 格式和规则检查。

| 范围 | 结果 |
|---|---|
| 前端房间、在线状态、会话、HTTP | 17 个文件共 96 项通过 |
| SQLite 共享权限 | 18 项通过 |
| PostgreSQL 17.12 迁移后授权回归 | 4 项通过，覆盖迟到保存、同版本并发写入和授权过期 |
| PostgreSQL 17.12 与 Chromium | 4 项整组通过，覆盖断网接管、同页换号、授权过期、双端撤销 |

合跑用时 265.38 秒。旁观端在断网 92.79 秒后观察到待确认，在退出登录 3.24 秒后观察到离线。三次同页登录均清空旧草稿。4 秒授权在 4.18 秒时观察到清理完成，含断言等待。

双端演练使用 1280 和 390 像素宽的独立浏览器上下文。控制请求发送和响应交付顺序，保留实际接口返回值。两端在新响应交付前均清掉失效的历史和旧表单。交付新版本后勾选科目，再放行旧轮询，只有刚勾选的科目保留。桌面端共发出一次保存请求，服务端仍为仅状态。

在安装前端锁定依赖、服务端测试依赖、Playwright、Chromium 和 Docker 后，从仓库根目录执行以下命令。

```bash
export COMMERCE_ONLINE_ENABLED=false
(
  cd web
  npm run build
  node_modules/.bin/vitest run tests/room*test.js tests/group-presence.test.js tests/study-room-session.test.js tests/http-*test.js --maxWorkers=2
)
(
  cd server
  source .venv/bin/activate
  python -m pytest -q app/tests/test_room_scopes.py --tb=short
  bash scripts/check_postgres_room_migration.sh --runtime -k 'delayed_edit_after_revocation or concurrent_revoke_and_edit or expired_form or own_grant_lifetime' --tb=short
  ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short
)
```

只复验新演练时在浏览器命令末尾加 `-k sharing_revoke_during_save`。窄屏演练没有覆盖移动真机休眠或其他浏览器。草稿和父级仍待独立审计，未合并、部署。
