# ROOM-10 房间共享授权到期与页面恢复

[草稿 #316](https://github.com/2667598938/yanshi/pull/316) 基于 [#315](https://github.com/2667598938/yanshi/pull/315)。复核 [房间共享和在线状态](../../spec/43-r0-11-social-rooms.md) 的 SOC-D05、SOC-D13，参照 [INV13 隐私撤权](../../spec/67-f1-invariants-protocols.md)。

| 基线 | Git 对象 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| #315 父提交 | `4900a2e64872438207ef6dc1b9faeb7b577b4a01` |
| 代码候选 | `75b2af0bdb4cd68b0b5662b90f9421cd28a3bc7b` |
| 候选文件树 | `b147218025973de1024a8b8aaeb6e136c0639b84` |

## 对照与修复

在 #315 生产构建中，两名合成成员都授权共享本周时长和历史汇总。将授权剩余时间缩短到 4 秒，暂停交付新的房间响应。同伴历史消失后，本人席位在随后 1 秒的断言窗口内仍显示 2026-01-01 至 2026-01-02。前端对照用例还复现了表单勾选残留和切回后新请求被旧请求阻塞。

- 服务端只向当前成员返回其本人共享设置的 `remaining_ms`。房间共享数据继续使用最早到期且最长 15 秒的 `sharing_ttl_ms`。同伴提前到期不会清掉本人仍有效的编辑。
- `useRoomSharingExpiry` 扣除从请求开始算起的耗时，兼顾休眠和时钟回拨。旧服务端没有返回本人剩余时间时按授权截止时间计算。房间共享时限无效时直接收起同伴额外字段和排行。
- 本人授权到期后清除历史区间、勾选和到期时间，等服务端新版本到达再开放编辑。本人日常统计和基本状态保留。隐藏时立即收起同伴共享信息，返回前台或从页面缓存恢复时先检查授权，再独立读取。旧响应和旧错误均会被丢弃。

## 结果

使用本地合成数据，关闭真实扣费。测试时工作树基于 #315，提交前核对了 8 个代码及测试文件的校验值。

| 检查 | 结果 |
|---|---|
| 生产构建、Ruff、变更前端文件和页面脚本格式 | 通过 |
| 房间、会话、在线状态前端回归 | 13 个文件共 75 项通过，已包含在全量运行中 |
| 前端默认套件 | Node 5 项、Vitest 982 项通过。后台管理浏览器测试为可选项，默认跳过 1 项 |
| SQLite 授权、共享和位置版本 | 47 项通过 |
| PostgreSQL 17.12 迁移后授权回归 | 3 项通过，按用例名称筛选 |
| PostgreSQL 17.12 与 Chromium | 房间脚本 3 项分次通过，覆盖断网恢复与接管、同页换号、共享到期与页面恢复 |

房间浏览器脚本与前端全量测试同时运行时，断网演练的第二个页面等待进入共学按钮超过 15 秒，另两项通过。保留原有超时和断言，单独重跑整组时断网演练通过，旁观端在 92.51 秒看到待确认，退出登录后 4.11 秒看到离线。此后整组运行中断，再单独运行同页换号、共享到期两项均通过。

4 秒授权从设置期限到观察到清空共用 4.18 秒，包含浏览器断言等待。第二次授权后，同伴只显示新选的本周时长。收到有效的轮询响应但暂缓交付，等页面隐藏期间的授权到期再切回。先交付新响应，再释放旧响应，过期数据未恢复。

脚本在无头 Playwright 中显式触发可见性事件。另用独立桌面 Chromium 和临时 SQLite 做原生标签页切换。授权生效后切到另一标签，冻结原页面直到超过 14 秒授权期，再恢复并切回。记录到浏览器生成的隐藏、冻结、恢复、显示事件。新响应被扣住时，本人历史区间与同伴周时长均未显示，勾选为 0，本人今日统计与同伴基本状态保留。此项补充观察未覆盖移动真机休眠、其他浏览器和真实跨网络时延。

## 复验命令

在已安装锁定依赖、服务端测试环境、Playwright、Chromium 和 Docker 的仓库根目录，依次执行以下命令。

```bash
export COMMERCE_ONLINE_ENABLED=false
(
  cd web
  npm run build
  node_modules/.bin/vitest run tests/room*test.js tests/group-presence.test.js tests/study-room-session.test.js --maxWorkers=2
  npm test -- --maxWorkers=2
)
(
  cd server
  source .venv/bin/activate
  python -m pytest -q app/tests/test_room_scopes.py app/tests/test_room_sharing.py app/tests/test_room_position_epoch.py --tb=short
  bash scripts/check_postgres_room_migration.sh --runtime -k 'own_grant_lifetime or expired_form or expiring_member_scopes' --tb=short
  ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short
  # 单独复验换号和授权到期时使用
  ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short -k 'same_page_login_switch or sharing_expiry_and_return'
)
```

草稿和父级仍待独立审计。未合并、部署或启用真实扣费。
