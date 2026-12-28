# PAY-09 旧单退款与到期清扫顺序

规范提交 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。上游 [#296](https://github.com/2667598938/yanshi/pull/296) 为 `56f73ddb6485e9ea89dc03e24e511db3f7bda17d`，本次代码候选为 `3488c9f73be15afe9eb55ea72dee7d214b87604f`。接续[赠额预占和退款解冻](../20261228-grant-expiry/README.md)核对退款冲销与公示。开发自测，独立审计待办，发布门禁关闭。

## 复现和预期

原订单有 10000 点，退款冻结其中 3000 点。到期时渠道报失败，原冻结按到期作废。此时渠道又通知成功。清扫前原实现会误用剩余的 7000 点账面余额，清扫后则报已使用或预占。处理结果受清扫时间影响。

| 到达通知时的批次状态 | 核对结果 |
| --- | --- |
| 额度已过期且原冻结已释放 | 无论先后清扫，重复成功通知和主动查单均返回 409，转人工核对。未借用其他余额，未生成退款扣账，未把成功通知记为已处理。清扫后余额和冻结均为 0 |
| 原冻结仍在，到期时收到成功通知 | 只从原冻结冲销 3000 点。重复成功、不同编号的重复成功和迟到失败均不再扣减或恢复额度 |
| 先报失败，原额度还剩 1 微秒有效期时收到成功通知 | 可从原包收回 3000 点，金额累计只退款 300 分，清扫与重放后可用和冻结均为 0 |
| 未冻结且已经过期 | 不自动通过需要收回点数的申请。保留查询和人工核对路径。无需收回点数的申请继续按原流程审核 |

渠道已经打款但本地拒绝冲销时，保留原状态供核对。先查原商户交易、退款编号和原冻结流水，禁止自动补款或借用新包。见[操作说明](../../../commerce-support-operation.md#原单过期和迟到的渠道通知)。

## 期限和浏览器联调

- 仅当能按订单所属用户和原购买键找到批次时，才用其真实期限。无法核实时显示待核对，明确无固定期限的原包单独展示。用户只能查询自己的原单。退款页区分未冲正点数和试算可用点数。
- 先用上海时区核对，发现旧版开通时间缺少 UTC 标记。补全订单、支付和退款时间后，改用奥克兰时区验证跨日。合成旧订单于 UTC 12 月 21 日 14:29 开通，12 月 28 日 14:29 到期。当地分别显示 12 月 22 日 03:29 和 12 月 29 日 03:29。
- Chromium、Vite、FastAPI、新迁移的本地 SQLite，合成账号和沙箱支付。仅在临时库模拟历史订单和发放日期。390 像素视口下试算页保持打开，500 点到期变为 0 点，提交后用户和管理员均可核对。另一笔在后台保持打开到期，重新查询后撤下自动通过。六次截图均无页面横向溢出。

[到期前](refund-before.png) · [到期后](refund-after.png) · [用户申请记录](refund-receipt.png) · [管理员核对](refund-admin.png) · [等待到期](refund-live-start.png) · [重新查单后](refund-live-end.png)

## 验证范围

- 修复前 test_refund_expiry 四项失败。未清扫路径错误接受成功，清扫后提示不准确，两项缺失期限字段。前端首轮六项失败，其中一项需补齐支付配置夹具。
- 从 server 运行虚拟环境的 python -m pytest -q。test_refund_expiry、test_credit_release、test_commerce_reservations 和 test_commerce_notices 在 PostgreSQL 17.12 上 29 项通过。SQLite 另含 test_commerce 与 test_purchased_credits，共 43 项通过。PostgreSQL 继续使用上轮的临时库与逐例独立 schema。通知均为本地合成输入。
- 补充 UTC 字段和断言后，test_refund_expiry 与 test_commerce_reservations 两库各 12 项通过。以上各批有重叠。
- 从 web 运行 Vitest 的 refund-request、orders-payment-availability、credit-terms、commerce-checks、admin-refund-expiry，26 项通过。npm run build 通过，npm audit --audit-level=high 未发现漏洞。变更的 2 个 Python 文件通过 Ruff 检查及格式校验，8 个前端文件通过 Prettier。
- 无新增迁移。新库 alembic upgrade head 和 alembic check 均通过。发现问题先暂停相关审核与自动冲销，保留原单、原冻结、回调与渠道核对记录，避免退回会按清扫顺序错误扣账的旧流程。

## 未关闭的门禁

pip check 通过。严格运行 pip-audit -r requirements.lock 退出 1，仍只命中 Pillow 13.0.0 的 CVE-2026-137940，修复版本列表为空。没有跳过、忽略或修改依赖策略。完整 CI、独立审计及真实渠道核对未完成。未访问生产数据，未合并、未部署。
