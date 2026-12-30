# AI-GW-26 · 统一管理员探测的 UTC 预算日和计数时刻

规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，授权 AUTH-AI-STACK-20261228。直接父草稿 [#274](https://github.com/2667598938/yanshi/pull/274) 的交付头为 `411c684dc8455dabc6dca5cd3f93b9b01f22b8ae`，本批代码候选 `8fa20e52f2f9ee6d9ada1d9db02525e4ef541819`。[父提交回读](parent.json)含代码、交付、树和证据清单摘要。任务快照 1959 成功。未见该头完整手动 CI 或正式独审。#259 和后继卡仍有审查门禁。

## 复现与处理

原来管理员探测先按一次取时占用渠道分钟名额，再独立读取预算时间，入库还会取默认时间。测试在准入时固定为 UTC 午夜前一微秒，进入预算查询后推进合成时钟。旧版的预算时刻与渠道记录不一致。另一个反例把次日零点的一条异币种、估算超预留的记录放入测试库。旧版当日预算计数为 1，概览同期计数为 0。两个反例都在 PostgreSQL 复现。

本批统一使用配置锁内的准入时刻，日统计使用与概览相同的左闭右开区间。测试覆盖昨日、今日零点及次日零点。每天最多一次时，午夜前后各一次合法探测可以发送，第二天的下一次返回 42921，上游只收到两次。保留当日超预留的暂停判定。不会重写历史行或修改限额。

管理员探测在持有配置锁时取得一个 UTC 准入时刻，渠道分钟计数、预算核查和探测记录创建时间共用该时刻。探测次数、预留、币种差异及估算超额按当日零点至次日零点前统计。账单超额仍按首次匹配审计的 UTC 日计算。并发中的请求继续跨日占用并发名额，响应完成时的渠道健康记录使用完成时刻。

此处按准入时刻划分预算日，不承诺上游收包时刻、多机时钟同步或生产容量。
## 本地验证

环境为 Python 3.12.14，pytest-xdist 3.9.0，SQLite 与隔离 PostgreSQL 17.12。以下命令在 server 运行，默认不设置钱包测试库。PostgreSQL 钱包测试使用 AI_WALLET_TEST_DATABASE_URL 指向禁用网络的临时容器，通过 Unix 套接字访问。回归只用合成数据和本机测试夹具。

```sh
# 原版及修复后 PostgreSQL
python -m pytest -q --tb=line -n 3 app/tests/test_ai_probe_clock.py
python -m pytest -q --tb=line -n 2 app/tests/test_ai_{probe_clock,gateway_failover,dispatch_clock}.py -k 'clock or traffic or circuit or probe'
# SQLite
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{probe_clock,gateway_controls,platform_gateway,provider_failure_evidence,gateway_failover}.py -k 'clock or attempt or probe or budget or usage or overview or traffic or statement or circuit or capability'
```

[测试节选和退出码](test-results.txt)。原版 PostgreSQL 2 项失败、2 项通过。修复后 PostgreSQL 13 项通过、3 条警告，SQLite 48 项通过、4 条警告。各轮覆盖有重叠，不相加。变更的 Python 文件通过 Ruff 及格式检查。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py'、git diff --check，队列与管理测试 28 项通过。

未使用业务凭据、重发历史失败、调用真实生成、修改收费、合并或部署。未取得发布放行，不补造历史账单。无迁移，回退前需暂停受影响的调用。验证只请求一个回答时，上游返回多项或错误序号会否误结算。继续跟踪 #259 正式审查、完整手动 CI、Pillow 修复版和供应商实扣。
