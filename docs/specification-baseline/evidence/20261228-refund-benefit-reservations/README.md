# PAY-03 退款试算、权益确认与原购买包冻结

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #284 e9d96a2aeef2c61e726c2ed61c7c22df6295855e。代码 0f64f85cfbfaf3d8d7c74a026f9fa58f718d0e59。

退款前展示原单上限，部分退款双向确认权益，原购买包冻结、失败解冻、成功冲正。PostgreSQL 23 项、SQLite 退款专项 6 项通过，前端 840 通过、1 条件跳过，构建成功。

server 原实现 test_commerce_reservations.py 新增前四项全部失败。初修回归 test_{commerce*,payment*}.py 31 项通过。加入已付未发放与其他预占隔离后，pytest -q -n 4 --tb=line -rs app/tests/test_{commerce*,payment*,ai_isolated_wallet,ai_wallet_statement*,13456_features,support_schedule,sfu_capacity}.py 125 通过、2 条件跳过、9 警告。该组在 PostgreSQL 类型修正前启动。

另在临时 PostgreSQL 17.12 上用仓库外夹具替换 SQLite DSN，每例随机独立 schema 并断言数据库方言，运行 test_{commerce_reservations,commerce_checks,commerce_notices,support_schedule,sfu_capacity}.py。初测 20 通过、3 失败，SUM(bigint) 返回 Decimal 导致会员天数不能传给 timedelta。改为显式整数后同组 23 通过、3 警告。SQLite 新增退款专项复跑 6 通过、3 警告。两库升至 4381ada7147e、alembic check、空表回退及再升级通过。Ruff 检查与格式通过。

web 执行 npm run build、npm test -- --maxWorkers=2，另有 Node 5 项通过。生产依赖 npm audit 为 0。浏览器条件用例此前在 SFU 批次另跑通过。RefundRequest.vue 二次 Prettier 检查有一处插值换行提示，保留已测源码。仅合成渠道，没有改价格、开放收费或自行决定部分退款折算公式。回退先停止新申请，保留冻结与在途记录，按 docs/payment-operation.md 操作。

单写入者 AUTH-OWNER-SINGLE-20261207。独审、完整 CI、严格依赖审计和生产验收未通过放行，未合并或部署。
