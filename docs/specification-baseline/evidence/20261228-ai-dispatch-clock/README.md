# AI-GW-21 · 报价、派发时钟和配置锁

规范 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。直接父草稿 [#269](https://github.com/2667598938/yanshi/pull/269) 为 `3730c2647677fde653e6c0a01f47e26bda8b5067`，其代码、树、清单和基线已回读。[任务快照 1954](https://github.com/2667598938/yanshi/actions/runs/52269841324) 成功，未见项目审查或手动完整 CI，[分项记录](parent.json)。本批代码候选 `f5b53a0b8cda49cd56a3eaffa2cb23651664f9f6`。独审尚未签字，AI-GW-10 及后继依赖继续保留。

## 复现

原逻辑持有用户锁后读取 UTC 时间，再去等待配置锁。若管理员或其他用户正持有配置锁，取得锁时的日期、分钟和剩余有效期可能已经变化。原先的快照会让到期报价仍可兑换，或让工作线程取得已经过期、跨预算日的运行。

1. 固定合成时钟在前一天 23 时 59 分 59 秒，先创建免费预留或配置了供应商预算的额度扣减预留。锁定配置后将时间推进一秒。跨日后两种预留都不得派发。同日推进到排队到期时刻另测两种模式。
2. 将时钟从报价到期前一秒推进至到期时刻。旧版合成 HTTP 返回 200，修复后返回 409 / 40923，无兑换和扣减。
3. PostgreSQL 另用两个会话。一方持有配置行锁，另一方开始获取该锁，持锁方在释放前将合成时钟推进到午夜。旧版返回可派发运行，修复后拒绝。没有等待真实午夜或使用真实供应商。
4. 最终再检验整段报价有效期从取得锁后开始，以及新分钟唯一名额已经用完时不得用旧时间覆盖该计数。

## 变更边界与回退

报价、开始运行和派发领取共用取得配置锁后的时刻。路由选择和两种预算检查的内部函数明确要求调用方持有配置锁，所有调用点同步更新。保留用户锁在前，配置锁在后，网络调用在提交后。故障切换已有同一顺序。未改变时限、扣费、权限、幂等回放或数据表。

本批约束取得锁时的事务判定，不承诺上游收到字节的时刻或多台服务器时钟同步。回退需将四个服务文件一起回退并先停止受影响派发。未作生产部署、真实生成、完整 CI 或正式独审。Pillow 严格扫描和供应商材料仍见 [AI-GW-20](../20261228-ai-free-dispatch-limits/README.md)。

## 验证

环境沿用 AI-GW-20，Python 3.12.14、Pillow 已核回补、pytest-xdist 3.9.0、SQLite、隔离 PostgreSQL 17.12。以下命令在 server 目录执行，PostgreSQL 设置 AI_WALLET_TEST_DATABASE_URL，SQLite 不设置该变量。

```sh
# 前两次为初始 6 例，原版与修复版均在 PostgreSQL 运行
python -m pytest -q -n 3 --tb=short app/tests/test_ai_dispatch_clock.py
# 最终 8 例及相关回归
python -m pytest -q -n 3 --tb=line app/tests/test_ai_{dispatch_clock,free_dispatch,supplier_budget,gateway_failover,wallet_statement_regression}.py
python -m pytest -q --tb=short app/tests/test_ai_{dispatch_clock,isolated_wallet}.py -k 'clock or quote or expir or cancel'
```

[输出节选](test-results.txt)中原版 PostgreSQL 6 失败，修复版同组 6 通过。最终 PostgreSQL 73 通过、8 警告，SQLite 28 通过、1 个 PostgreSQL 专用用例条件跳过、50 未选。范围有重叠。Ruff 与格式检查覆盖本批五个 Python 文件。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py'、git diff --check，静态队列及 28 项管理测试通过。
