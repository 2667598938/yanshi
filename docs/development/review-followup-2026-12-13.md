# 审阅链第六至八段

[开发导航](README.md) · [前五段与钱包回退](review-2026-12-13.md) · [本次逐文件清单](review-followup-2026-12-13.csv) · [开发顺序](next.md)

后续[第九、十段](review-guest-mobile-2026-12-13.md#游客跨版本回放)已补首次导入重试，以下保留第八段对照。

**接手 #197 时优先复用第八段的计时保护，再验[升级前仍在运行的旧页](replay-197/README.md#升级时保留旧标签)。接手 #234 时保留第七段的履约校验，另修缺比例旧券的识别和结算。** 2026-12-13 取样时有 214 个分支、29 个开放 PR、9 个开放 Issue。这三段未查到对应的开放 PR 或 Actions 运行。以下均为候选证据。

## 从第五段继续

第六段直接承接[第五段 85893081](https://github.com/2667598938/yanshi/commit/8589308188324fb6b6bba083d3d15eeec86091f7)，后两行各自承接上一行。只需某项修复时按相邻版本的增量复核依赖。整条线包含前面各段，不能按三个独立方案叠加。

| 分支及固定版本 | 本段路径 | #230 | #231 | #232 | #235 | #236 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [review/yanshi-manual-refund-20261212](https://github.com/2667598938/yanshi/commit/ce0173b891e9acc798feb57c6e3e65af7b1e99f2) | 8 | 107 | 4 | 7 | 1 | 81 |
| [review/yanshi-manual-coupon-20261212](https://github.com/2667598938/yanshi/commit/bf11453b745250df9af8fd2da0fd942212fa503d) | 9 | 109 | 4 | 7 | 1 | 83 |
| [review/yanshi-focus-session-20261212](https://github.com/2667598938/yanshi/commit/c0bfff9c425a4fc28d894793a5123146b6ca59f6) | 10 | 109 | 4 | 7 | 1 | 85 |

冲突按完整版本与各 PR 两两试合计算。[逐文件表](review-followup-2026-12-13.csv)中 `*_change` 仅表示本段改动，`*_conflicts` 列出冲突 PR 编号。27 条分段变更涉及 24 个不同路径，另 150 个路径只有冲突。#235 固定为[第十批 5b0c64c3](https://github.com/2667598938/yanshi/commit/5b0c64c35ed5cf01db398edac2c64f52e4d6ceb7)，三段均只冲突于根目录 README。其余提交沿用[原清单](branches-2026-12-12.csv)和 [#236](recovery-2026-12-12.md#本次增量)。

- **退款**与 #236 新增 `AdminManualOrdersView.vue` 和 `admin-manual-order-navigation.test.js` 冲突。核对原单可归属的权益、连续续期、并发退款和需复核的历史订单。保留 [#236 订单导航](regression-2026-12-12.md#已有候选修复)的筛选与刷新行为。
- **人工券**与 #230 新增营销路由、优惠券服务两处冲突，与 #236 新增 `services/operations.py` 和 `manual-order-receipt.test.js` 冲突。复核锁内原单归属、超时、改绑、重复履约及失败回滚。不能从履约测试通过推断旧券可以报价。
- **专注**与 #236 新增 `web/src/composables/useTimerOwnership.js` 和 `web/src/stores/timer.js` 冲突。合成候选应同时保留旧标签隔离与账号切换清理。重点核对[新快照模块](https://github.com/2667598938/yanshi/blob/c0bfff9c425a4fc28d894793a5123146b6ca59f6/web/src/stores/timerSnapshot.js)、写入点和恢复入口。

按[取回审阅分支的方法](review-2026-12-13.md#查找逐文件差异)补齐固定提交，再运行 `python tools/check_inventory.py reviews`。前两张表覆盖八段祖先关系和 40 组试合，检查器还会继续核对后续版本。两张表有重复路径，不能相加作为文件总数。显示零差异只表示清单与 Git 一致。

## 第八段复测

在独立临时目录按[第五段环境](review-2026-12-13.md#末段隔离复测)准备 Python 3.12、Node 24 及锁定依赖。将目标改为下方的完整提交号，按下面的文件范围运行。命令从整理仓库根目录开始。测试夹具使用合成账号和本地数据。本次复用锁文件相同的隔离环境。

```bash
ref=c0bfff9c425a4fc28d894793a5123146b6ca59f6
work=$(mktemp -d)
(
  set -eo pipefail
  git archive "$ref" server web | tar -x -C "$work"
  python3.12 -m venv "$work/venv"
  py="$work/venv/bin/python"
  "$py" -m pip install --require-hashes -r "$work/server/requirements.lock"
  (
    cd "$work/server"
    env -i PATH="$PATH" HOME="$work" ENVIRONMENT=test DATABASE_URL="sqlite:///$work/test.sqlite" \
      "$py" -m pytest -q app/tests/test_manual_{coupon_ownership,membership_refund}.py
  )
  cd "$work/web"
  npm ci
  ./node_modules/.bin/vitest run --maxWorkers=3 tests/{admin-manual-order-navigation,manual-order-receipt,focus-paused-reload,focus-save-retry,timer-active-fence,guest-timer-two-tabs,timer-lease,timer-lost-ownership,timer}.test.js
)
```

- 后端 22 项、前端 46 项通过。继续运行 `"$work/venv/bin/python" docs/development/replay-234/run.py --candidate "$ref"`。SQLite 升至 `9ce3a22bf947`，人工与沙箱下单都为 `active active 500 50001 active`，退出 3。对照券实付 1,520 分，幂等重试和取消返券通过。[第七段旧券证据](https://github.com/2667598938/yanshi/issues/234#issuecomment-7654809634)仍适用。
- 另开终端按[浏览器命令](replay-197/README.md#复测命令)将目标换成第八段。Chromium 158 实测 8 过 1 败，退出 3。[第七段](https://github.com/2667598938/yanshi/issues/197#issuecomment-7654900947)的暂停、恢复、直接保存三项失败已转为通过。三项均确认旧页仍持有第一轮、第二轮快照完整且重开恢复第二轮，第一轮只记一次，待同步队列为零。仅剩 `retry` 失败，900 秒源记录仍在，完成标记为 1，首次和两次重开记录数都是 0。公开游客入口和正式修复仍待验收。

## 迁移与恢复

[第六段退款迁移](https://github.com/2667598938/yanshi/blob/ce0173b891e9acc798feb57c6e3e65af7b1e99f2/server/alembic/versions/9ce3a22bf947_manual_membership_provenance.py)从钱包头 `f8c47a13e021` 升至 `9ce3a22bf947`。第七、八段的迁移目录与第六段一致。以下命令只读脚本，预期最后一项退出 1。

```bash
git diff --exit-code ce0173b891e9acc798feb57c6e3e65af7b1e99f2 c0bfff9c425a4fc28d894793a5123146b6ca59f6 -- server/alembic
python tools/check_integration.py --migrations-only c0bfff9c425a4fc28d894793a5123146b6ca59f6 \
  82329decb6ee7ae238042fa256ab4f87926cc8eb e213deff30a1def3612bed34a6605f02fb3816a1 \
  9a89aa829fca8bf29982ea04f6562b4abd1bd34e
```

**单线回退。** [第十批 SQLite 对照](https://github.com/2667598938/yanshi/pull/235)与[独立复核的 PostgreSQL 16.16 实验](https://github.com/2667598938/yanshi/pull/235#pullrequestreview-6315622710)均使用合成记录。升级后四个新增字段为 NULL，可回退并重升。分别只在 `manual_vip_fingerprint`、`membership_start`、`membership_end`、`membership_refund_review` 其中一列写入值，四次回退都被拒绝，版本和原记录保留。审查另记录了六份备份在独立新库恢复成功。

**组合仍阻断。** 本轮静态检查得到 71 份脚本、三个头 `51db6b2c73a8`、`9ce3a22bf947`、`f7a1c9e2b3d4`。上述审查将 #230、#231、#236 和第六段迁移放入临时图，从空库、主线、#230、#231、#236、钱包头、退款头执行标准单头升级，七次均因多头退出 255，版本、结构和样本保留。审查报告的矩阵 JSON SHA-256 为 `78a962839206c785d934c35df55cd489ccbbf1ab5092f8fed2e24d365aa467ef`。此处引述审查结果，本轮未取得原矩阵或重跑 PostgreSQL。正式迁移仍需在最终集成版本上验证单头升级、模型一致性和备份恢复。

**临时合并节点对照。** [第二十批独立审查](https://github.com/2667598938/yanshi/pull/235#pullrequestreview-6318698757)保留上述 71 份脚本，采用 #230 环境配置、第十段模型及 #231 的 AI 模型，在试验目录加了空节点 `review13local`，父节点为上述三个头。PostgreSQL 16.16 上同样七个起点均可升级、通过模型检查并再次升级。977 列的类型与可空性摘要相同，169 个外键均已验证，六个非空起点的会员、学习记录和 AI 消息保留。升级前后共 14 次备份还原到新库，目录与样本一致。审查所列结果 JSON 的 SHA-256 为 `32ea887891c5494dcacaec0f85cdf491b515f481234b07248cdec988e3d224b1`。

接手时先在最终产品提交核对唯一迁移头和模型，再按上述七种起点记录升级前后样本、重复升级及独立新库恢复结果。本轮只核对审查说明与原图，仓库没有这份临时合并迁移，不能以实验替代正式验收。
