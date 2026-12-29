# ROOM-09 自习室换号和重新登录

[草稿 #315](https://github.com/2667598938/yanshi/pull/315) 基于 [#314](https://github.com/2667598938/yanshi/pull/314)。按 [一起学规范](../../spec/43-r0-11-social-rooms.md) 的 SOC-D03、SOC-D04、SOC-D13 复核 T118。

| 基线 | Git 对象 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| #314 父提交 | `f7f5840693b4d74475b7e6ee988f4a762c3abde2` |
| 代码候选 | `10b4419391d7f8a0b80fdeb1eb3f7955328b9397` |
| 候选文件树 | `56c6516455e9bb539d5559b7cc0d19187ae0b85b` |

## 对照与修复

在 #314 的生产构建上，房主 A 填写留言和房名草稿并打开换码确认框。原地址切换到成员 B 后，席位已经显示 B，5 秒内仍能查到旧确认框。将新增的前端用例放到父提交的独立工作树运行，8 项均失败，原有 7 项心跳测试通过。

- 自习室列表和详情按账号、登录代次及路径重新挂载。切换本地库时暂停房间渲染和心跳，隐藏旧计时条。刷新访问令牌不会重置草稿。
- 房间组件卸载时取消自己的当前及排队确认。确认后、请求返回时再校验会话，避免用新身份发送旧操作、改变路由或清除新位置。登录代次改变时清除仍在显示的提示，防止房间码留在屏幕上。
- 切换登录时清除本地位置、旧心跳排队状态和退避延迟。旧请求结束不能改写新登录的位置版本、释放新请求或推迟新心跳。同一登录内的刷新恢复、显式接管和排队操作继续有效。

## 复验

本地合成账号，真实扣费关闭。生产构建通过。Node 5 项通过。Vitest 首轮 970 项通过、1 项失败。后台管理浏览器用例在 85 秒超时，单独复跑用时 69.58 秒，桌面和窄屏均通过。

同一脚本在迁移到最新版本的临时 PostgreSQL 17.12 上运行两段 Chromium 演练，均通过。浏览器网络限于临时站点，未捕获页面异常。

1. 窄屏端断网后，旁观者在 94.78 秒时看到待确认和在线人数归零。恢复联网后桌面端接管，刷新、离开并重新进入。从设置页退出登录后，旁观者在 3.82 秒时看到离线和人数归零。时间包含轮询延迟。
2. 保持同一页面，调用应用的登录动作依次从 A 切到 B、从 B 切回 A、再以 A 重新登录。每次均核对本人席位、确认框、管理面板、留言草稿和地址。重开管理面板时房名与服务端一致。期间未发出房间写请求。

在仓库根目录执行以下命令。需要前端锁定依赖、服务端测试环境、Playwright、Chromium 和 Docker。

```bash
export COMMERCE_ONLINE_ENABLED=false
(
  cd web
  npm run build
  AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" AI_ADMIN_CHROMIUM=/usr/bin/chromium npm test -- --maxWorkers=2
  # 单独复跑首次超时的后台用例，沿用脚本原有的超时限制
  AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" AI_ADMIN_CHROMIUM=/usr/bin/chromium node_modules/.bin/vitest run tests/ai-admin-browser.test.js --maxWorkers=1
)
(
  cd server
  source .venv/bin/activate
  ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short
)
```

Ruff 检查、Ruff 格式和 Git 空白检查通过。Prettier 核对了改动脚本和组件。两个房间视图仅核对脚本段，保留原有模板和样式排版。构建有分包和动态导入提示，测试有本地代理连接及依赖弃用提示。

本轮未改服务端业务或数据库结构。真机弱网、父级验收和独立审计仍待核验。下一步检查共享授权在前台停留期间到期及页面重新可见时的字段清理。
