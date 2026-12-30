# AI-GW-29 显式思考探测

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67，父 #277 d02feba6478d4f2459c4bb24475443eadee2a778，代码 8a7cf851d0759260694d901f4388e6f6b8504ed1。沿用 AUTH-AI-STACK-20261228，用户在会话另行授权真实测试。未修改收费、权限、用户提示、生产配置或实际路由。以下是供应商层实测，未走用户钱包，实扣未知。无腾讯调用。

## 可用配置与边界

- 天翼 https://api-maas.teleai.com.cn/v1 的 xing4.1-preview，OpenAI 兼容配置 completion_tokens_no_thinking。原显式思考组合题在 #277 输出 258，推理 256。短题对照 DNS 失败未发送，确认恢复后单独测试 1+1 输出 41，推理 36。本批将配对计算写为 8*7/2+5*4/2，仍明确开启思考，限制 256。实测输入 25、输出 56、推理 51，严格核验答案 38 与推理信号。保留旧题超限，不推论复杂题总能完成。见 controls29.json、short29.json、vision29.json。
- 天翼 xing-vl2.0 在 #277 的 OpenAI 图片通过，Messages 上原图片、图片优先、512×512 合成 JPEG、纯文本均 400。图片优先和 JPEG 仅为临时诊断，未进入网关。见 vision29.json 和 routes29.json。
- 678 https://www.678api.ai/v1 的 gpt-6.2-sol 使用 OpenAI 兼容 standard，短答、流式和上下文分别 162/5、162/5、6909/13，通过。该模型独立测试，未替换用户指定的模型。见 explicit29.json。
- deepseek-v4.1-flash 改为 Messages 仍异名。deepseek-v4-flash 也返回 deepseek-v4-1-flash-1017。该完整 ID 单独请求为 503。deepseek-v4-pro 返回 gpt-6.1-sol。不能凭 HTTP 200 认定模型相同。保留拦截，按用户要求将剩余兼容排查移至项目其余开发之后。

## 本地回归

在 server 下使用 Python 3.12.14、Pillow 临时回补、pytest-xdist 3.9.0 和 Ruff 0.17.8。仅移植新测试到 #277，第一条命令原版失败 3 项，退出 1。修正后协议组 194 通过，4 警告。全量 514 通过、4 个 PostgreSQL 条件跳过、15 警告，退出 0。组间重叠。数据库专项在 #277 通过，本批不改结算数据库，未重跑专项。

```bash
python -m pytest -q --tb=line app/tests/test_ai_provider_verifier.py -k bounded_reasoning
python -m pytest -q --tb=line -n 3 app/tests/test_ai_{provider_verifier,provider_json,litellm,model_identity,protocol_contract,provider_failure_evidence,usage_consistency,cumulative_usage,request_references}.py
python -m pytest -q --tb=line -n 4 -rs app/tests/test_ai*.py
ruff check app/services/ai_providers.py app/tests/test_ai_provider_verifier.py
ruff format --check app/services/ai_providers.py app/tests/test_ai_provider_verifier.py
```

#277 任务快照 1962 通过。完整 CI、独审及 Pillow 严格审计仍未放行。回退可关闭本草稿保留 #277，不改历史头。
