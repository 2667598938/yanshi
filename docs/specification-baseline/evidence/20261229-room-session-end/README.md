# ROOM-08 修复退出登录未终止共学位置、迟到心跳和旧登出回执影响新会话

[草稿 #314](https://github.com/2667598938/yanshi/pull/314) 基于 [#313](https://github.com/2667598938/yanshi/pull/313)。依据 [一起学规范](../../spec/43-r0-11-social-rooms.md) 的 SOC-D03、SOC-D04、SOC-D05。

| 核验项 | 引用 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 | `0db1104fa103abbe1464db8a6d36383539b7c126` |
| 代码候选 | `6090adcbe1a959ec156e1509ce0dac0e7b2d6d60` |
| 独立目录回读的 Git 树 | `b153d11bf72c8042ff4b504932777aedb0aefdfa` |

## 复现与整改

对应验收 T27、T118 和 SOC-D13。父提交上的 7 个服务端回归和 4 个浏览器端单元回归都按预期失败。已启用位置版本的房间会忽略退出时旧格式的离线心跳，观察者仍看到在线。另一标签页登录后，旧页退出还可能注销较新的会话。单独模拟访问凭证到期后，原先的修复仍误退新登录，另加同会话和异会话两个用例核验。

- 服务端在同一用户行锁内注销登录并清理该次登录对应的设备、位置和房间展示字段。设备只保存登录标识摘要，接口不回传该值。排队心跳取得锁后再次确认账号状态、凭证版本和会话撤销状态。刷新轮换保留会话归属，其他登录必须显式进入才能接管。
- 有效访问凭证指定退出对象。只有刷新凭证时沿用原退出方式。当访问凭证过期时，仅用已校验签名、签发方和受众的标识做一致性检查，另需有效且同一登录的刷新凭证才能注销。常规鉴权仍拒绝过期访问凭证。
- 前端在等待同步、等待浏览器 Cookie 操作锁和收到退出响应后都核对账号及会话代次。过时的退出不会清除新账号的本地库或把新会话重定向到登录页。

## 可复验结果

所有服务均用本地测试数据，真实扣费保持关闭。服务端在 `server` 下启用虚拟环境，设置 `COMMERCE_ONLINE_ENABLED=false`。浏览器演练仅放行本地服务地址。

| 环境 | 结果 |
|---|---|
| SQLite 房间、认证、安全、管理与学习流程 | 162 项通过 |
| 已迁移 PostgreSQL 17.12 | 85 项接口回归通过 |
| 前端 | Node 5 项、Vitest 155 文件 963 项通过。设置页隐私文案仅换行后再次构建并复验认证、设置等 15 项通过 |
| 静态检查 | Ruff 检查与格式、Prettier 检查及 Git 空白检查通过 |

```bash
# 在 server 目录，使用已安装的测试依赖
.venv/bin/python -m pytest -q -n 2 app/tests/test_room*.py app/tests/test_{auth,auth_channels_gating,security_review_20261030,admin,group_admission,group_incremental,group_v1,current_workflows,migration_consistency,admin_overview_scope,self_audit}.py app/tests/test_student_workflows.py::test_pauses_excluded_from_room_display_and_background_keeps_co_study app/tests/test_beta_end_to_end.py::test_private_room_code_presence_privacy_and_global_timer app/tests/test_phase0.py::test_default_room_writes_cannot_rejoin_after_leaving --tb=short
bash scripts/check_postgres_room_migration.sh --runtime --tb=short -n 2

# 在 web 目录
AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" AI_ADMIN_CHROMIUM=/usr/bin/chromium npm test -- --maxWorkers=3
npm run build

# 回到 server 目录
ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short
```

### 旁观者看到的状态

三个独立 Chromium 上下文连接临时数据库和本地站点。成员在窄屏页面进入，旁观者看到空闲且在线人数为 1。断网后先保持空闲，94.83 秒时旁观者看到待确认且人数降为 0。恢复网络后前一设备可续报。桌面端主动接管，原端变为只读，桌面刷新后继续控制。桌面明确离开并再次进入，确认在线人数重新为 1，再从设置页退出登录。旁观者在退出响应后 3.50 秒看到离线且人数归零，页面没有未处理异常。此前一次运行分别为 94.73 秒与 4.07 秒。均为观察值，含轮询延迟。

### 边界与交接

网络断开无法送达退出时仍依赖心跳窗口。历史设备记录不含本次新增的登录摘要，不能自动继承控制权。没有变更成员资格、共享授权、个人学习记录或数据库结构。测试有依赖弃用、测试环境代理拒绝连接及 Vite 动态导入提示，未导致失败。

回读草稿后核对父提交、候选树、评论及审查。代码候选上仅见 [Codex task status #2036](https://github.com/2667598938/yanshi/actions/runs/52417184413) 成功，未见独立审查。自动任务状态不能替代上述验证或独立审计。真机弱网、父级验收和独立审计仍待外部核验。下一步核对停留同一地址时快速换号，包含尚未确认的共享操作和延迟返回的心跳。
