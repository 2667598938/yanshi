# 手工录分与历史分页

[开发顺序](../next.md) · [代码入口](../modules.md) · [#196 原验收](https://github.com/2667598938/yanshi/issues/196) · [二刷定位器复核](https://github.com/2667598938/yanshi/issues/196#issuecomment-7660461782)

**先让接口支持游标，再接入分页页面。** 2026-12-13 在临时副本中将 [#166 的读取逻辑](https://github.com/2667598938/yanshi/blob/0381e5cb59174fc815f26d2dd4e9c535c0906504/web/src/api/paperScores.js#L15-L24)与四版现有接口的响应配对。199 条时套卷和二刷页都能显示，达到 200 条时两页都提示“历史得分加载失败”，不显示部分统计。此现象发生在混用版本时。[主线套卷页](../../../web/src/views/PapersView.vue#L302)和[二刷页](../../../web/src/views/RetestView.vue#L182)只发一次无参数请求，501 条时只能读到 500 条。

[独立浏览器复验](https://github.com/2667598938/yanshi/issues/196#issuecomment-7668534396)补齐整页末尾。两个账号各 400 条交错记录，#165 前后端配套时，本人游标 0、399、799 分别返回 200、200、0 条。二刷矩阵续录第三刷 98 分后共 401 条，新增 0 星，旧账 5 星保留。只换为主线 API 后，游标 0 和 3 返回相同的 400 条，两页均报错。修复后要核对末尾空页、账号隔离和续录后的奖励。

## 接入顺序

1. 找回 [#165](https://github.com/2667598938/yanshi/pull/165) 中的[录分接口](https://github.com/2667598938/yanshi/blob/129c66bd031e1f71a7d07bf8a0d578f2ffc81d89/server/app/routers/v3.py#L223-L265)和回归用例。[#166](https://github.com/2667598938/yanshi/pull/166) 合入了 #165 的分支，#165 关闭时未合入 main。两个尖端的 Git 文件树均为 `b8993f2e1be82f33922168ce68cdb32743f1cbb4`，只需取一份。先在当前代码里核对按本人、科目和年份过滤，保留旧请求排序，带游标时按 ID 递增。测试整页后的空页和两个账号的数据隔离。
2. 一并核对[刷次](../../specification-baseline/spec/33-r0-08-paper-exam.md#L15)、[手工录分不自动发奖](../../specification-baseline/spec/33-r0-08-paper-exam.md#L24)和[旧流水保留](../../specification-baseline/spec/33-r0-08-paper-exam.md#L29)。主线[刷次上限与奖励](../../../server/app/routers/v3.py#L203-L266)会影响新页面。#230 对相同记录的奖励去重与停止发奖是两个验收项。
3. 再接入两页与共用读取函数，保留当前科目筛选、输入校验和账号切换保护。用已有二刷继续三刷，混合科目时检查趋势和均分。401 条用例在第二页模拟断线，重试从头开始，游标应为 `0 → 200 → 0 → 200 → 400`。未载完不得展示不完整统计或提交新分数，重试成功后应能保存原表单。最终候选还要单测切换账号、真实浏览器和网络中断。

## 四种历史长度

[API 用例](paper_api.py)通过临时 SQLite 和 FastAPI TestClient 获取响应。合成记录只含第一和第二刷，每年三科，插入顺序与旧排序一致。下表为连续请求各自返回的条数。无游标列是独立请求。

| 历史条数 | 五版不传游标 | #165 传游标 | 其余四版传游标 | 将其余四版响应交给 #165 两页 |
| --- | --- | --- | --- | --- |
| 199 | 199 | 199 | 199 | 显示 199 条录分、100 套一刷 |
| 200 | 200 | 200、0 | 200、200 | 第二次返回相同记录，加载失败 |
| 401 | 401 | 200、200、1 | 401、401 | 同上 |
| 501 | 500 | 200、200、101 | 500、500 | 同上 |

[页面用例](paper_views.js)挂载 #165 的两张 Vue 页面，用上述合成响应替换 HTTP 传输。读取函数每次请求 200 条，收到不足一页的结果才结束。其余四版均忽略 `after_id` 和 `limit`，末条 ID 没有前进，触发读取中止。40 项快照均吻合，其中 24 项预期加载失败。另在临时副本仅把 #165 的 200 条响应换成主线响应并保留成功断言，两页都失败。

## 五版复查

下表的前两列测试结果来自 [#166 原文件](https://github.com/2667598938/yanshi/blob/0381e5cb59174fc815f26d2dd4e9c535c0906504/web/tests/review-v3.test.js)。最后两列来自独立的 API 测试。每次先放入一笔 5 星光的历史流水，再按同科同年依次提交一、二、三刷，核对响应及数据库。

| 版本 | 原测试 | 仅改刷次定位器 | 三刷 HTTP | 各次新增星光 |
| --- | --- | --- | --- | --- |
| [#165](https://github.com/2667598938/yanshi/commit/129c66bd031e1f71a7d07bf8a0d578f2ffc81d89) | 15/15 | 原控件适用 | 200 | 0、0、0 |
| [main](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) | 9/15 | 10/15 | 400 | 5、5、未保存 |
| [#230](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb) | 7/15 | 8/15 | 400 | 5、5、未保存 |
| [#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | 9/15 | 10/15 | 400 | 5、5、未保存 |
| [第十段审阅版](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262) | 9/15 | 10/15 | 400 | 5、5、未保存 |

- 在四版测试副本将两处 `[aria-label="刷次"]` 换成 `.form-grid select`，二刷保存和删除用例随即通过。三刷仍预选 1，混合科目仍直接计算均分，跨页读取与两页断线重试共三项未通过。模拟请求没有到达第二页，不能据此断言重试后的表单已经丢失。
- #230 另有挖空卡片控件定位失败和趋势线颜色差异，单独复核，勿计为录分缺失。五版都保留旧流水。#165 另跑原有三项接口回归，包含 501 条历史和另一账号的隔离检查。

## 本地复现

在整理分支根目录执行。需要 Linux、Git、tar、Python 3.12 和 Node 24。先确保[脚本](run.py)中的五个完整提交已在本地，缺少时可用 `git fetch --no-tags origin <完整提交号>` 获取。只需 #165 尖端即可读取 #166 测试。以下统一使用固定主线的依赖，实测复用了已安装的 Python 3.12.16、Node 24.24.0 和 Vitest 4.1.12 环境。#165 的锁文件不同，未验证按该旧锁全新安装。

```bash
(
  set -eo pipefail
  deps=$(mktemp -d)
  git archive 89aee4c75d0fcfc61aec987359e27d28b3112d67 \
    server/requirements.lock web/package.json web/package-lock.json | tar -x -C "$deps"
  python3.12 -m venv "$deps/venv"
  "$deps/venv/bin/python" -m pip install --require-hashes -r "$deps/server/requirements.lock"
  (cd "$deps/web" && npm ci)
  "$deps/venv/bin/python" docs/development/replay-196/run.py "$deps/web/node_modules"
)
```

脚本在临时目录分别导出五个提交，只使用合成账号和测试库。查看首行 `Evidence` 路径下各短 SHA 目录内的 `vitest.json` 和 `server/paper-pages.json`。退出 0 表示原测试的通过数和失败项、接口断言、页面快照符合历史对照，含四次预期非零的 Vitest 运行。独立审查、正式修复和上线验收另计。#196 的[引导日期、梦校目录和设备旧值](profile.md)有独立回放。
