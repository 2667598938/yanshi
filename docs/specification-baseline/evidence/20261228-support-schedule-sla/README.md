# SUP-01 客服排班、提醒及超时自动升级

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #282 c0dc197b100bc1f25bcc2d77149a2d02d6709edf。代码 88ab59f080def5b94da1072c09961f0537276d83。

客服排班、当班派单、首响和解决提醒、超时升级已接入。后端 21 通过和 2 条件跳过，隔离 PostgreSQL 补测 2 通过，前端 5 通过。

server 执行 python -m pytest -q -n 4 -rs --tb=line app/tests/test_{support*,13456_features,ai_wallet_statement_regression}.py，9 警告。隔离 PostgreSQL 17.12 Unix 套接字下 test_ai_wallet_statement_regression.py -k test_postgres，1 警告。PostgreSQL 从 904b1cb98c72 升级 b9211e40e8ac，alembic check、回退、再升级通过。变动 Python Ruff 与格式通过。web 运行 vitest run tests/{support-schedule,admin-help-support-ops,commerce-checks}.test.js。

并发排班一成功一冲突，取消、越权、交班点、在岗优先、无班回退、工时隔离、并发提醒去重、超时与已答复工单筛选通过。本地测试，无外发。默认站内提醒，可关闭 SUPPORT_SLA_ALERTS。未变更薪酬或合同 SLA。回退到直父时保留班表和提醒记录。

单写入者 AUTH-OWNER-SINGLE-20261207。独审、完整 CI、严格依赖审计和生产验收未通过放行，未合并或部署。
