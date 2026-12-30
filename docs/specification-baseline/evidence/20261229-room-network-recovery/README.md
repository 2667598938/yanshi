# ROOM-12 断网和共享保存结果核对

[草稿 #318](https://github.com/2667598938/yanshi/pull/318) 接续 [#317](https://github.com/2667598938/yanshi/pull/317)。按 [SOC-D05、SOC-D13](../../spec/43-r0-11-social-rooms.md) 和 [INV13](../../spec/67-f1-invariants-protocols.md) 核对自习室访问范围与在线状态。

| 基线 | Git 对象 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 | `6f4a62452cad2ca869ba64ec963bb2519ba15d1a` |
| 代码候选 | `ffbb3596077741b87f173b6476f8cacaaf8dbccd` |
| 候选树 | `795c03c67231a28ecfe8d58c618f7bfab978f8eb` |

## 用户能看到的变化

- 收到断网事件后，页面立即移除同伴的额外字段和排行。普通成员的状态和人数显示「待确认」，隐私和未共享标记保留。本人基础统计和未提交的有效编辑保留，授权按原期限到期。连接恢复后立即重读。用户仍可离开共学，确认新状态后才能进入或接管。
- 断网前发出的读取即使迟到也不能重新填入旧数据。页面在后台时等到前台再读。轮询继续作为补充，适用于浏览器漏报重连的情况。房间预览短时失败保留申请草稿和重试入口。
- 共享保存与预览每次网络请求限时 15 秒。撤销后收不到回执时，界面不能推断服务器是否已处理，先收起旧授权并重新读取。若请求实际未到，重读仍会显示原授权，用户可以主动再撤销。不会因丢回执自动重复写入。服务端明确返回输入错误时可修正，认证失败、失权或房间消失时先撤下成员视图。
- 没有网络时无法得知其他设备刚刚提交的变化。浏览器断网事件和服务器读取失败都能触发清理，未收到任何信号时仍依赖原有时限和轮询。

## 对照与复验

在独立前端目录保留候选测试，把改过的五个前端源码文件换回 #317。两个测试文件共 41 项，新增的 13 项全部失败，其余 28 项通过。恢复候选后这两个文件随下列专项和全量测试通过，各组有重合。

| 检查 | 结果 |
|---|---|
| Node 24.24.0、Vitest 4.1.12 | Node 5 项、Vitest 1,005 项通过。默认跳过的管理端浏览器用例用模拟网关单跑通过，覆盖 1,280 和 390 像素宽度 |
| 自习室、会话和 HTTP | 17 个文件，109 项通过 |
| 生产构建 | 通过。保留大分块及重复动态导入警告。全量组件测试还打印了本机 3000 端口拒绝连接的日志，未影响退出码 |
| SQLite | 共享授权 18 项通过，FastAPI 上游有一条弃用警告 |
| PostgreSQL 17.12 和 Chromium 158 | 使用真实迁移库和生产构建，下列五个房间用例全部通过 |

仅使用合成账号。关闭真实扣费，没有访问生产数据库。此环境没有 Docker，绑定 PostgreSQL 的 Unix 套接字被拒。测试改用一次性 PostgreSQL 17.12 进程，仅监听本机回环地址的随机端口，使用临时密码。空库通过 Alembic 迁至 `b87ed13f6c02`，逐例复制数据库，使用原测试初始化逻辑及迁移版本检查。直接调用仓库的五个测试函数。系统 Chromium 启动器缺少对应可执行文件，改用独立测试版 Chromium。未修改仓库的 Docker 脚本和套接字校验。

| 浏览器用例 | 实测 |
|---|---|
| 撤销回执丢失与重连 | 在 390 像素窗口中，拦住撤销前的真实轮询。撤销接口只收到一次 PUT，返回 200 后丢弃回执。页面先收起旧历史，另一成员已读不到历史。放行旧响应后没有恢复授权。重读显示「仅状态」。断网期间同伴撤销历史，恢复后页面与服务端一致 |
| 两端撤销和迟到编辑 | 撤销返回 200，迟到的编辑返回 409。旧轮询未覆盖新草稿 |
| 前台到期 | 4 秒授权在 4.26 秒时观察到清理完成，计入断言等待 |
| 同页换号 | 依次切换至账号 B、A、再次登录 A，旧草稿与确认框未保留 |
| 断线、接管和登出 | 旁观者在断线 94.00 秒时看到待确认，在退出登录 4.54 秒后看到离线 |

## 复验命令

在完整检出中安装锁定依赖、测试所需 Playwright 和 Chromium。以下 PostgreSQL 命令使用仓库标准 Docker 环境，与本次本机启动方式有别。复验单个新增场景可在最后一条命令后加 `-k lost_revoke_receipt_and_reconnect`。

```bash
export COMMERCE_ONLINE_ENABLED=false
(
  cd web
  npm run build
  npm test -- --maxWorkers=4
  node_modules/.bin/vitest run tests/room*test.js tests/group-presence.test.js tests/study-room-session.test.js tests/http-*test.js --maxWorkers=2
  AI_ADMIN_BROWSER=1 AI_ADMIN_CHROMIUM=/usr/bin/chromium node_modules/.bin/vitest run tests/ai-admin-browser.test.js
)
(
  cd server
  python -m pytest -q app/tests/test_room_scopes.py --tb=short
  ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short
)
```

草稿及父级的独立审计、真机锁屏和长时弱网仍待核验。未合并、未部署。下批优先核对 REV-D01 与 T15、T16 的新建与编辑多图流程。
