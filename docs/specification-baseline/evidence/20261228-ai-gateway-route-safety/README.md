# 自动报价的备用模型与渠道校验

AI-GW-08 基于 [#256](https://github.com/2667598938/yanshi/pull/256) 的 `d822198403a4b2531c37f4083d250714b253c530`，规范基线 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。候选分支为 `integration/ai-gateway-route-safety-dec28`，独立审计待完成。

## 本批的复用判断

开源实现和许可证见[三项目评估](../20261228-ai-gateway-controls/README.md)及[已安装版本与许可核验](../20261228-ai-gateway-failover/README.md)。本批沿用 LiteLLM 1.115.1。OpenAI 兼容与 Anthropic 消息、工具和图片请求的格式转换已经能直接使用 SDK。HTTP、TLS、公网地址校验、原生 SSE 和用量核对留在研时。

当前管理员只配置一个默认模型和一个备用模型。渠道计数、半开试发资格、免费预算转移和钱包预占需要与数据库里的同一次派发保持一致。只有确认请求未发出时才可切换。试接 SDK 路由内核时，为了保留这些行为，需要额外 156 行适配代码，直接调用私有的 `litellm.rust_bridge._rust.RouterCoreHandle`，处理缓存交互、单部署的失败阈值以及计数失败时的拒绝逻辑。试接代码已撤下，试验结果不计入本次验收。沿用现有数据库限流、熔断与主备路由，不新增代理、Redis 或依赖。若日后出现多个同价部署的负载均衡需求，再评估公开路由接口与事务的兼容性。

## 复现和修复

在父提交上添加测试，先以自动模式给主模型报价，再分别新增备用、替换备用、轮换备用凭据并重新发布。模拟主渠道首次 DNS 查询失败。三个测试都复现了旧报价使用新备用成功生成的问题，预期为拒绝切换。原因是创建运行时用当前目录的路由覆盖了报价记录。

- `ai_routing.select_model` 在自动选择主模型时保存授权备用的模型版本和渠道版本。沿用现有策略 JSON，仅增加内部数字字段。报价不占用渠道次数，不记录明文凭据。
- `ai_wallet.begin_run` 保留报价时的路由。无报价调用在创建运行时确定路由。当前选中模型发生变化仍拒绝原报价。仅移除备用时，健康主模型可继续服务。
- `switch_before_send` 在配置锁内读取一次授权目录，检查两端的文本权限、路由和版本，再沿用费用、流式能力、预算和限流校验。升级前缺少备用版本的报价不能触发切换。未发送且无法切换时释放预占。指定模型、发送状态不明、已出站或已交付部分内容时禁止自动改投。
- [接口合同](../../../ai-sprint/20261207/API-CONTRACT.md)保持现有请求和响应结构。更新根目录与后端 README 中已过时的个人凭据配置说明。

## 验收范围

1. 三个复现用例修复后全部通过。另测仅修改模型、仅修改渠道限流策略、旧报价缺少版本、移除备用但主模型可用，以及主渠道 DNS 查询期间撤回主或备授权。合计新增 9 个用例。涉及新配置的用例先验证旧报价未发出生成请求、扣费和剩余预占均为零，再验证重新报价后备用只收到一次请求。
2. 后端相关 11 个测试文件共 191 项通过。第一次运行 188 项通过，23 条警告，耗时 171.39 秒。最后新增的 3 项单独通过，最终采集 191 项。以 PostgreSQL 16.16 单独复测故障切换文件，原 18 项与追加 3 项均通过，和上述用例重叠。未对最终版本重跑后端全库。所有账户、DNS 故障与 TLS 服务均为本地合成环境。
3. SQLite 和 PostgreSQL 分别执行 Alembic 升到 head、check、降至 `62cd8e4af091`、重新升级、check。均回到 `6b2f53ce84bd`，无模型差异，SQLite 完整性和外键检查通过。本次不增加迁移。
4. 前端源码未变。web 下 `npm test -- --maxWorkers=2` 的 Node 5 项、Vitest 832 项通过，默认跳过的管理员 Chromium 用例另行启用后通过。`npm run build` 成功，仍有既有动态导入警告。本地 Chromium 另以 1280 和 390 像素宽度验证自动报价、主渠道首次 DNS 失败、备用单次原生 SSE、页面显示备用模型和免费收据。
5. 变更 Python 文件通过 Ruff 规则和格式检查。锁定安装的 91 个包通过 `uv pip check`。本批未改变依赖。锁文件审计仍报告已有的 [Pillow 13.0.0 告警 CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)，审计时未列修复版本。保留升级复核事项。

### 后端复测命令

在 server 目录使用锁定环境，`YANSHI_TEST_POSTGRES_URL` 指向已迁移且独立的合成测试库，`AI_WALLET_TEST_DATABASE_URL` 只在第二次复测时注入。第二次复测仅执行故障切换文件。

```sh
python -m pytest -q -n 4 --tb=short app/tests/test_ai_{gateway_failover,gateway_controls,litellm,isolated_wallet,platform_gateway,model_identity,stream_reliability,free_quota_postgres,history_branches,context_budget}.py app/tests/test_migration_consistency.py
python -m pytest -q --tb=short app/tests/test_ai_gateway_failover.py
```

上述是最终用例的 Bash 复测命令。追加的三个用例可用 `-k 'model_only or channel_only or legacy'` 单独运行。

## 待验证

本批没有请求真实供应商，未验证生产网络、真实供应商故障切换或实际账单。678 既有预留约 45.95 元，实扣待核。腾讯免费权限未知。天翼此前结果仅适用于当时的模型、协议和场景。未合并或部署。
