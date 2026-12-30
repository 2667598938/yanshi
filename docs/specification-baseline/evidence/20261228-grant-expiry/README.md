# PAY-08 赠额期限与到期后的预占释放

本次基于[上一轮活动和商品提示](../20261228-credit-terms/README.md)继续核对。规范固定在 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，直接父提交为 [#295](https://github.com/2667598938/yanshi/pull/295) 的 `f3be228f626320bb7f29f8ad7facac2d5643a5c1`。本轮代码候选为 `f30f6563369da1e592f91f2dfdd08ceaf7327627`。仅在合成环境自测，独立审计待办，发布门禁关闭。

## 复现与核对

- 旧订单有 10000 点，其中 3000 点在退款处理中冻结。到期扫描先清掉未冻结的 7000 点。原实现随后收到退款失败结果会把 3000 点写回可用余额，虽然用户查询已过滤过期批次，账本仍有错误正向变动。修复后，在到期前 1 微秒解冻可恢复原 10000 点，在到期时刻或之后只记一次 3000 点到期，余额和冻结均为零。成功退款走原退款冲销。重复查询及再扫描不会恢复余额。过期尚未清扫的旧单预览显示 0 点，发起新冻结返回 409，未调用支付渠道。
- AI 请求同时预占 40 点限期赠额与部分无固定期限的 500 点购买额度。跨到期成功扣 13 点，其余 27 点到期。取消、用量无法确认和超时分别作废 40 点。各路径仅退回购买额度的未使用部分，最终可用 500，预占为零。重复终结与到期扫描后数值不变。原有结算已按有效期释放，本轮补充回归与对账。把到期事件人为改成增加余额时，对账能够识别异常。
- 人工赠送按商品版本复核。用户和后台从同一用户、同一订单的实际发放批次读取截止时刻。无法关联的历史赠送提示待核实。最近到期点数只合计同一时间到期、可用的通用余额。隔离额度、已过期额度和无固定期限部分不计入该提示。到期后按原发放键重试仍只有原批次。

## 浏览器与接口

本地 Chromium、Vite、FastAPI 和新迁移的 SQLite，使用两个合成账号和上海时区。390 像素下从 7 天改为 3 天，旧选择提交得到 409 且没有订单。重新选择发放 500 点后，列表、详情与发放批次均显示当地时间 2026-12-31 22:20。1280 像素下另发 85 点，后台把 UTC 2030-01-01 23:00 显示为当地 1 月 2 日 07:00。接口可用 585，预占 0，最近到期 500。以上页面宽度均未超出视口。

[赠送入口](grant-editor.png) · [订单列表](grant-list.png) · [订单详情](grant-detail.png) · [后台对账](grant-admin.png)

## 分批回归记录

各批用例有重叠，分别列出，不累计。用例目录分别为 server/app/tests 和 web/tests。

| 范围 | 结果 |
| --- | --- |
| 修复前的新增用例 | test_credit_release 7 失败、2 通过，含缺少对账字段的 4 项。test_grant_deadlines 2 失败，前端 6 失败 |
| pytest 的 test_credit_release、test_commerce_reservations、test_purchased_credits、test_credit_terms | SQLite 30 通过。前两组在 PostgreSQL 17.12 上 15 通过 |
| test_grant_deadlines、test_credit_release 及 test_ai_isolated_wallet 中对账、用途隔离、实际结算重放、并发取消、清扫等 5 项 | PostgreSQL 16 通过。SQLite 加 test_operations 和 test_product_shelf 共 24 通过 |
| 补充 UTC 和到期后重试断言后，复测 test_grant_deadlines 与混合预占四种结局 | PostgreSQL 6 通过。SQLite 加 test_operations 共 12 通过 |
| npm test -- --maxWorkers=3 | Node 5 通过，Vitest 882 通过、1 跳过。测试期间有本地端口 3000 拒绝连接日志，命令退出 0 |
| 最后调整显示后，Vitest 的 ai-view、ai-admin-workflow、manual-order-credits、admin-manual-order-navigation、credit-terms | 158 通过，npm run build 通过 |
| 静态检查与依赖 | 改动的 8 个 Python 文件 Ruff 检查与格式、10 个前端文件 Prettier 均通过。pip check、npm audit 高危检查通过 |

后端使用虚拟环境执行 python -m pytest -q。PostgreSQL 使用本地临时库，钱包夹具通过 AI_WALLET_TEST_DATABASE_URL 指向每例独立的 schema。通用 client 夹具通过临时 pytest 插件把仅测试用的 SQLite 地址替换为每例独立的 PostgreSQL schema，结束时清理。渠道结果由合成适配器提供。未接入真实支付、生产数据或模型。

## 门禁和恢复

没有新增迁移。SQLite 新库 alembic upgrade head 和 alembic check 通过。保留已有购买额度迁移。出现异常先暂停相关发放和退款操作，按订单和批次核对冻结、到期和冲销流水，避免回退到会错误恢复额度的旧解冻逻辑。本轮不重写历史流水。

严格执行 pip-audit -r requirements.lock，退出 1。Pillow 13.0.0 命中 CVE-2026-137940，扫描未列修复版本，核对官方索引未见更高版本。未豁免。生产文案、完整 CI、多预算分配与独立审计仍待核对。未合并、未部署。
