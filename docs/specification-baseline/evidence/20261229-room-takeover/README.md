# ROOM-05 修复同账号旧设备心跳抢回位置和乱序离线覆盖，保留个人计时与独立成员资格

[草稿 #311](https://github.com/2667598938/yanshi/pull/311) 基于 [#310](https://github.com/2667598938/yanshi/pull/310)。依据 [一起学规范](../../spec/43-r0-11-social-rooms.md) 的 SOC-D03、SOC-D04、SOC-D05。

| 核验项 | 引用 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 | `e1f818e550d522f5bac849d80a51a1ad1fd7613d` |
| 代码候选 | `0d221e7c7e1a5b8e7194079b830bdf8ed62ea369` |
| 独立目录回读的 Git 树 | `b92f7fe87619ccb399c2ff6c45a630cf54b8ec32` |

## 问题与处理

在父提交上用合成账号复现。手机在甲房专注，电脑显式进入乙房，两个在线人数仍为 1 和 0。两端开始专注后电脑转入后台，也会把位置切回甲房。

- 每账号一条位置记录。首次进入、主动切换、接管、刷新恢复和退出均校验当前版本，成功后递增。心跳带递增序号，旧设备、旧版本、重复或倒序请求不能改变位置。原客户端仅在该账号首次使用新协议前保留写入行为。
- 进入须匹配房间当前共享确认。被移出、退房和解散会清除对应位置。重新入房不会继承旧版本或旧授权。查看其他设备位置不创建本设备的共学时段。
- 仅同一页面真实刷新可尝试恢复。必须匹配上个文档的设备标识、版本、房间及 90 秒窗口。复制标签页、换号、过期和接管后只读。保留个人计时，不自动启动媒体。
- 位置迁移 `b87ed13f6c02` 在 `0be9d199cb37` 后执行。回退丢弃位置及序号，重新升级不会从成员资格推断位置。实际部署需协调客户端与服务端版本。

## 运行核验

| 环境 | 结果 |
|---|---|
| SQLite | 105 项通过。含位置专项 7 项、迁移一致性、原房间与管理概览 |
| PostgreSQL 17.12 | 30 项通过。含两个同时申请初始版本的请求，仅一方获得位置 |
| 独立 PostgreSQL 迁移 | 1 项通过。106 条成员记录逐项一致，旧授权未恢复，回退再升级不会重建原设备位置 |
| 客户端 | Node 5 项、Vitest 959 项全部通过，含本地模拟 AI 网关的 Chromium 用例，生产构建通过 |
| Chromium 生产构建 | 同账号 390 和 1280 像素两独立上下文验证镜像、跨房接管、旧心跳、刷新、反向接管与清除。双账号复测历史隔离、授权、撤销、旧表单 409 和离线过期，无脚本异常 |
| 静态校验 | 本次 8 个 Python 文件的 Ruff 检查和格式校验通过。队列工具测试 28 项通过 |

45 秒个人专注中，三段各 10 秒的共学由当前设备确认，累计 30 秒。切换间隔和旧设备迟到样本不产生共学时长。测试仅使用合成账号及会话，不涉及生产数据。

在 server 下运行核心回归。接口 PostgreSQL 复测使用临时 pytest 夹具，逐例在隔离容器创建独立 schema，限定 Unix 套接字并验证方言和版本。集合为 `test_room_position_epoch.py`、`test_room_scopes.py`、`test_room_device_presence_projection.py`、`test_admin_overview_scope.py` 和百人查询数用例。迁移脚本单独运行。

```bash
export COMMERCE_ONLINE_ENABLED=false
.venv/bin/python -m pytest -q -n 3 app/tests/test_room*.py app/tests/test_{admin,group_admission,group_incremental,group_v1,current_workflows,migration_consistency,admin_overview_scope,self_audit}.py app/tests/test_student_workflows.py::test_pauses_excluded_from_room_display_and_background_keeps_co_study app/tests/test_beta_end_to_end.py::test_private_room_code_presence_privacy_and_global_timer app/tests/test_phase0.py::test_default_room_writes_cannot_rejoin_after_leaving --tb=short
PATH="$PWD/.venv/bin:$PATH" bash scripts/check_postgres_room_migration.sh --tb=short
```

在 web 下运行前端核验。

```bash
AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" AI_ADMIN_CHROMIUM=/usr/bin/chromium npm test -- --maxWorkers=3
npm run build
```

测试依赖有弃用提示。前端部分测试尝试访问本机 3000 端口时连接被拒，构建仍有静态与动态导入重叠提示。以上检查均通过。真实设备锁屏、长时间弱网、计时事实跨端同步和独立审计另验。未合并或发布。
