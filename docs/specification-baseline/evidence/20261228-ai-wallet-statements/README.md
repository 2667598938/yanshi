# 额度钱包供应商对账与紧急交接

AI-GW-10 从 #258 的 `0528c2eb631162bb5f2483c58657a2b2560604c5` 接续，规范版本 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。见[网关交接指令](../../../ai-sprint/20261207/GATEWAY-HANDOFF.md)。

复用安全请求 ID 回调、管理员账单和审计。核对实际出站渠道、币种快照及请求唯一性。失败或取消后返回的安全标识仍可核对，不改变用户余额。新增迁移 051e0f7d3c86，降级保留账单行并撤销新增关联，新增请求 ID 会丢失。SQLite 与 PostgreSQL 合成库升级、check、回滚至 62cd8e4af091、再升级和 check 通过。

修复前 6 失败、1 通过。修复后 SQLite、PostgreSQL 各 7 项和后台 Vitest 工作流 23 项通过。前端构建通过。变更文件 Ruff 通过。未发起真实供应商请求，未合并或部署。待独立审计。

按要求提前交接。先核对当前工作区 /workspace/scratch/10reg-back.log 中的最终摘要，未完成或新环境请重跑。使用迁移到 head 的独立合成库，按 test_ai_free_quota_postgres 的要求配置 YANSHI_TEST_POSTGRES_URL。另在 AI_WALLET_TEST_DATABASE_URL 指向独立 PostgreSQL 测试库时重跑前两组账单用例。

```bash
cd server
python -m pytest -q app/tests/test_ai_wallet_statements.py app/tests/test_ai_isolated_wallet.py::test_statement_can_match_late_provider_header_after_cancel
python -m pytest -q -n 4 --tb=short app/tests/test_ai*.py app/tests/test_migration_consistency.py
cd ../web
npm test -- --maxWorkers=2
npm run build
```

后台 Chromium 需要显式启用 AI_ADMIN_BROWSER 并指定 AI_ADMIN_CHROMIUM、AI_ADMIN_PYTHON。当前批前端全量、浏览器、生产网络和真实账单均未验收。
