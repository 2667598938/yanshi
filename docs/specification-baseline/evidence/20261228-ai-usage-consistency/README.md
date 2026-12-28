# AI-GW-22 · 矛盾用量与对账

直接父草稿 [#270](https://github.com/2667598938/yanshi/pull/270) 的交付 SHA 为 `97a209ccaad6bb9e665ced26146963647ec7b3af`。代码候选 `55027129fb70799c99a545d00c29c648da509e6a`。规范 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。[父提交与摘要回读](parent.json)显示任务快照 1955 成功，未见完整手动 CI 或正式独审。AUTH-AI-STACK-20261228 范围内的串行整改。保留 #259 和后继卡的审查门禁。

## 复现

本机 TLS 合成供应商分别返回输入 10、输出 3，附以下任一矛盾信息。

- 总量 999，与 13 不同。
- 缓存命中 11，超过输入 10。
- 推理 4，超过输出 3。

旧版额度扣减文本和免费原生流式均返回 done。另有 7 个普通探测反例，包括非整数总量、布尔或负数分项、格式异常等。合计 13 个反例失败，两个相容边界通过。缺少可选总计的合规用量仍可用，缓存与输入相等、推理与输出相等均不重复相加。

## 处理及限制

- 普通文本和原生流式共用相同的供应商计数检查。存在矛盾时返回未知用量，沿用钱包 usage_unverified。普通回答没有正文交付，流式临时内容要求丢弃，均不持久化答案或扣减用户额度。同键回放不重发。
- 已发出的请求继续占用成本预留。合成账单按原渠道和安全请求 ID 关联，金额 0 仅验证零账单语义。匹配后仍不推断用量或用户扣减。免费 Token 不因账单匹配而释放。
- 探测诊断保留过滤后的供应商计数，不复用作钱包核验。中间版先查总量，导致输出 33 超过上限 32 且报告总量 12 时丢失 truncated 标记。新增反例复现后恢复已知超限的优先级，保留原观测。天翼 258/256 离线回放与 AI-GW-16 文件逐字相同，SHA-256 为 `f22aa7385d604a1969679546084ee02a7222bfa3eb256a33ef7c540e346bbdcf`。三种配置均未抬高上限。
- 仅适用 OpenAI 兼容协议的可核计数。未改变 Anthropic 缓存、用户费率、网络出口、模型别名、授权和账本。无迁移，回退前应先暂停受影响的调用。未重发历史失败或调用真实供应商，实扣、腾讯权益、Pillow 告警及正式独审继续保留。未合并或部署。

## 验证

环境同 AI-GW-20。以下命令在 server 执行，按注释为 PostgreSQL 设置 AI_WALLET_TEST_DATABASE_URL。其余使用 SQLite 和本地 TLS。未在本轮跑前端或全仓 CI。

```sh
python -m pytest -q -n 3 --tb=line app/tests/test_ai_usage_consistency.py
python -m pytest -q -n 3 --tb=short app/tests/test_ai_{usage_consistency,protocol_contract,provider_failure_evidence,provider_verifier,litellm,platform_gateway}.py
# PostgreSQL 中间版
python -m pytest -q --tb=short app/tests/test_ai_{usage_consistency,supplier_budget,wallet_statements,isolated_wallet}.py -k 'usage or zero_bill or unverified or unknown or late_provider_header'
python -m pytest -q --tb=line app/tests/test_ai_usage_consistency.py -k known_probe_overrun
# SQLite 最终版
python -m pytest -q -n 3 --tb=line app/tests/test_ai_{usage_consistency,protocol_contract,provider_failure_evidence,provider_verifier,litellm,platform_gateway}.py
# PostgreSQL 最终版
python -m pytest -q --tb=line app/tests/test_ai_usage_consistency.py
PYTHONPATH=. python ../docs/specification-baseline/evidence/20261228-ai-teleai-contract/verify_contract.py
```

[测试节选及退出码](test-results.txt)保留首轮失败、首修 137 项 SQLite 通过和 PostgreSQL 定向 31 项通过、超限优先级反例 1 项失败。最终 SQLite 138 项通过、10 警告，PostgreSQL 16 项通过、1 警告。各轮范围重叠不相加。四个 Python 文件的 Ruff 检查及格式通过。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py' 及 git diff --check。静态队列和 28 项管理测试通过。
