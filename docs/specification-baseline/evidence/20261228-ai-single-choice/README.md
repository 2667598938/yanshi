# AI-GW-28 单回答候选与结算

规范与 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`。代码父 [#276](https://github.com/2667598938/yanshi/pull/276) `dd456f1d86c784443f83c22751f31be2f6430612`，代码候选 `a3bff074d2970dc779483dd272f28f2cf427391b`。AUTH-AI-STACK-20261228 允许串行整改。离线对照后按用户新授权进行限定真实联调，未改变价目、用户权限、收费开关或模型映射。

## 对用户的影响

本机 TLS 夹具在单回答请求中插入另一条内容不同的回答，返回用量为输入 10、输出 3。原版取第一项，用整个响应计量，合成钱包显示 done、扣 13 单位。原生免费流的最后一帧将序号从 0 改为 false 或 0.0 也被当成正常完成，改成 1 原本就拒收。每次仅一次出站。这是测试账户的对照，不能据此推算真实损失。

修复在管理员探测、普通文本和原生流式解析中共用单候选校验。显式 index 要求整数 0，允许省略。模型核验仍先执行，管理员已知超限保留 truncated。流式保留合法空用量尾帧，不改变 Anthropic 多文本块。异常响应不交付、不进入成功结算，同键重放不二次发送，用户收据零扣且不含上游引用，丢弃临时正文。供应商成本待核，合成零账单不恢复未知 Token。钱包逻辑未改。

## 模型兼容差异

复用 [21 组离线参数](../20261228-ai-verifier-output-bound/MODEL-CHECKS.md) 与原有本机 TLS 测试，新增 [对照脚本](compare.py) 在最终请求边界拦截，禁止 DNS 与连接。见 [输出](offline.txt)。该脚本的响应均为构造样例。

- 678 的四消息正文哈希相同，正确标记相同。只变更返回 ID，deepseek-v4.1-flash:1214 通过，deepseek-v4-1-flash-1017 在研时模型核对阶段被拒，usage 未确认。后者改变了请求名内部标点，无法由快照后缀规则确认。缺少同渠道、时段的映射和计费依据，保留拦截。
- 天翼 xing4.1-preview 使用 completion_tokens_no_thinking 时普通文本关闭思考，显式思考打开。总量 256 内含推理 256 可通过，258 内含 256 被截断，未相加。省略推理分项且无推理内容时，不能证明显式思考成功。有合成推理内容时，同样的 256 可通过。未提高上限。
- xing-vl2.0 的 /v1/chat/completions 使用 image_url，/v1/messages 使用 image 的 base64 source。PNG 字节相同，后者模拟 400 未重试。专用 /aipaas/mllm/v1/telemm30b/completions 只见[文档证据](../20261228-ai-teleai-contract/README.md)，未调用。没有成功客户端的实发报文或历史 400 具体原因，不能确认是哪一字段或服务路由导致。
- 对照客户端须比对拼接后的路径、精确模型、协议、渠道、时段、上下文长度、流式与上限。仅凭 WorkBuddy、Trae 可用或前缀是否含 /v1 无法推定请求相同。不要传递凭据或原始对话。

## 复现

在 server 下使用 Python 3.12.14、哈希锁、pytest-xdist 3.9.0、Ruff 0.17.8。原版反例仅将本批测试文件置于父版本，诊断扣减时在断言前打印合成 receipt 的 debited_units、终态和调用次数。修复后复用已有重复字段测试的结算断言。分组有重叠，结果不相加。

```bash
d=../docs/specification-baseline/evidence/20261228-ai-single-choice
PYTHONPATH=. python "$d/compare.py" | diff - "$d/offline.txt"
PYTHONPATH=. python "$d/../20261228-ai-verifier-output-bound/capture_models.py" | diff - "$d/../20261228-ai-verifier-output-bound/models.json"
python -m pytest -q --tb=line app/tests/test_ai_provider_json.py -k 'ambiguous or single_answer'
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{provider_verifier,provider_json,litellm,model_identity,protocol_contract,provider_failure_evidence,usage_consistency,cumulative_usage,request_references}.py
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{wallet_statements,isolated_wallet,supplier_budget,gateway_failover,probe_clock}.py
python -m pytest -q --tb=line -n 4 -rs app/tests/test_ai*.py
# 隔离 PostgreSQL 17.12，独立钱包库与已迁移到 head 的空配额库，均只用临时 Unix 套接字
python -m pytest -q --tb=line app/tests/test_ai_{provider_json,free_quota_postgres,dispatch_clock,wallet_statement_regression}.py
```

## 门禁与回退

#259、#268、#272 至 #276 正式评审列表均空。仅 #268 查到手动 CI 725，四作业通过，依赖审计失败。制品 18037596866 摘要 0a4435a0fdd6044fbf27513f21484b8aadd30473c0d41487804467d942de6f08 与旧记录相符。任务快照不替代完整 CI。PyPI 与 Pillow 官方最新发布同为 13.0.0，[OSV](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9) 标记最后受影响版本 13.0.0，未列修复版。仅在 Linux x86_64 CPython 3.12 验证仓库回补，严格扫描仍阻塞。未重跑完整远端 CI、容器和独立依赖审计，未代签。需要撤回时关闭本草稿，保持 #276 原头，不将有歧义的响应放行至生产。

## 后续真实联调

用户在本次会话明确授权使用真实渠道和指定凭据后，运行仓库 verify_ai_provider.py，内存传入，结束后进程退出。见[脱敏结果](live.json)。候选源码干净，合成任务，无腾讯、无自动重试、无真实用户钱包请求。2026-12-28 11:00 UTC，目录 678 为 44 条、天翼 6 条。另有 9 项生成，4 通过、5 未通过。实扣未知。

- 678 这次普通、四消息长输入和流式全部返回 deepseek-v4-1-flash-1017，被模型门禁拒收。普通与长输入均 HTTP 200，分别报告 125/2、6868/13。流式未取得完整用量。与旧记录不同，不能再把差异限定为长输入。无有效请求 ID，不推断异名等价。
- 天翼 xing4.1-preview 的 OpenAI 普通和流式均 9/1 通过，Anthropic 文本 10/42 通过。显式思考 30/258，其中推理 256，仍超 256，禁止以普通文本通过替代。
- 天翼 xing-vl2.0 OpenAI 图片 79/2 通过，Anthropic 图片 400，无可用请求 ID 或诊断词。文本 Messages 可用不证明视觉 Messages 可用，保留分协议门禁。
