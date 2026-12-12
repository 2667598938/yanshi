# 2026-12-12 仓库盘点

[开发导航](README.md) · [开发顺序](next.md) · [分支明细 CSV](branches-2026-12-12.csv) · [逐文件 CSV](pr-paths-2026-12-12.csv)

复查时按[当前分支和开放 PR](verify-inventory.md#当前分支和开放-pr)识别增量，再按[共同祖先重算历史清单](verify-inventory.md#固定文件与冲突)。

本次补查见 [34 个待复核分支](review-2026-12-12.md)、[全站改版与 AI 集成检查](integration-2026-12-12.md)和 [Unbound 历史资料](../history/unbound.md)。下方统计仍对应整理分支建立前的固定版本。新增 #235 和 #236 后的差异见[累计修复接入检查](recovery-2026-12-12.md)。

盘点固定在整理分支建立前的 [main · 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)。[PR #229](https://github.com/2667598938/yanshi/pull/229) 已合入。该提交的前端、后端、容器、队列检查及镜像构建通过，部署作业跳过。服务器运行版本需另查。

## 文件和分支

逐项核对 GitHub 完整树与本地 Git 对象。1,696 个文件、154 棵目录树（含根）及提交哈希一致，根树为 `63bd61d095d52b6d1600d664dfb7c7cb775ca408`。本次按路径、内容哈希、文档引用和重点实现做检查，未给每个业务行为签署验收。

| 整理前范围 | 文件数 | 本次处置 |
| --- | ---: | --- |
| `docs/` | 896 | 其中 739 份位于工程基线。归类 36 份散放文档，原始归档、合同、证据保留原位 |
| `web/` | 393 | 包括 73 个视图目录内的 Vue 文件、137 个测试目录文件。保留路由与资源路径 |
| `server/` | 319 | 包括 58 个迁移目录文件、90 个测试目录文件。保留迁移链 |
| `rebuild/` | 39 | 隔离身份工程，有独立验收 |
| `deploy/` | 24 | 保留阿里云发布与共用构建文件 |
| 根文件、`.github/` 与 `tools/` | 25 | 统一入口、补可重复运行的文档检查 |

以主线提交的全部父链闭包（631 个提交）与 204 个远端分支头逐一比较，并关联当时 27 个开放 PR 和 9 个开放 Issue。分类互斥，CSV 保留每个完整 SHA。

| CSV 状态 | 数量 | 判定与处理 |
| --- | ---: | --- |
| `main` | 1 | 对照基线 |
| `in_main` | 142 | 分支顶端可从主线到达。清理前仍需核实是否保留长期分支、自动化引用和归档用途 |
| `open_pr` | 27 | 顶端不在主线父链，存在开放 PR。按下面的内容差异交接 |
| `review` | 34 | 顶端不在父链，且无同名开放 PR。检查压缩合并、挑选提交及独立证据。含 #229 来源、设计、审计和旧集成分支 |

**复核方法**　以固定 SHA 分页读取提交及其父节点，检查所有父节点均已计入，再对比分支头。完整克隆可用 `git merge-base --is-ancestor <head> <main-sha>` 复核。浅克隆的历史可能不全。压缩合并后，内容可能已落地但原提交不在父链，因此不得按此表直接批量删分支。

## 开放 PR 的逐路径比对

逐页读取每个 PR 的改动文件，按候选路径、Git blob SHA 与固定主线比较。删除项按主线是否也已删除判定。相同指目标内容一致，差异指同路径不同内容，缺位指候选路径在主线未找到。每行只统计该 PR 的变更，同一路径可能出现在多行。表中父 PR 表示合并目标分支，完整分支名见 CSV。

| PR | 内容 | 候选 | 目标 | 相同 | 差异 | 缺位 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| [#233](https://github.com/2667598938/yanshi/pull/233) 草稿 | docs: 后台开发与运营手册 | [a660622d](https://github.com/2667598938/yanshi/commit/a660622df7d1c86209b809d41ea81868005c9a6f) | main | 0 | 0 | 1 |
| [#232](https://github.com/2667598938/yanshi/pull/232) | 修复 AI 网关慢响应超时、长对话和模型不可用提示 | [740a93f6](https://github.com/2667598938/yanshi/commit/740a93f65554d3aea78f3887fbdc5ba7150bc407) | main | 0 | 12 | 0 |
| [#231](https://github.com/2667598938/yanshi/pull/231) | 修复 AI 学习场景、会话分支和模型可用状态 | [e213deff](https://github.com/2667598938/yanshi/commit/e213deff30a1def3612bed34a6605f02fb3816a1) | main | 0 | 14 | 3 |
| [#230](https://github.com/2667598938/yanshi/pull/230) | 全站设计补齐、AI 粒子与全盘审计修复 | [82329dec](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb) | main | 81 | 209 | 19 |
| [#228](https://github.com/2667598938/yanshi/pull/228) 草稿 | R1：已验收视觉资产集成与统一前端发布候选 | [53f13f47](https://github.com/2667598938/yanshi/commit/53f13f47cbf98fa842e156ca7e20c92200030ff4) | main | 43 | 21 | 1 |
| [#227](https://github.com/2667598938/yanshi/pull/227) 草稿 | UB-03B 首页校园照片交叉切换 | [2e9aebce](https://github.com/2667598938/yanshi/commit/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189) | #226 | 0 | 3 | 13 |
| [#226](https://github.com/2667598938/yanshi/pull/226) 草稿 | UB-04B 梦校墙相册与共享全屏转场 | [f3855948](https://github.com/2667598938/yanshi/commit/f38559483fe187f3319cae5742f097fef9836b3f) | #225 | 3 | 3 | 10 |
| [#225](https://github.com/2667598938/yanshi/pull/225) 草稿 | UB-03B 基于真实路由的页面搜索 | [2f1b493d](https://github.com/2667598938/yanshi/commit/2f1b493d9e1a4a8f6c49184180d058bacd46e9f2) | #224 | 2 | 5 | 9 |
| [#224](https://github.com/2667598938/yanshi/pull/224) 草稿 | UB-07 Motion Studio 专注物件验收 | [3dab86b1](https://github.com/2667598938/yanshi/commit/3dab86b115621ddd3a34bfe746856adbe3c82bee) | #223 | 7 | 3 | 14 |
| [#223](https://github.com/2667598938/yanshi/pull/223) 草稿 | UB-04B 单日可排时间预览 | [d8f0ec24](https://github.com/2667598938/yanshi/commit/d8f0ec24e711fcab9954127d952d29e4006f4073) | #222 | 5 | 0 | 10 |
| [#222](https://github.com/2667598938/yanshi/pull/222) 草稿 | UB-04B 日历内完成、重开与关联专注 | [5e863154](https://github.com/2667598938/yanshi/commit/5e863154af3bb3b830cd5aea8e33cc6827c13b99) | #221 | 0 | 4 | 8 |
| [#221](https://github.com/2667598938/yanshi/pull/221) 草稿 | UB-04B 从选中日期直接新建任务 | [4da3709c](https://github.com/2667598938/yanshi/commit/4da3709c2b89b30e3638a00610670eaab31c6b7a) | #220 | 1 | 4 | 5 |
| [#220](https://github.com/2667598938/yanshi/pull/220) 草稿 | UB-04B 日排期预算与估时负荷 | [0a960aac](https://github.com/2667598938/yanshi/commit/0a960aaca72c5db37ffd39c181d8e2f9b8e8c13c) | #219 | 7 | 4 | 5 |
| [#219](https://github.com/2667598938/yanshi/pull/219) 草稿 | UB-04B 月历与单日任务排期 | [d36e3ea5](https://github.com/2667598938/yanshi/commit/d36e3ea5cc1f770043022fbabaac5c0b16d9d269) | #218 | 1 | 5 | 7 |
| [#218](https://github.com/2667598938/yanshi/pull/218) 草稿 | 统计日详情联动指定日期排期 | [8bfa1869](https://github.com/2667598938/yanshi/commit/8bfa1869b91b09d4b166dc419313447181f77365) | #217 | 1 | 7 | 4 |
| [#217](https://github.com/2667598938/yanshi/pull/217) 草稿 | 本人任务周排期 | [b46f2439](https://github.com/2667598938/yanshi/commit/b46f24392bf75246e425041a5ddca56dd5bb2fbf) | #216 | 2 | 8 | 6 |
| [#216](https://github.com/2667598938/yanshi/pull/216) 草稿 | 旧 AI 会话续接成功的历史问答 | [8a2466aa](https://github.com/2667598938/yanshi/commit/8a2466aa4d1ae69198e4484a133595fdb7a3fb60) | #215 | 4 | 2 | 3 |
| [#215](https://github.com/2667598938/yanshi/pull/215) 草稿 | 分群预览随筛选条件更新 | [bd12bb71](https://github.com/2667598938/yanshi/commit/bd12bb71e1b6030dcd31767358e35115c3784f3c) | #214 | 2 | 3 | 6 |
| [#214](https://github.com/2667598938/yanshi/pull/214) 草稿 | 订单详情遵循支付渠道状态 | [73767daa](https://github.com/2667598938/yanshi/commit/73767daa6f03ddc521cec7823c7455be2f08861b) | #213 | 1 | 4 | 5 |
| [#213](https://github.com/2667598938/yanshi/pull/213) 草稿 | 网站装修与审计同事务提交 | [09c8f1a9](https://github.com/2667598938/yanshi/commit/09c8f1a9c3a72f3de9d11663472cb716a86a1f39) | #212 | 3 | 4 | 5 |
| [#212](https://github.com/2667598938/yanshi/pull/212) 草稿 | 按展位和受众返回公告 | [5e0184a7](https://github.com/2667598938/yanshi/commit/5e0184a79cd54686e9513a356d4f330453dbbbce) | #211 | 0 | 5 | 4 |
| [#211](https://github.com/2667598938/yanshi/pull/211) 草稿 | 公告与消息重连补读 | [6ab9c4a6](https://github.com/2667598938/yanshi/commit/6ab9c4a66df8721f74440de7581dfb7df5752ede) | #210 | 4 | 4 | 4 |
| [#210](https://github.com/2667598938/yanshi/pull/210) 草稿 | 认证渠道状态与找回密码 | [91e88f1f](https://github.com/2667598938/yanshi/commit/91e88f1fa3b806794fdd9c408b12c53fab68de32) | #209 | 2 | 5 | 6 |
| [#209](https://github.com/2667598938/yanshi/pull/209) 草稿 | 真实学习统计动效与交接 | [628ff551](https://github.com/2667598938/yanshi/commit/628ff55127ba6f361970456db304ba7df32be897) | #208 | 1 | 2 | 6 |
| [#208](https://github.com/2667598938/yanshi/pull/208) 草稿 | 双空间与考研首页 | [86c3cc7d](https://github.com/2667598938/yanshi/commit/86c3cc7df67b9815ea90bf3863f58178df500bf7) | #207 | 1 | 3 | 7 |
| [#207](https://github.com/2667598938/yanshi/pull/207) 草稿 | 六种专注计时物件 | [ade9d443](https://github.com/2667598938/yanshi/commit/ade9d44384a4124c4c07bb9e64f8bfe81cf9d100) | #206 | 6 | 3 | 10 |
| [#206](https://github.com/2667598938/yanshi/pull/206) 草稿 | 品牌开场与认证界面 | [90183845](https://github.com/2667598938/yanshi/commit/90183845343f0a7ecfd3c7cfc1210440c6767a29) | main | 5 | 11 | 12 |

### 需要保留的工作

- #206–#227 是一条连续的 22 个草稿 PR 链。缺位路径均在 `docs/unbound/`。#228 的 65 个变更路径中有 43 个内容一致，21 个存在差异，另有一份发布说明缺位。#229 已整合其中的业务改动。需对剩余差异和演示证据逐项复核，保留独立贡献。
- #230 的 309 个路径中有 81 个与主线一致。它与 #231、#232 分别重叠 10、5 个文件。GitHub 判定与主线冲突。[后端运行日志](https://github.com/2667598938/yanshi/runs/148869880498)记录 649 通过、1 失败、1 跳过。`test_sync_log_prune_and_full_resync_signal` 已通过删除数量断言，在 `caplog.text` 为空时失败。先定位日志隔离和测试顺序，保留清理水位、过期客户端全量重拉的业务断言。
- #231 与 #232 分别直接或经三次提交基于同一主线，各自检查通过。用 `git merge-file --stdout --diff3 <232> <main> <231>` 对两边 6 个同名变更逐一试合，未写回业务文件。`ai_wallet.py`、`AiView.vue`、`ai-view.test.js` 分别有 3、1、1 处文本冲突。`schemas/ai.py`、`services/ai_gateway.py` 与 `test_ai_isolated_wallet.py` 可自动合并，组合行为仍须实测。
- #233 原稿在根层 `docs/`，本次已按实现与拟议职责重新整理为[后台手册](../operations/admin-development-operations-handbook.md)。原 PR 仍保留。#230 内 5 份运营说明已逐项标注映射，整合时保留各候选的交接证据。
- 旧交接提到的短提交号 `ee662df` 在本次 GitHub 提交查询中未找到。订单切换、限流恢复和旧错题同步需要回放场景，不能仅凭旧记录认定已经合入或遗失。
