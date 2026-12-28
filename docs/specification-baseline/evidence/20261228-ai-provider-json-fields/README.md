# AI-GW-25 · 拒绝供应商响应中重复的 JSON 字段

规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，授权 AUTH-AI-STACK-20261228。直接父草稿 [#273](https://github.com/2667598938/yanshi/pull/273) 的交付头为 `90de64f915438a76336794623e9fad093cfec54f`，本批代码候选 `ac8db5f0ef1e3f42190841fcf3a321247ab82f16`。[父提交回读](parent.json)含代码、交付、树和证据清单摘要。任务快照 1958 成功。未见该头完整手动 CI 或正式独审。#259 和后继卡仍有审查门禁。

## 复现与处理

旧版 JSON 解析保留同名字段的最后一个值。测试夹具对本机 TLS 返回的字节做定向替换，先声明 5000 个输出 Token，再声明 3 个。两次字段名解码后相同，其中一个含 Unicode 转义。普通额度钱包和免费原生流式都错误返回 done。两类协议的文本和流式探测对两个不同的 model 也都采用后者。内嵌工具参数重复 result 时，后者让探测错误成功。七个反例在修复前均失败。

同一对象内核对解码后的字段名，不跨对象或跨帧去重。新增 HTTP 400 诊断反例，重复代码不能决定错误细分。测试继续检查单次出站、同键回放、保留预留、临时正文丢弃、同渠道与唯一请求 ID 关联零金额合成账单。关联后实际 Token 仍未知。

普通响应、模型目录与流式事件的单个 JSON 对象若有重复字段，视为无法解析，沿用协议错误路径。嵌套对象及转义后相同的键同样处理。不同对象或事件可重复使用字段名。管理员工具探测不接受同一参数对象内的重复键。错误正文有重复字段时只保留通用 HTTP 错误及可核实的响应头，不把原文写入诊断。受影响请求不结算、不自动重发，已发送成本继续待核。

天翼历史异常按 AI-GW-16 的离线脚本复现，输出 SHA-256 为 `f22aa7385d604a1969679546084ee02a7222bfa3eb256a33ef7c540e346bbdcf`，与原 offline.json 相同。保留 258/256 截断，未调整上限。
## 本地验证

环境为 Python 3.12.14，pytest-xdist 3.9.0，SQLite 与隔离 PostgreSQL 17.12。以下命令在 server 运行，默认不设置钱包测试库。PostgreSQL 钱包测试使用 AI_WALLET_TEST_DATABASE_URL 指向禁用网络的临时容器，通过 Unix 套接字访问。回归只用合成数据和本机测试夹具。

```sh
# 先用原实现复现七项，再增加 HTTP 400 诊断回归
python -m pytest -q --tb=line -n 3 app/tests/test_ai_provider_json.py
# 修复后 SQLite
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{provider_json,request_references,provider_failure_evidence,protocol_contract,usage_consistency,cumulative_usage,platform_gateway}.py
# PostgreSQL
python -m pytest -q --tb=line app/tests/test_ai_{provider_json,request_references}.py
PYTHONPATH=. python ../docs/specification-baseline/evidence/20261228-ai-teleai-contract/verify_contract.py
```

[测试节选和退出码](test-results.txt)。原版 7 项反例失败。修复后 SQLite 149 项通过、10 条警告，PostgreSQL 17 项通过、1 条警告。各轮覆盖有重叠，不相加。变更的 Python 文件通过 Ruff 及格式检查。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py'、git diff --check，队列与管理测试 28 项通过。

未使用业务凭据、重发历史失败、调用真实生成、修改收费、合并或部署。未取得发布放行，不补造历史账单。无迁移，回退前需暂停受影响的调用。复核管理员探测的预算时间、用量概览和渠道分钟计数，尤其 UTC 午夜。继续保留 #259 审查、Pillow 严格扫描和供应商实扣阻塞。
