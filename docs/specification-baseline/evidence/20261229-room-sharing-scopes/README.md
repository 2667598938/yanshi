# ROOM-03 房间分项授权与共学排行

2026-12-29，单执行者保存检查点。依据 [SOC-D05](../../spec/44-r0-11-community-privacy.md) 和[共学归属](../../spec/43-r0-11-social-rooms.md)。代码为开发草稿，工程参数待复核。

- 仓库 2667598938/yanshi，规范 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`
- [#308](https://github.com/2667598938/yanshi/pull/308) 父提交 `68bfa2f9e8b1f02c9179b01c3500b035f55c8ee0`
- [#309](https://github.com/2667598938/yanshi/pull/309) 分支 `integration/room-sharing-scopes-dec29`，候选 `1c6e4b0163742cd4e1b7b44fab45c91ee7a36f29`，树 `cfc8dfdb939b78e9f86cb1810d7a028b0c8de6f4`。26 个文件的提交差异与分支已回读。

## 当前范围

- 旧同意不自动沿用，席位保留，重新确认后只开放最低状态。兼容的学习档案接口对其他成员返回空结果，不暴露个人同步游标。本人数据不受影响。
- 复用房间成员、心跳和已校验学习记录。当前科目、当前任务标题、精确计时、个人今日和本周时长、连续天数、指定日期汇总和排行分开选择。有效期按天设置，过期自动隐藏。仅授权本房，更新校验版本，退出重入不能重放旧授权。
- 排行只取连续共学心跳与有效学习事实的交集。休息、离房、失联期间不以个人历史补齐。未接入真实扣费，未合并、发布或批准用户协议。

## 已运行

- 临时 SQLite，合成账号，`COMMERCE_ONLINE_ENABLED=false .venv/bin/python -m pytest -q app/tests/test_room_scopes.py` 在原实现上 4 项失败，修改后 4 项通过。覆盖默认字段、跨房与到期、重新确认、版本过期、隐私模式、撤销和在房计时。Ruff 检查通过。
- 前端 `vitest run tests/{room-sharing-consent,room-create-confirm,room-presence-unknown,group-incremental,group-presence,room-lifecycle}.test.js --maxWorkers=2` 6 文件 33 项通过。`npm run build` 通过，存在动态导入分包警告。未据此判定新设置表单通过端到端验收。

## 恢复入口

优先复核后端 room_scopes、room、group_incremental、group_v1、room_sharing、current_workflows、migration_consistency 和 student_workflows 暂停用例的扩展结果。继续核验 PostgreSQL 的升级与回退、前端双端操作、过期后旧页、跨设备切换与跨日边界。相关功能等待准确候选的独立审计。未验项目保持待验。
