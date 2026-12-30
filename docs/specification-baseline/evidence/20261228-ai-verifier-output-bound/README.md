# AI-GW-27 · 调试前核对模型实际请求上限

规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，授权 AUTH-AI-STACK-20261228。直接父草稿 [#275](https://github.com/2667598938/yanshi/pull/275) 的交付头为 `28654a3d72e5d0ed9b10eeca5073fc55a386b38d`，本批代码候选 `e3f84f0d76adcd2d321d9b1a0edce403352ef387`。[父提交回读](parent.json)含代码、交付、树和证据清单摘要。任务快照 1960 成功。未见该头完整手动 CI 或正式独审。#259 和后继卡仍有审查门禁。

## 复现与处理

诊断脚本入口对任务 limit 只允许 32 至 256。旧版先生成一份估算请求，再调用适配器重新生成实际请求。固定模板可能大于任务上限。用禁止发送的替身复现了四个越界组合，分别为 Anthropic 推理 1152 对 256、OpenAI 兼容推理 256 对 128，以及两个协议工具 96 对 32 或 95。四次在原版均到达发送函数，替身立即中断，没有真实网络出站。

改为在 SDK 转换完成后核对将要发送的那份请求。只改命令行调试器与测试，不改平台钱包、管理员预算、供应商协议或模型别名。对缺少、同时包含两个上限字段、值为零或布尔的转换结果也做了负向验证。

显式调试脚本对生成类任务按实际渲染的 max_tokens 或 max_completion_tokens 校验任务上限。固定模板超过授权上限时输出 not_run、not_sent、probe_limit_exceeded，并分别留存 requested_output_limit 与 rendered_output_limit，不发送、不抬高限额、不静默换模型。已渲染并进入正常请求流程时，HTTP 或模型核对失败也可记录 effective_output_limit。管理员和普通用户业务 API 不变。

## 逐模型对照

[模型、协议与失败阶段](MODEL-CHECKS.md)单列历史实测、本机合成对照与实际转换出的请求参数。离线脚本初版使用 .invalid 被前缀校验拒绝，改用仓库的示例主机并在网络层之前截断，保留 DNS 和连接阻断断言。21 组转换两次输出逐字一致，SHA-256 为 `5bdc5d2334b8d2201660024774d53bcf87d657027ce77e957476a54e060771df`。完整请求体、凭据和用户内容均不导出。
## 本地验证

环境为 Python 3.12.14，pytest-xdist 3.9.0，SQLite 与隔离 PostgreSQL 17.12。以下命令在 server 运行，默认不设置钱包测试库。PostgreSQL 钱包测试使用 AI_WALLET_TEST_DATABASE_URL 指向禁用网络的临时容器，通过 Unix 套接字访问。回归只用合成数据和本机测试夹具。

```sh
# 首次反例与定向复测，后续扩展本地 TLS 组合
python -m pytest -q --tb=line app/tests/test_ai_provider_verifier.py
# 最终回归
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{provider_verifier,provider_json,litellm,model_identity,protocol_contract,provider_failure_evidence,usage_consistency,cumulative_usage,request_references}.py
d=../docs/specification-baseline/evidence/20261228-ai-verifier-output-bound
PYTHONPATH=. python "$d/capture_models.py" > "$REPORT"
cmp "$REPORT" "$d/models.json"
```

[测试节选和退出码](test-results.txt)。原版 4 项失败、11 项通过。修正后定向 15 项通过，扩展至 29 项通过，最终 168 项通过、4 条警告。21 组请求参数离线核验，无实际供应商调用。各轮覆盖有重叠，不相加。变更的 Python 文件通过 Ruff 及格式检查。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py'、git diff --check，队列与管理测试 28 项通过。

未使用业务凭据、重发历史失败、调用真实生成、修改收费、合并或部署。未取得发布放行，不补造历史账单。无迁移，回退前需暂停受影响的调用。先回读本轮交付、#259 独审和完整手动 CI。按分册核对同一模型、协议与实际参数，继续验证单回答请求的候选数量和序号。保留天翼超限、图片支持、678 映射和实际账单门禁。
