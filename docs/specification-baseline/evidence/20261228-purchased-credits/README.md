# PAY-07 购买额度包无固定到期日

分支 `integration/purchased-credits-dec28`。规范 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。直父 [#293](https://github.com/2667598938/yanshi/pull/293) `2bc70127992f56448cae4b68249a8478336c918d`。代码候选 `8f350ff93886237d562b0b1bc5f44c819828c0b1`。单执行者按 AUTH-OWNER-SINGLE-20261207 接续。

## 变更和范围

按 [COM-D04](../../spec/16-decision-log.md) 与 [钱包规则](../../spec/48-r0-12-wallet.md) 核对 #293 留下的有效期问题。修复前，商品配置的期限同时作用于在线购买、人工购买和赠送，默认 365 天。原代码跑首批新增测试，后端 3 项失败、2 项通过，前端 4 项失败、13 项通过。

新购买快照把 `token_valid_days` 明确写为 JSON null，发放时 `expires_at` 为 SQL NULL。赠送快照写具体天数。历史正数及缺字段的旧约定、已发记录、会员方案、折扣、真实收款开关不变。目录、预览、确认及订单详情使用同一份期限说明。分群、可用余额、预占与退回均识别无期限额度。

| 场景 | 本次开发自测 |
| --- | --- |
| COM-D04-R02 | 沙箱及人工两条路径，会员到期、向后模拟 4000 天并清理，购买的 500 点保留。同款赠送的 500 点到期。旧单期限 21 天及缺字段默认 365 天分别验证。 |
| COM-D04-R03 部分 | 后台录入和赠送选项显示天数，用户详情区分赠送和购买。活动赠额及其他领取页面未在本片逐项验收。 |
| COM-D04-R04 部分 | 同用途额度先用两个同时到期的批次 2、1 点，按 ID 排序，再用较迟到期的 5 点，最后用购买包 5 点。扣减合计 13 点，预占归零，重放不重复扣减。未验证跨用途多预算的穷举分配。 |

## 回退条件

在 SQLite 和 PostgreSQL 17.12 分别执行 `alembic upgrade head`、`alembic check`、`alembic downgrade 260d67ce1f81`、再升级和检查，均退出 0。两个数据库均另用已发限期额度及其流水验证往返。新迁移 `b31a4d8e76c2` 在待履约无期限订单或无期限额度存在时拒绝降级，避免旧服务把无期限改为一年。此时应保留结构和记录并向前修复，详见[运行说明](../../../commerce-support-operation.md#额度包的购买与赠送)。

## 运行记录

- Python 3.12.14，按哈希安装两个后端锁文件。SQLite 与 PostgreSQL 隔离 schema 分别执行 `python -m pytest -q app/tests/test_purchased_credits.py`，最终均为 9 项通过。PostgreSQL 通过 `AI_WALLET_TEST_DATABASE_URL` 指向临时库。所有第三方模型交互使用仓库本地 TLS 测试服务。
- SQLite 扩展回归共 67 项通过（其中包含当时的 7 项购买包测试，未与最终的 9 项重复计数）。覆盖商品、结算、订单、人工交易、退款预占、分群、迁移和钱包。另有 SQLite 日期适配器弃用提示。执行范围为 `app/tests/test_{purchased_credits,commerce*,operations,order*,segments,product_shelf,checkout,migration_consistency}.py` 和 `test_ai_isolated_wallet.py` 的过期清理、预占结算重放、本地额度范围隔离用例。
- PostgreSQL 另跑 `postgres_room_migration_check.py`、`test_ai_free_quota_postgres.py`、`test_ai_dispatch_clock.py` 和 `test_ai_wallet_statement_regression.py` 中的 PostgreSQL 专项，共 5 项通过，覆盖旧房间迁移、末次免费请求竞争、跨日锁等待和两种限额下的取消竞争。后端有遥测与 Alembic 配置弃用提示。
- Node 24.22.3，`npm ci` 后 5 个直接相关测试文件 23 项通过。全量 `npm test -- --maxWorkers=2` 的 Node 测试 5 项通过，Vitest 870 项通过、1 项跳过，退出 0。测试期间有 localhost:3000 连接拒绝日志。`npm run build` 成功，有动态导入等提示。`npm audit --audit-level=high` 为 0 个漏洞。
- 变更的 9 个 Python 文件通过 Ruff 检查与格式校验，12 个前端文件通过 Prettier。`git diff --check` 通过。全仓检查未通过，Ruff 在原有 `alembic/env.py` 提示 SIM103，`test_sync_conflict.py`、`e2e_smoke.py` 提示格式差异，Prettier 提示 53 个原文件，均未修改。

## 浏览器实测

无头 Chromium 连接临时 FastAPI、Vite 和迁移后的 SQLite。管理员与买家分别登录，均为合成账号。390 像素宽完成[新增与预览](shelf390.png)、上架、[确认订单](quote390.png)、人工下单。测试管理员通过 API 确认收款、履约及赠送后，在买家页面核对[购买单](order390.png)和[同款赠送单](gift390.png)。1280 像素宽完成上架、确认及[沙箱支付](order1280.png)。各步无横向溢出。数据库回读 3 笔各 500 点，仅赠送有期限。

## 发布仍阻断

`pip-audit==2.10.1` 对 `server/requirements.lock` 完整扫描退出 1，唯一记录为 Pillow 13.0.0 的 CVE-2026-137940，PyPI 未列修复版。在独立虚拟环境运行仓库已有的 `scripts/pillow_backport.py` 构建、安装和原生校验，wheel SHA-256 为 `a15d707931fb2ee0c9fd74dd4a72bd67f27d846612a4782d92cc3ad1b6156a38`，`pip check` 和 3 项保护测试通过。版本号未变，严格审计仍失败。未改锁文件及扫描规则。

以上仅为开发自测。全量后端、完整 CI、正式独审和真实商户验收仍待核，未合并、部署或接触生产数据。
