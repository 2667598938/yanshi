# AI-GW-30 本人学习摘要与跨库查询

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67，父 [#278](https://github.com/2667598938/yanshi/pull/278) `4220b27b4f20427b2bd6cd5a0aa74b2e224162bf`，代码候选 `077bd47dc508e5738f8ecb881c067d1847c9f524`。按 AUTH-OWNER-SINGLE-20261207 和用户整体开发指示处理 F-48。剩余模型兼容性另行排队。本批不访问真实供应商，不修改收费、权限或生产设置。

## 实际故障与改动

1. 原摘要只计入中间 JSON，路由再插入科目且重新加空格。35 个长中文与 emoji 科目下，预算 600、850、1200、1800 分别实发至测试模型 2233、2303、2570、3221 字节。四例原版均失败。现在对最终摘要消息统一用 UTF-8 计量，保留数据与指令隔离、今日与逾期优先、其他科目兜底及省略标记。极小预算先保留今日核心事实，避免截断 JSON。预算只约束这一条消息，不能代表整段对话的 token 用量。
2. PostgreSQL 17.12 原版读取学习记录报 UndefinedFunction，json_extract(text, character varying) 不存在。检查 [SQLAlchemy 2.1.10 类型接口](https://github.com/sqlalchemy/sqlalchemy/blob/rel_2_1_10/lib/sqlalchemy/sql/sqltypes.py) 和 [SQLite JSON 方言](https://github.com/sqlalchemy/sqlalchemy/blob/rel_2_1_10/lib/sqlalchemy/dialects/sqlite/json.py) 后，复用项目锁定版本的 JSON 下标与 as_string。PostgreSQL 对文本列使用 cast，SQLite 只做 type_coerce。查询仍由数据库按所有者、删除状态和原权限过滤，未添加数据库函数或迁移。覆盖个人科目、摘要、工具、任务和共享记录。
3. 不引入第三方提示词裁剪器。这里约束的是发送给模型的一个完整 JSON 对象的字节数，并且有明确的任务优先级和省略语义。通用 token 截断无法证明这些条件。

## 复现

在 server 目录运行。原版反例只移植新增测试。跨库测试复用既有 AI_WALLET_TEST_DATABASE_URL 夹具，在临时 PostgreSQL 库下创建并清理独立 schema。配额并发专用空库 yanshi_ai_quotas_synthetic 由 Unix socket 连接，先迁移至 head。

```bash
python -m pytest -q --tb=line app/tests/test_ai_tools_p3c.py -k final_summary
python -m pytest -q --tb=line app/tests/test_learning_record_queries.py
python -m pytest -q --tb=line -n 3 app/tests/test_{learning_record_queries,ai_context_budget,ai_tools_p3c,group_v1,self_audit,student_workflows,integrity_workflows}.py
PYTHONPATH=. python ../docs/specification-baseline/evidence/20261228-ai-summary-wire-budget/sweep.py
python -m pytest -q --tb=line -rs -n 4
# 隔离 PostgreSQL
python -m pytest -q --tb=line app/tests/test_{learning_record_queries,ai_free_quota_postgres,ai_dispatch_clock,ai_wallet_statement_regression}.py
```

SQLite 和 PostgreSQL 分别验证查询。807 组模拟预算覆盖 600 至 1400 每个整数字节、较大预算、中文、转义符、非 BMP 字符、异常计时与多个科目。SQLite 迁移到 head 后 alembic check 未发现差异。本机 HTTP 冒烟使用随机测试管理员、独立临时目录和回环端口，18 项通过，0 失败，未开启计费的真实对话跳过。未做真实邮件、支付、生产环境或用户数据操作。

正式独审及完整远端 CI 仍需独立核验。#278 任务快照 1963 成功。Pillow 严格审计仍阻塞。关闭草稿即可退回 #278，无数据迁移。

## 结果

- 全后端在摘要修复后、跨库查询调整前启动，890 通过、4 个数据库条件跳过、33 警告。最终代码七文件专项 45 通过、4 警告，隔离 PostgreSQL 18 通过、5 警告，覆盖先前四项条件跳过。Ruff 检查及格式通过。各组重叠，不相加。
- web 目录 npm ci、npm run build 通过，有动态导入警告。npm test -- --maxWorkers=2 的 Node 用例 5 通过，Vitest 834 通过、1 浏览器条件跳过，日志含 localhost:3000 连接拒绝。开启 AI_ADMIN_BROWSER=1，指定系统 Chromium 与已装 Playwright 的 Python 后运行 tests/ai-admin-browser.test.js，1280 亮色和 390 暗色完整工作流通过。
