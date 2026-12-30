# 研时开发交接 · #382 至 #384

截至 2026-12-29 17:53:32 UTC，按 Owner 指令暂停开发。三份代码均已通过 lwb 推送，PR 为草稿。没有改动 main、dev 的分支指针、保护设置或生产环境。

## 接手位置

最终代码分支为 `integration/backup-records-196`。从 #381 的 `3125afe9d03de7528e73e0b90059928f46456bee` 依次接入三个修复。#384 已包含前两次修复，避免重复合并。当前交接分支 `docs/acceptance-382-384` 只保存文档和队列状态。

| 候选 | 源提交 | 变更 | 验收入口 |
| --- | --- | --- | --- |
| [#382](https://github.com/2667598938/yanshi/pull/382) | [`76d3c29951fd9bfe1fd764ab7307761fd505669b`](https://github.com/2667598938/yanshi/commit/76d3c29951fd9bfe1fd764ab7307761fd505669b) | 资料预览校验和历史待发恢复 | [CI](https://github.com/2667598938/yanshi/actions/runs/52576007533) · [PostgreSQL migrations](https://github.com/2667598938/yanshi/actions/runs/52576007110) · [R1 identity acceptance](https://github.com/2667598938/yanshi/actions/runs/52576007087) |
| [#383](https://github.com/2667598938/yanshi/pull/383) | [`a6ad756bc5b67756e27fa0cee7466b173bb5d9d8`](https://github.com/2667598938/yanshi/commit/a6ad756bc5b67756e27fa0cee7466b173bb5d9d8) | 按校验结果导入学习偏好，确认修正后再同步 | [PostgreSQL migrations](https://github.com/2667598938/yanshi/actions/runs/52577020372) · [R1 identity acceptance](https://github.com/2667598938/yanshi/actions/runs/52577020414) · [CI](https://github.com/2667598938/yanshi/actions/runs/52577020328) |
| [#384](https://github.com/2667598938/yanshi/pull/384) | [`cffbece5e7f27e6780b523da4339adb27d8bf4db`](https://github.com/2667598938/yanshi/commit/cffbece5e7f27e6780b523da4339adb27d8bf4db) | 任务和时间节点校验，逐项修正已拒绝的日期 | [CI](https://github.com/2667598938/yanshi/actions/runs/52578051266) · [PostgreSQL migrations](https://github.com/2667598938/yanshi/actions/runs/52578051236) · [R1 identity acceptance](https://github.com/2667598938/yanshi/actions/runs/52578051218) |

三个合并测试提交均以 dev `0cba3b48ce2f21dc10acdb94790eb444354931ce` 为第一父提交，Git 树与各自源提交一致。合并提交、树、变更文件、作业编号和回读时间见 [交接台账](HANDOFF-REGISTER.json) 的 `current_checkpoint.integration_checks`。

## 已验证的行为

- 旧版备份中的无效考试日期、超长空白前缀寄语和无效截止日分别复现过整批 400。新版拒绝无效日期，寄语使用规范化后的文字。三个原用例中的正常任务均可回读。
- 历史未确认批次按原操作号重放。明确拒绝并核对本机版本后，问题记录留在本机，其他记录可继续。进入“我的”数据页核对并修正。390 和 1280 像素的 Chromium 均已复验三种错误同批、刷新、分别修正和服务端回读。对无法识别的混合错误及并存副本仍保留原数据，不擅自裁决。
- 本地前端 Node 5 项及 Vitest 1392 项通过，默认跳过的管理员浏览器单跑通过。22 个文件的 331 项专项与全套有重叠。全量格式检查、生产构建和 Ruff 通过。
- SQLite 同步接口和浏览器 13 项、隔离 PostgreSQL 同步与浏览器 36 项、备份恢复及兼容性等 38 项通过。双账号回读通过，离线重开保留 7 类 14 条副本，双窗口资料并发 40 轮未丢失修改。401 条历史录分的分页、失败重试、第三次录分与旧积分在两个宽度均通过。
- GitHub 三份候选的 PostgreSQL 迁移、R1 身份、容器、隔离钱包与浏览器、格式、前端、依赖审计和协作规则通过。#384 的身份 73 项、钱包 5 项、浏览器 25 项及管理员浏览器 1 项通过。

## 暂停时未完成的事项

1. 三份主 CI 均为 6/7，后端全量还在运行。恢复时先按上表链接核对 SHA、运行尝试、所有作业和跳过项，更新台账。若出现失败先定位首个失败步骤。不要将此快照视作全量通过。
2. 额外的本地 PostgreSQL 扩展套件因暂停主动中止，JUnit 已记录 93 项，未产生整套通过结论。下次从下方命令重跑。额外的本地 S3 模拟中断恢复及两个保留对象用例未计入通过数，模拟服务不能代替 #356 的真实对象存储验收。
3. 三份 PR 尚无独立审查。main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，分支摘要显示受保护，但必需检查列表为空，详细保护接口返回 403。继续保留 #343 合并门禁。#322 无版本老客户端、#354 和 #355 真机复验、#367 目标环境备份与回退仍须单独核实。没有生产发布授权的推定。
4. 未收到恢复指令前不领取新任务。恢复时读取 [中央队列](FOUR-CODEX-QUEUE.json) 和开发入口，刷新远端再确认执行范围。

## 复验命令

在 #384 的干净检出中使用项目锁定依赖及隔离测试环境，先构建 web/dist。下列命令从仓库根目录执行，浏览器按 CI 配置本地 Chromium。

```bash
(cd web && npm run build && npm test)
(cd server && python -m scripts.check_paper_history)
bash server/scripts/check_postgres_room_migration.sh --browser \
  app/tests/test_sync.py app/tests/test_preferences.py app/tests/test_preferences_contract.py \
  -k 'test_goal_school_and_exam_survive_account_switch or test_sync or test_preferences'
bash server/scripts/check_postgres_room_migration.sh --runtime \
  app/tests/test_sync.py app/tests/test_sync_conflict.py app/tests/test_sync_cursor.py \
  app/tests/test_onboarding_register.py app/tests/test_profile_goal_input.py \
  app/tests/test_mistake_reasons.py app/tests/test_order_coupons.py \
  app/tests/test_attachment_retention.py app/tests/test_preferences.py \
  app/tests/test_preferences_contract.py app/tests/test_schools.py
```

最后一条命令覆盖仓库内扩展用例。三项外部模拟对象存储用例需要原隔离夹具，未包含在该命令中。
