# PAY-04 商户账单双向核对和手续费差异复核

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #285 74fcfa82e63bd88487cb27bd99929709464a29b6。代码 4d4114c9d17ac52eb39537b7e9bbf9c2ab3ab0af。

新增微信直连及支付宝整理账单导入，批次去重、差异复核、费用汇总和下载。隔离 PostgreSQL 26 项通过，补手续费汇总核验后双库专项各 3 项通过，前端 3 项通过、构建成功。

COM-D11-R05、规范 49、BILL-08。复用 Python csv、Decimal、SQLAlchemy 和现有差异复核，不回写订单。按文件散列并发去重，双向差异、退款原交易、重复行、未知手续费、拒绝非管理用户、日期边界、整批拒绝、CSV 公式防护和查单隔离均用合成样本。支持微信直连列名和支付宝整理格式，尚无实际商户、费率或银行结算验证。复核不视作调账。限制及回退见 docs/payment-operation.md。

server 下 python -m pytest -q -n 4 --tb=line -rs app/tests/test_{merchant_bills,commerce*,payment*,ai_wallet_statement*}.py，47 通过、2 条件跳过、9 警告。PostgreSQL 17.12 本机临时套接字，仓库外夹具按用例替换 DSN 为随机独立 schema 并断言方言，test_{merchant_bills,commerce_reservations,commerce_checks,commerce_notices,support_schedule,sfu_capacity}.py 26 通过、4 警告。以上在末次补总手续费校验前启动。补后 test_merchant_bills.py 两库各 3 通过、1 警告。SQLite 和 PostgreSQL 空库 alembic upgrade head、check、downgrade 4381ada7147e、再升级和 check 通过。bash server/scripts/check_postgres_room_migration.sh 使用隔离容器 1 通过。web 下 vitest run tests/{commerce-checks,refund-request}.test.js 3 通过，Prettier 检查及 npm run build 通过，构建仍有动态导入提示。

接手已核 #281–285 草稿、对应五册 SHA256SUMS、直父及任务快照 1966–1970 success，五份正式评审均为零。规范侧逐文件解析管理 JSON 与 OpenAPI、交付矩阵 1773 行路径扫描，F5 555 行均 not_run，未逐条验收。pip-audit 2.10.1 严格扫 83 项返回 1，Pillow 13.0.0 命中 CVE-2026-137940，PyPI 和审计均无修复版。原生临时回补构建、安装与 pip check 成功，不豁免。

单写入者 AUTH-OWNER-SINGLE-20261207。开发自测，正式独审与完整 CI 待核，严格审计仍阻断发布。未合并、部署或代签。
