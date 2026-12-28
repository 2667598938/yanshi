# AI-GW-24 · 阻止冲突请求 ID 关联供应商账单

规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，授权 AUTH-AI-STACK-20261228。直接父草稿 [#272](https://github.com/2667598938/yanshi/pull/272) 的交付头为 `1e14fd5696601bee0381fb7588a3e7a28900f885`，本批代码候选 `6dba9d3d6741ea2262d3fdeca1e5016353821332`。[父提交回读](parent.json)含代码、交付、树和证据清单摘要。任务快照 1957 成功。未见该头完整手动 CI 或正式独审。#259 和后继卡仍有审查门禁。

## 复现与处理

本机 TLS 服务同时返回 Request-ID 为 case-A 和 X-Request-Id 为 case-a。旧版按头名优先级取前者，额度钱包与免费原生流式均接受仅使用前者的合成零账单，返回 matched_no_estimate。普通和流式管理员探测出现 HTTP 503 时也记录了单方面的标识。另有仅一个头格式合法时的反例。修正后两条不一致的引用都不能匹配，预留继续占用，预算无余量时下一笔出站被阻止。同键回放没有再次请求。保留了单独的备用头、两个值完全相同、同名重复冲突、没有标识的边界。

普通 JSON 和原生 SSE 在响应头回调前共同核对 request-id 与 x-request-id。只提供一项时按既有规则过滤。两项同时提供时须逐字符一致，区分大小写。若不一致，成功和失败响应都不记录供应商请求 ID，不从正文补取。账单保持未匹配，已发送的成本仍待核实。用量核验、用户收据与原有扣减规则不变。

## 复查外部门禁

- [远端回读](remote.json)覆盖 #255 至 #272，按 pull_request、workflow_dispatch 和 push 分查。24 条网关引用未前进。#259 仍需对 1a0db557f79f4d9123319dd027653060405f45b6 正式独审。#268 的 CI 725 四项成功，后端依赖审计失败。默认 gh 身份返回 403，通过仓库 GitHub 连接复核。该连接未提供新 workflow_dispatch 入口，未改动保护设置。
- [官方页面与审计摘要](public.json)中 PyPI、Pillow 官方发布均为 13.0.0。直读发布 API 返回 403，改用 GitHub 连接核实。初次临时摘要路径错误，重取公开资料后留档。OSV 仍未列修复版本。锁文件 83 个依赖只命中 Pillow 的 CVE-2026-137940，严格扫描退出 1，原文摘要与 [AI-GW-20 报告](../20261228-ai-free-dispatch-limits/pip-audit.json)一致。原生回补与 pip check 通过，发布阻塞未解。
- 对照上一次留存的天翼公开页，Chat Completions 仍标明 max_completion_tokens 含推理，258/256 不重发。Xing4.0-29B-A4B 的 json_schema 表格改为支持，紧随的说明仍写不支持，本批不据此新增能力。Messages 页调整了模型名大小写说明，未确认图片支持或 400 原因。Xing-VL2.0 专页可见正文未变。
- [678 对照](catalog.json)仍为 44 个 ID 一致。无渠道和时段限定的异名映射，无可靠的逐笔脱敏实付组合。历史成本未知，腾讯未核实权益不生成。
## 本地验证

环境为 Python 3.12.14，pytest-xdist 3.9.0，SQLite 与隔离 PostgreSQL 17.12。以下命令在 server 运行，默认不设置钱包测试库。PostgreSQL 钱包测试使用 AI_WALLET_TEST_DATABASE_URL 指向禁用网络的临时容器，通过 Unix 套接字访问。回归只用合成数据和本机测试夹具。

```sh
# 原版加入测试
python -m pytest -q --tb=line -n 3 app/tests/test_ai_request_references.py
# 修复后 SQLite
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{request_references,wallet_statements,provider_failure_evidence,gateway_controls,protocol_contract,wallet_statement_regression}.py
# PostgreSQL
python -m pytest -q --tb=line app/tests/test_ai_{request_references,wallet_statement_regression}.py
# 回补和独立严格扫描
python -I scripts/pillow_backport.py verify
python -m pip check
python -m pip_audit -r requirements.lock --progress-spinner off --format json -o "$REPORT"
```

[测试节选和退出码](test-results.txt)。原版 5 项失败、4 项通过。修复后 SQLite 84 项通过、2 项 PostgreSQL 条件跳过、8 条警告。PostgreSQL 17 项通过、5 条警告，覆盖上述两项。各轮覆盖有重叠，不相加。变更的 Python 文件通过 Ruff 及格式检查。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py'、git diff --check，队列与管理测试 28 项通过。

未使用业务凭据、重发历史失败、调用真实生成、修改收费、合并或部署。未取得发布放行，不补造历史账单。无迁移，回退前需暂停受影响的调用。检查上游返回重复字段时，用量、模型和账单能否被后出现的值覆盖。继续核查独审、完整手动 CI 和 Pillow 官方修复版。
