# AI-GW-11：接续 #259 的扩展回归与锁序整改

代码父提交为 `1a0db557f79f4d9123319dd027653060405f45b6`，规范为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。代码候选为 `e089fd417baec5f3a473a96d6ce08d1e1b40c365`。保留 #245–259 全部祖先成果，草稿 PR 指向 `integration/ai-wallet-statements-dec28`，不合并或部署。

独立只读审查在 #259 上发现并复现一项 major：开启渠道流控后，迟到请求头回调持配置锁再写运行，而取消在取得配置锁前自动 flush 运行，形成反向锁序。真实本地 PostgreSQL 返回 `40P01`；审查者的合成复现中取消失败，原生成随后扣了 13 合成额度。正式新增回归在修复前也失败。修复使流控结算在首次运行修改前取得配置锁，保留用户锁 → 配置锁 → 运行修改的顺序。

新增回归覆盖免费/额度/探测三类请求 ID 冲突、同类重复、不同账单行竞争同一运行、运行完成前后重放、流控下取消与迟到头并发，以及已有三类已关联账单的降级和再升级。降级会丢失新增钱包关联及请求 ID，保留账单行、免费/探测关联和用户账本；升级不会臆造已丢失的证据。

已执行的结果、日志摘要与 SHA-256 见 [results.json](results.json)。原始合成日志保存在当前 Cloud 工作区 `/workspace/scratch/ai-gw-11/`。SQLite 13 项通过、PostgreSQL 35 项通过；SQLite 跳过的 PostgreSQL 专项在 PostgreSQL 单跑通过。前端 Node 5 项及 Vitest 832 项通过，默认跳过的 Chromium 专项另行启用后 1 项通过；构建、变更文件 Ruff 和 diff 检查通过。原 #259 的 AI 扩展与迁移回归为 298 通过、1 跳过。修复后全量为 304 通过、1 条件跳过、1 失败；唯一失败是复用首轮配额库产生 users_email_key 冲突，换用干净 schema、升级到 head 后，同一配额并发用例 1 项通过。保留原失败，不将混合结果写成单次全量通过。

本批只使用独立合成数据库和本地 TLS 服务。无真实供应商请求，无真实账单核对。OpenTelemetry、Alembic 及 SQLite 既有弃用告警保留。生产负载、网络、TLS 出口联合验收和独立生产发布门禁仍未通过。

Owner 在当前会话明确允许 678 测试，取代此前禁止新增付费测试的限制；凭据不入库。腾讯继续先核实免费资格。真实模型联调按要求放在本地研发和验收之后。

复跑：在 `server` 目录运行 `../.venv/bin/python -m pytest -q -n 4 --tb=short app/tests/test_ai*.py app/tests/test_migration_consistency.py`。PostgreSQL 专项使用独立合成库设置 `AI_WALLET_TEST_DATABASE_URL`，再运行 `test_ai_wallet_statement_regression.py`、`test_ai_wallet_statements.py`、`test_ai_gateway_failover.py` 及迟到头取消用例。`test_ai_free_quota_postgres.py` 需独立、干净且已迁移的 `yanshi_ai_quotas_synthetic` 数据库，不能重复使用其已写入的默认 schema。
