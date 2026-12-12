# 旧折扣券升级回放

[开发顺序](../next.md) · [问题 #234](https://github.com/2667598938/yanshi/issues/234) · [原始复测](../regression-2026-12-12.md#仍能复现的旧券问题) · [报价逻辑](../../../server/app/services/coupon.py)

[第八段旧库复测](../review-followup-2026-12-13.md#第八段复测)覆盖人工券履约调整后的版本，两类旧券下单仍返回 500。

**2026-12-13，四个固定提交的人工和沙箱下单都复现了缺比例旧券返回 HTTP 500 的问题。** 数据库升级、模型差异、外键和完整性检查均通过。接手时请先重放旧表单数据，再用同一命令验证修复提交。

## 运行

从整理分支的仓库根目录运行。使用完整 Git 历史、Python 3.12 和独立虚拟环境。脚本会执行指定提交的服务端和迁移代码，仅使用已核对且可信的提交。示例使用 Bash。

```bash
git fetch --no-tags origin main feat/unbound-full-design fix/ai-history-branches fix/local-candidate-recovery
venv234=$(mktemp -d)
python3.12 -m venv "$venv234"
"$venv234/bin/python" -m pip install --require-hashes -r server/requirements.lock
"$venv234/bin/python" docs/development/replay-234/run.py
```

默认依次检查下表中的主线、#230 和 #236。脚本固定提交号，即使分支前进也不跟着改变。浅克隆缺提交时，先补齐历史。在同一终端指定单个目标时传入完整的 40 位小写提交号，例如单独检查 #231。

```bash
"$venv234/bin/python" docs/development/replay-234/run.py --candidate e213deff30a1def3612bed34a6605f02fb3816a1
```

修复后将上面的提交号换成修复提交，保留同一旧版起点。未提交的修改不会进入回放。此次使用 Python 3.12.16、Alembic 1.20.1，四个目标的 `server/requirements.lock` 相同，旧版发券也使用这套环境。若新目标变更依赖，先确认与旧版发券程序的兼容性。

[启动脚本](run.py)将各提交的 `server/` 解包到自动清理的临时目录，单独生成测试密钥，子进程使用独立环境和本地 SQLite。默认一次生成旧库，再用 SQLite 备份接口为三个目标分别复制，升级顺序互不影响。单目标命令会另建一份同规格旧库。虚拟环境留在 `$venv234` 供复测使用。脚本不使用当前工作区的 `.env` 或外部数据库地址。无需启动 HTTP 服务、商户或支付回调。

## 如何判读

| 固定提交 | SQLite 升级终点 | 人工下单 | 沙箱下单 |
| --- | --- | --- | --- |
| [主线 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) | `e3f4a5b6c7d8` | 500 / 50001 | 500 / 50001 |
| [#230 82329dec](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb) | `f7a1c9e2b3d4` | 500 / 50001 | 500 / 50001 |
| [#236 9a89aa82](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | `e40b76fd213a` | 500 / 50001 | 500 / 50001 |
| [#231 e213deff](https://github.com/2667598938/yanshi/commit/e213deff30a1def3612bed34a6605f02fb3816a1) | `51db6b2c73a8` | 500 / 50001 | 500 / 50001 |

`manual` 是人工单，`sandbox` 是沙箱在线单。`legacy` 后五列依次为用户列表状态、后台列表状态、HTTP 状态、业务码、重试后的用户列表状态。本次八组均为 `active active 500 50001 active`。

- **退出 3** 表示无效旧券仍显示可用或拒绝响应未达预期。对照表中的两个命令当前都返回 3。确认具体状态及业务码，退出码本身无法证明出现的是同一故障。
- **退出 0** 表示所有所选目标通过脚本断言。当前按用户列表可读且不再显示为 active、接口明确拒绝（400、409 或 422，业务码非零）复核。若正式方案调整了券列表字段或响应合同，需按批准的合同更新断言。
- **其他非零退出** 先检查提交、依赖、迁移和断言位置。若对照券、历史金额、取消返券或无副作用断言失败，也须单独处理。

## 回放覆盖范围

[接口用例](orders.py)通过 FastAPI TestClient 在[旧表单版本](https://github.com/2667598938/yanshi/blob/b45d41461066a55b39070834ddd1bcc3e39f40c5/web/src/views/AdminMarketingView.vue#L161-L164)建库至 `a7c9e1f3b5d7`，由后台发券，合成会员领取。旧券只有 `kind=discount`、`days=1`、`units=1`，对照券明确配置 `percent_off=20`。升级后重新登录，按旧订单号和券码核对以下行为。

1. 两笔无券旧单分别通过人工和在线详情接口读回，应付 1,900 分、优惠 0 分。
2. 缺比例券以相同幂等键下单两次，比较两次响应、订单号、金额与状态快照，检查无锁券或核销痕迹。
3. 有效券应付 1,520 分、优惠 380 分。锁定后用相同幂等键重试须返回同一订单号，取消后恢复 active 并清除锁定字段。两类账本与支付表保持空表。

还需在实际修复版本核对用户提示、运营处置入口和补偿决策。历史数据没有约定折扣比例，不能用对照券的 20% 推定补偿额度。四次单分支升级不覆盖[多分支迁移](../recovery-2026-12-12.md#三个迁移头如何处理)、真实支付或生产发布。
