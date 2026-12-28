# 管理员探测与账单证据

AI-GW-09 在独立分支 `integration/ai-gateway-probe-audit-dec28` 接续 #257 的 `801ad200c0f4d90f83c1225d59ae84e9ab46a093`。规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。原始需求、逐项验证和工作顺序见[交接指令](../../../ai-sprint/20261207/GATEWAY-HANDOFF.md)。

## 核查与处理

1. 在原实现上给本地 TLS 服务设置安全的请求标识，分别让普通文本和工具探测返回 429、403。两条记录的请求 ID 均为空。原生 SSE 已在解析正文前保存响应头。普通探测改用现有 HTTP 回调和格式、长度及凭据过滤，失败也能按同一渠道下的安全请求 ID 关联账单，无需重新生成。没有据此推断用量或实扣。
2. 管理员探测既有策略允许检查供应商别名，钱包对明确的模型替换拒绝交付。沿用此区别，在探测、日志、用量响应和界面补齐请求与返回模型。复用钱包的快照比较函数，缺少可比较标识时返回未知。模型原始 ID 在当前更新合同内不可编辑，历史通过外连接读取，保留缺失或已退役的记录。补足权限、限流等错误的固定提示，不回显供应商正文。
3. 核对配置和测试后更正[接口合同](../../../ai-sprint/20261207/API-CONTRACT.md)。开关控制钱包入口，未配置正式价目时仍有固定费率回退。未修改开关、授权、出站、费率或部署配置。

## 本地测试

在 server 目录运行以下用例。新增或扩展的 7 个场景在修复前失败，覆盖两种协议、失败请求关联零账单、危险标识过滤、账单重放、两个历史入口的访问控制、日期快照及不同模型。修改后定向回归 99 项通过，10 条警告，耗时 65.29 秒。

```bash
python -m pytest -q --tb=short -n 3 app/tests/test_ai_{gateway_controls,platform_gateway,litellm,model_identity,stream_reliability}.py app/tests/test_ai_isolated_wallet.py::test_wallet_quote_and_run_follow_the_switch_in_every_environment
```

web 目录运行 `npm test -- --maxWorkers=2`，Node 5 项、Vitest 832 项通过，默认跳过的 1 项浏览器测试另跑。运行 `npm run build` 通过，存在原有动态导入警告。显式设置 AI_ADMIN_BROWSER、AI_ADMIN_CHROMIUM 和 AI_ADMIN_PYTHON 运行 `npx vitest run tests/ai-admin-browser.test.js`，1280 与 390 像素下通过。变更文件通过 Ruff 检查和格式核验及 Prettier。无数据库结构变动。

本批使用本地合成数据。没有向真实供应商发起调用。真实计费、生产网络、独立审计和既有 Pillow 安全告警仍待核验。未合并或部署。
