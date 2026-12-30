# PAY-02 支付与退款自动核对及下载

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #281 38aa08d79af6f6e75f819d9d7f296475a3e6dedc。代码 2449eabc077d0d0a69677dd22bea05b7de67a3b7。

增加只读渠道查询、差异队列、复核记录和管理员 CSV 下载。后端 33 通过、2 条件跳过，隔离 PostgreSQL 复测 8 通过，前端专项 1 通过。

server 下 python -m pytest -q -n 4 -rs --tb=line app/tests/test_{commerce*,payment*,ai_wallet_statement_regression}.py。首轮 1 项失败（测试复用已分离的 ORM 对象），改用独立的工人会话后 33 项通过、2 跳过、9 警告。隔离 PostgreSQL 17.12 临时套接字库设置 AI_WALLET_TEST_DATABASE_URL，单跑 test_ai_wallet_statement_regression.py 8 通过、5 警告，含前述两项。SQLite 与 PostgreSQL 均从空库 alembic upgrade head、check、downgrade 051e0f7d3c86、upgrade head 通过。变动 Python 的 Ruff 检查与格式通过。web 下 vitest run tests/commerce-checks.test.js 初次发现多行 Vue 事件语法问题，提取为方法后 1 通过。

合成查询覆盖到账未入账、履约异常、金额不符、超时、租约接管、二次复核拒绝、CSV 公式防护及非管理员隔离。禁用对账可停查，回退前导出记录并保留数据表。未查真实商户，未核手续费和渠道独有流水。

单写入者 AUTH-OWNER-SINGLE-20261207。独审、完整 CI、严格依赖审计和生产验收未通过放行，未合并或部署。
