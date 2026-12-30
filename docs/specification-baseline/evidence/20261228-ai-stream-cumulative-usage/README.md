# AI-GW-23 · Anthropic 流式累计用量

本批沿用 AUTH-AI-STACK-20261228，规范 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。直接父草稿 [#271](https://github.com/2667598938/yanshi/pull/271) 的交付头为 `4c7407b1d85fb1656261d9cb819e4c9c520722a7`，本批代码候选 `0ecde845f7e9d8d60aaad9775bbcceacf3e2bc6e`。[父提交回读](parent.json)记录了代码与交付 SHA、证据摘要和任务快照 1956 成功。未见该头完整手动 CI，#259 及后继卡未取得正式独审，候选继续阻塞。

## 协议和复现

2026-12-28 10:00:34 UTC 访问 [Anthropic 官方流式说明](https://platform.claude.com/docs/en/build-with-claude/streaming)，页面 SHA-256 为 `dfc76a707745f9129740f02c225952493e0eca882051a252af5ac2fe4d38bb73`。其中明确 message_delta 的 usage 是累计计数。此处只核验已支持的文本流协议，不能推断天翼图片支持或具体渠道计价。

- 原逻辑用末帧字段直接覆盖首帧。输入、输出、缓存读取和缓存创建四种计数倒退，或字段出现布尔值、负数、字符串，前后矛盾可能被覆盖。八个解析反例失败。保留省略、相等、增长三项通过的边界。
- 在本机 TLS 合成环境模拟首选渠道因 DNS 失败而确认未发送，备用渠道返回 Messages。缓存读取量从 5 降为 0，原实现返回 done。修复后不结算，返回 usage_unverified，临时正文丢弃，不落入正式回答。同键回放收据相同，合计上游只收到一次。
- 校验同时出现的四项计数是否为非负整数且不递减。相等或增长的最终值只计一次，未重报的可选字段沿用原值。沿用协议对最终输出量的要求。
- 错误渠道的同名请求无法关联，真实发送所用的合成备用渠道和请求引用能关联零金额夹具。此后 Token 用量仍未知，免费预留仍在。没有获取或补造真实费用。未使用业务密钥、生成或重试真实请求、改变用户收费规则、合并或部署。无迁移，回退前应暂停相关派发。Pillow 严格审计、天翼说明及 678 异名映射仍待解决。

## 测试

沿用 [AI-GW-20 测试环境](../20261228-ai-free-dispatch-limits/README.md)，Python 3.12.14、pytest-xdist 3.9.0。以下在 server 运行，SQLite 不设置钱包测试数据库地址，PostgreSQL 17.12 使用无网络临时容器与 Unix 套接字。原版只加入夹具与回归用例。

```sh
# 原版 SQLite
python -m pytest -q --tb=line app/tests/test_ai_cumulative_usage.py
# 候选 SQLite
python -m pytest -q -n 3 --tb=short app/tests/test_ai_{cumulative_usage,usage_consistency,protocol_contract,provider_failure_evidence,platform_gateway,gateway_failover,isolated_wallet}.py -k 'cumulative or usage or reasoning or anthropic or stream or native or cross_protocol or fallback'
# 候选 PostgreSQL 设置 AI_WALLET_TEST_DATABASE_URL
python -m pytest -q --tb=short app/tests/test_ai_{cumulative_usage,usage_consistency}.py app/tests/test_ai_gateway_failover.py::test_cross_protocol_fallback_translates_once_for_target_and_keeps_one_receipt
# 取消数据库变量后运行后端 AI 文件集
python -m pytest -q -n 4 --tb=line -rs app/tests/test_ai*.py
```

[退出码及输出节选](test-results.txt)记录原版 9 项失败、3 项通过，修复后 SQLite 定向 97 项通过、4 条警告，PostgreSQL 29 项通过、1 条警告。后端 32 个 `test_ai*.py` 文件中 443 项通过、4 项按 PostgreSQL 条件跳过、15 条警告。跳过的四项在同一候选上分组使用 PostgreSQL 复测通过。各轮存在重叠，不累计。

### 并发、回补及代码质量复验

```sh
# PostgreSQL 钱包数据库
python -m pytest -q --tb=line app/tests/test_ai_dispatch_clock.py::test_postgres_worker_waiting_on_configuration_cannot_dispatch_yesterdays_hold app/tests/test_ai_wallet_statement_regression.py::test_postgres_cancellation_and_late_reference_use_the_same_lock_order
# 另一空库 yanshi_ai_quotas_synthetic 的 DATABASE_URL 和 YANSHI_TEST_POSTGRES_URL 使用同一 Unix 套接字
python -m alembic upgrade head
python -m pytest -q --tb=line app/tests/test_ai_free_quota_postgres.py
# 不设置上述数据库变量
python -I scripts/pillow_backport.py verify
python -m pip check
python -m pytest -q --tb=line app/tests/test_pillow_backport.py app/tests/test_ai_multimodal.py app/tests/test_attachment.py app/tests/test_deployment_compatibility.py
```

- 配置锁等待跨日、取消与迟到的请求引用在两种预算条件下的锁顺序，3 项通过。临时库迁移到 051e0f7d3c86，最后一个免费名额的双会话竞争 1 项通过。两个 PostgreSQL 17.12 测试容器均禁用网络。
- 原生扩展核验 SHA-256 为 `d426f562f957a9749c98a16ba69f812e7663b2b418139377a8199124d4c4a0ae`，pip check 通过，图片、附件、兼容性及回补 26 项通过。锁文件及严格扫描规则未改，仍沿用 [AI-GW-20 严格扫描的失败结论](../20261228-ai-free-dispatch-limits/pip-audit.json)。
- 自 #268 以来 11 个 Python 变更文件通过 Ruff 检查及格式检查。仓库根目录运行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py' 和 git diff --check。静态队列和 28 项管理测试通过。未运行完整远端 CI，未代签。
