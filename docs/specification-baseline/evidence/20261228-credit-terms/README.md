# OPS-05 存量额度包文案和活动赠额期限

在 [#294](https://github.com/2667598938/yanshi/pull/294) 的购买、赠送分离规则上接续。规范版本 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父 `09cb70b137697bcca859aba0fc0fbf4965db985e`，本片代码 `32b77ea1ca888bbd26debe24a54a3ac7a82bd7f9`，分支 `integration/credit-terms-dec28`。按 AUTH-OWNER-SINGLE-20261207 串行开发。以下为 COM-D04-R03 的部分开发自测，保留[上一片赠送与购买隔离的记录](../20261228-purchased-credits/README.md)。

## 商品核对范围

从上一轮本地 SQLite 以只读方式读取商品类型、名称、介绍、标签、亮点及在售状态，对照 `expiryCopyFields` 和实际文案。没有连接生产库。

| 样本 | 结果 |
| --- | --- |
| 内置 VIP 月卡、季卡、年卡各 1 款 | 介绍分别为 30、90、365 天，与会员方案一致。筛选排除会员商品。 |
| 本地端到端流程留下的 2 款在售阅读补充包 | 名称未带期限，介绍、标签和亮点为空，未命中。该库没有活动记录。 |
| 独立合成样本 | 在售和未上架各 1 款。标题“30天补给包”、介绍“有效期 ３６５ 天”、标签“年包”和第 2 条亮点“会员到期清零”均标出。编辑介绍后对应提示消失，未保存前无写入。 |

在 390 像素宽的 Chromium 中，从「核对文案」进入[冲突预览](review-mobile.png)，人工改为“适合日常阅读和复习”，确认保存。回读价格、点数、购买和赠送期限、在售状态均未变。筛选可能漏掉隐含期限，也可能标出真实赠送或促销时间。生产目录及手写活动介绍仍需按[操作说明](../../../commerce-support-operation.md#核对存量额度包文案)逐一确认。

## 领取与兑换核对

临时 SQLite 执行 `alembic upgrade head` 和 `alembic check`，均退出 0。合成管理员创建两项仅向测试账号展示的活动，关闭站内信。浏览器通过本地 Vite 和 FastAPI 验证[后台编辑](terms-editor.png)、会员入口、[领取前提示](terms-mobile.png)、[兑换前记录](ticket-mobile.png)和[兑换后回读](granted-desktop.png)。手机宽 390 像素、桌面宽 1280 像素，页面均无横向溢出。

| 接口及规则 | 实际回读，时间按 Asia/Shanghai 显示至分钟 |
| --- | --- |
| `GET /api/v1/marketing/campaigns`，两项版本均为 2 | 直赠 100 点，自发放起 7 天。70 点额度券，发券起 3 天内兑换，兑换后有效 30 天。 |
| `POST /api/v1/marketing/campaigns/{id}/claim`，各带展示版本和独立幂等键 | 2026-12-28 22:05 发放。直赠到 2027-01-04 22:05，券兑换截止为 2026-12-31 22:05。两项均已达每人次数上限。 |
| `POST /api/v1/marketing/coupons/{code}/redeem`，刷新后查 `claims` 和 `coupons` | 兑换后到期时间变为 2027-01-27 22:05。数据库两笔通用额度各 100、70 点，预占均为 0，各一笔发放流水。记录时间及两笔到期时间逐项与数据库 UTC 转换结果一致。 |

- 审核前按领取快照显示天数，审核后从发放时刻起算。活动从 7 天改为 2 天后，新申请持旧版本返回 409，同幂等键仍回原申请，原申请审核后获 7 天。旧配置填 0 沿用 30 天。历史无时区时间按 UTC 读取，不回写。无法核实的到期时间提示人工核对。
- 自动化另测发券第 2 天兑换、两次并发兑换、恰好截止、页面停留跨过期。并发响应分别为 200、409，只新增一笔额度。兑换后按券所属用户和原钱包发放记录回读，未把券截止日当作到账期限。
- 直赠的通用额度在到期前一微秒可用 100 点，截止时为 0。执行清理、重放同一领取请求、再次清理，最终仍为 0，流水仅发放 +100 和过期 −100。没有调用真实模型或支付渠道。

## 检查与限制

- Python 3.12.14。最终 `python -m pytest -q app/tests/test_credit_terms.py` 分别在 SQLite 和 PostgreSQL 17.12 通过 6 项。PostgreSQL 使用临时 pytest 插件重定向测试客户端的数据库工厂，每例独立 schema，测试后销毁，不改业务代码。测试有 OpenTelemetry 弃用提示。
- SQLite 扩展回归 `python -m pytest -q app/tests/test_{credit_terms,marketing,publication_delivery,scheduled_inbox,product_shelf,purchased_credits,order_coupons,checkout,order_recovery}.py` 通过 47 项，含当时的 5 项期限用例。另有 Alembic 配置弃用提示。
- PostgreSQL 扩展回归 `python -m pytest -p terms_pg -q app/tests/test_{credit_terms,marketing,publication_delivery}.py` 通过 15 项，含当时的 5 项期限用例。最后补充到期清理与重放后，单独重跑上述 6 项，两次结果不累加。
- Node 24.22.3。专项 `vitest run tests/{credit-terms,product-shelf,checkout,publication-placement,admin-publication}.test.js` 通过 21 项。全量 `npm test -- --maxWorkers=3` 的 Node 测试通过 5 项，Vitest 通过 877 项、跳过 1 项，有 localhost:3000 连接拒绝日志，退出 0。`npm run build` 成功，`npm audit --audit-level=high` 报告 0 个漏洞。
- 本片 4 个 Python 文件通过 Ruff 和格式检查，11 个前端文件通过 Prettier。全仓 Ruff 在 `alembic/env.py` 报 SIM103，`app/tests/test_sync_conflict.py` 和 `scripts/e2e_smoke.py` 存在格式差异。全仓 Prettier 报 53 个存量文件，均与本片文件无交集。
- `pip check` 通过。使用 pip-audit 2.10.1 执行 `pip-audit -r requirements.lock` 退出 1，唯一命中为 Pillow 13.0.0 的 CVE-2026-137940。PyPI 最新仍为 13.0.0，未列修复版本。未改依赖、忽略清单或门禁。全量后端、完整 CI、独立审计、生产目录复核和正式验收均未完成。**发布门禁保持关闭。**

## 回退与后续

本片没有迁移。如需回退本片，先停用受影响的领取入口，前后端一并退至 #294，保留已发额度和原记录。旧服务不接收新增的版本字段，旧界面也缺少期限公示。恢复前应重新核对领取提示。不可绕过[上一片的无期限订单保护](../../../commerce-support-operation.md#额度包的购买与赠送)。其他赠送入口、跨到期预约和多用途预算仍需独立核对。
