# ROOM-07 修复同一专注跨房切换后排行合计超过个人有效时长

[草稿 #313](https://github.com/2667598938/yanshi/pull/313) 基于 [#312](https://github.com/2667598938/yanshi/pull/312)。依据 [一起学规范](../../spec/43-r0-11-social-rooms.md) 的 SOC-D03、SOC-D04、SOC-D05。

| 核验项 | 引用 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 | `328ae809a84e2672a29cee7f86035aaea87d4ebf` |
| 代码候选 | `1ed48e6204ebce23fccc8e5d395bac65e668ba96` |
| 独立目录回读的 Git 树 | `7c7baa749af5bcfec468a05a13a396cf57015058` |

## 问题复现

同一个合成账号从手机切换到电脑，分别在两间房对同一专注编号报告了 30 秒。个人记录跨度为 70 秒，其中暂停 40 秒。服务端核定有效时长 30 秒，父提交的两个房间各计 30 秒。新增五项在修复前四项失败，一项正常连续计时通过。

## 修复与边界

- 在账号写入锁内，按账号和专注编号合计已经确认的区间。新设备重报较小的累计值时只计入尚未归属的部分，完整重放不会落入第二间房。撤销第一间房的授权也不会恢复这些重放样本。
- 读取排行榜时沿用按时间先后分配有效时长的规则，将范围从单个房间扩展到同一账号的同一条专注。先与服务端有效事实求交，重叠的毫秒只算一次，最后只返回当前房间获准展示的成员。每个账号独立计算，专注编号相同也互不影响。
- 未修改个人学习记录、共享同意、数据库结构或客户端。以已核定的有效总时长为上限。仅有暂停累计值时无法还原每次暂停的具体起止，按确认区间的时间顺序分配，缺失样本不补造。

| 场景 | 第一间房 | 第二间房 |
|---|---:|---:|
| 完整重放，有效 30 秒 | 30 秒 | 0 秒 |
| 接管时累计值落后 10 秒，有效 50 秒 | 30 秒 | 20 秒 |
| 正常连续，有效 60 秒 | 30 秒 | 30 秒 |
| 迟到的暂停记录将有效时长限制为 40 秒 | 30 秒 | 10 秒 |
| 历史区间分别为第 0 至 45 秒、第 30 至 60 秒 | 45 秒 | 15 秒 |

最后一个场景中，另一个账号使用同样的专注编号仍独立获得 60 秒。仅加入第二间房的观察者看到相同的第二间房排行，查询第一间房返回 403。

## 运行记录

在 server 下激活 Python 3.12 虚拟环境，安装已锁定依赖，另用 pytest-xdist 运行两个进程。真实扣费关闭，测试全程使用合成数据。

```bash
export COMMERCE_ONLINE_ENABLED=false
.venv/bin/python -m pytest -q -n 2 app/tests/test_room*.py app/tests/test_{admin,group_admission,group_incremental,group_v1,current_workflows,migration_consistency,admin_overview_scope,self_audit}.py app/tests/test_student_workflows.py::test_pauses_excluded_from_room_display_and_background_keeps_co_study app/tests/test_beta_end_to_end.py::test_private_room_code_presence_privacy_and_global_timer app/tests/test_phase0.py::test_default_room_writes_cannot_rejoin_after_leaving --tb=short
bash scripts/check_postgres_room_migration.sh --runtime -n 2 --tb=short
```

- SQLite 与夹具检查 117 项、隔离 PostgreSQL 17.12 实际迁移库接口 74 项，全部通过。补充观察者权限断言后又在两库定向重跑五个场景，未重复计数。
- 临时逐秒对照实验使用固定种子 20261229，涵盖两个账号各 100 条事实、三个房间、2,400 个区间，包含越界、重叠、冲突和已删除记录。按秒枚举归属后，两库当日、本周、累计共 18 个汇总值均与对照一致。各库三个房间共执行三次排行读取。该实验单独执行，不计入接口用例总数。
- 三个 Python 文件的 Ruff 检查与格式校验、队列测试 28 项通过。依赖有弃用提示。真机多端、长时弱网、独立审计与集成另验，未合并或发布。
