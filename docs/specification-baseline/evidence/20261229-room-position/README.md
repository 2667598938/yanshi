# ROOM-04 当前房间与可见人数

[草稿 #310](https://github.com/2667598938/yanshi/pull/310) 叠在 [#309](https://github.com/2667598938/yanshi/pull/309) 上。按 [一起学规范](../../spec/43-r0-11-social-rooms.md) 的 SOC-D03、SOC-D04 及 [隐私规范](../../spec/44-r0-11-community-privacy.md) 的 SOC-D13 核对，沿用 SOC-D05 共享授权。

| 核验项 | 引用 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 | `762277b33d5249b07ba6793960dcaae1aaacce92` |
| 代码候选 | `761949a0b19f6b9d714967e016c4a8adb4abeff4` |
| 独立目录回读的 Git 树 | `730d528e921907e4ec86db29caf62dd6f8ef7e33` |

## 修复前后

新增四项在父提交上都失败。以下行为已在两个数据库上验证。

- 观察者只与对方共享旧房间时，成员卡没有位置和房名，状态待确认。观察者加入并确认新房间授权后才能看到新位置。
- 当前设备失联后，不从仍有心跳的其他设备推断位置。新的有效样本可更新投影。
- 旧版心跳切换位置时清除上一个在线位置。上一个房间迟到的离线回执不关闭当前房间。
- 管理员在另一间房与对方有交集时，看不到未加入房间的在线数。加入后按账号去重，旧授权未确认时不计入。

## 本地验证

在 server 目录关闭真实扣费，用合成账号执行。SQLite 通过 98 项，包含迁移一致性。依赖库有弃用提示。

```bash
export COMMERCE_ONLINE_ENABLED=false
.venv/bin/python -m pytest -q -n 3 app/tests/test_room*.py app/tests/test_{admin,group_admission,group_incremental,group_v1,current_workflows,migration_consistency,admin_overview_scope,self_audit}.py app/tests/test_student_workflows.py::test_pauses_excluded_from_room_display_and_background_keeps_co_study app/tests/test_beta_end_to_end.py::test_private_room_code_presence_privacy_and_global_timer app/tests/test_phase0.py::test_default_room_writes_cannot_rejoin_after_leaving --tb=short
```

隔离 PostgreSQL 17.12 通过 13 项。以固定镜像 `postgres@sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9` 禁用网络，仅 Unix 套接字连接。临时 pytest 夹具将每例的应用数据库指向单独随机 schema，断言版本、方言和当前 schema，结束时销毁。测试集合为下列路径，默认仓库夹具使用 SQLite。

- `app/tests/test_room_device_presence_projection.py`
- `app/tests/test_admin_overview_scope.py`
- `app/tests/test_room_sharing.py::test_100_member_room_list_and_presence_use_constant_number_of_queries`

五个 Python 文件的 Ruff 检查与格式校验通过。此次没有改动数据库结构或客户端。此次仅核对位置读取与旧版心跳，多端显式接管、旧请求乱序和真机弱网仍需验证。父级验收和按准确提交进行的独立审计未完成，未合并或发布。
