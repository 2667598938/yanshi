# 旧折扣券升级回放

[开发顺序](../next.md) · [问题 #234](https://github.com/2667598938/yanshi/issues/234) · [原始复测](../regression-2026-12-12.md#仍能复现的旧券问题) · [报价逻辑](../../../server/app/services/coupon.py)

[第十段独立浏览器复验](https://github.com/2667598938/yanshi/issues/234#issuecomment-7668454708)已覆盖手输券码。旧库升级后，人工及沙箱各购买两次均返回 HTTP 500（50001），订单、支付和两类账本行数未变。留在同一页面改用明确减免 20% 的券，两种模式均从 19 元降至 15.20 元，进入对应详情并在取消后返券。后台仍把两张绑定券显示为“通用”。正式候选请保留同页改券对照，另核对拒绝时的券状态和资金变化。

新增[三个页面回放](#从旧库到三个页面)，区分旧券可选、下单失败和后台归属显示错误。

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

## 从旧库到三个页面

**2026-12-13 复测发现两个独立问题。** 缺比例旧券在活动中心显示为可抵扣的 0% 券，会员中心能把它传给下单方法。另一个问题也影响有效券。两张券在临时库中都有绑定会员，后台却均显示“通用”。不能据此判断实际归属或跨账号可用性。

| 提交 | 人工与沙箱接口 | Vue 组件回放 |
| --- | --- | --- |
| [主线 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) | 旧券均 500 / 50001 | 4 过、6 败 |
| [#230 82329dec](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb) | 同上 | 4 过、6 败 |
| [#236 9a89aa82](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | 同上 | 4 过、6 败 |
| [第十段 0fb4da41](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262) | 同上，升级至 `9ce3a22bf947` | 4 过、6 败 |

每个版本按人工和沙箱各测五项。前两项对照分别是无券和有效券购买，均只调用匹配模式的模拟接口一次。其余三项对应下表。每种模式两个页面读取同一批会员券，后台另读管理员列表。

| 找到入口 | 观察到的行为 | 修复后重点核对 |
| --- | --- | --- |
| [活动中心](../../../web/src/views/ActivitiesView.vue#L183-L201) | 只按 active 筛选。缺少比例时出现“0% 折扣券”和“下单抵扣” | 给出明确的不可用提示，正常券仍显示 20% |
| [会员中心](../../../web/src/views/VipView.vue#L166-L190) | 可点选“减免 0%”，输入框和[下单参数](../../../web/src/views/VipView.vue#L57-L72)均带入旧券码 | 不可点选无效券，另用接口回放核对直接提交券码时的拒绝和无副作用 |
| [后台营销](../../../web/src/views/AdminMarketingView.vue#L385-L400) | [后台列表](../../../server/app/routers/marketing.py#L180-L184)使用[共用序列化](../../../server/app/services/marketing.py#L136-L150)，响应缺少 `user_id`。页面把缺字段解释成“通用” | 区分已绑定、明确通用和归属未知。核对后台权限与实际处置入口，避免把会员标识直接加入共用输出 |

### 复测页面

从仓库根目录沿用[上面的虚拟环境](#运行)。先按[审阅分支说明](../review-2026-12-13.md#查找逐文件差异)取回目标。示例以第十段为准。只运行已核对的候选，不在原工作区安装依赖。

```bash
replay_coupon_pages() (
  set -eo pipefail
  local ref work api_rc=0
  ref=$(git rev-parse --verify --end-of-options "$1^{commit}")
  work=$(mktemp -d)
  echo "$ref $work"
  git archive "$ref" web | tar -x -C "$work"
  "$venv234/bin/python" docs/development/replay-234/run.py --candidate "$ref" \
    --page-fixture "$work/web/tests/coupons-234.json" || api_rc=$?
  echo "API exit $api_rc"
  case "$api_rc" in 0|3) ;; *) exit "$api_rc" ;; esac
  test -s "$work/web/tests/coupons-234.json"
  cp docs/development/replay-234/pages.test.js "$work/web/tests/pages-234.test.js"
  cd "$work/web"
  npm ci --ignore-scripts --no-audit --no-fund
  REPLAY_234_SHA="$ref" npm exec --offline -- vitest run tests/pages-234.test.js
  exit "$api_rc"
)
replay_coupon_pages 0fb4da41a97b8a457e907e0101f81b5b0265f262
```

本次使用 Python 3.12、Node 24.24.0、Vitest 4.1.12，复用与候选锁文件相同的已有依赖，未验证全新安装。每次执行都会新建目录。接口退出 3 仍继续检查页面，四个版本的 Vitest 均退出 1。页面通过时函数保留接口退出码。只有接口与页面均通过才返回 0。遇到选择器、依赖或数据合同变化，先核实失败原因。

`--page-fixture` 只接受单个候选和未占用的文件名。[接口用例](orders.py)在各模式下单前核对数据库绑定，分别保留两个列表所需的类型、比例、状态及归属字段有无。券码替换为 LEGACY 与 VALID，行号和非空会员编号用合成代号，不导出令牌、订单号或原始券码。[页面用例](pages.test.js)校验提交号，挂载候选本身的三个 Vue 组件，用样本模拟列表，拦截购买方法。实际 500 来自独立的 TestClient 请求。页面测试未接入真实 HTTP、浏览器或支付渠道。

### 临时对照

仅在第十段导出的临时 JSON 副本中操作，每次从原始样本开始，保持两种模式一致。

- 将所有 LEGACY 的 `status` 换成 `revoked`，8 过、2 败。用户侧不再推荐旧券，后台仍将两张券显示为“通用”。
- 在上一项基础上只给 `operator` 中两张券补合成 `user_id=101`，10 项通过。另将环境变量改成错误的提交号，10 项均在样本检查阶段拒绝运行。

对照只用于定位显示条件，不建议据此撤销旧券、披露用户编号或推断历史折扣。修复后的文案、运营处置和正式验收仍需单独核对。
