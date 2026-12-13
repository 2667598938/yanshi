# 复核分支和 PR 清单

[开发导航](README.md) · [原始盘点](inventory-2026-12-12.md) · [累计修复](recovery-2026-12-12.md) · [检查脚本](../../tools/check_inventory.py)

接手时先用 `refs` 查远端变化，再用 `paths` 验证历史清单，或用 [`reviews` 复核十段审阅分支](review-guest-mobile-2026-12-13.md#接入顺序)。三项都不会改写清单、工作区、暂存区和分支指向。

## 当前分支和开放 PR

在整理分支根目录运行。只查分支时执行 `python tools/check_inventory.py refs`。它直接调用 `git ls-remote --heads origin`，因此本地只跟踪少数分支也能比较全部可见分支。输出含 `PR metadata NOT checked` 时没有检查 PR 状态。

一起查 PR 时，使用有仓库读取权限的 GitHub CLI 导出全部开放 PR。下面的 Bash 命令只保留检查需要的字段。两份导出可在本地离线重用，注意不要把旧结果当成当前状态。

```bash
snapshot=$(mktemp -d)
git ls-remote --heads origin > "$snapshot/heads" &&
gh api --paginate 'repos/2667598938/yanshi/pulls?state=open&per_page=100' \
  --jq '[.[] | {number,state,draft,head:{ref:.head.ref,sha:.head.sha,repo:{full_name:.head.repo.full_name}},base:{ref:.base.ref,repo:{full_name:.base.repo.full_name}}}]' \
  > "$snapshot/pulls.json" &&
python tools/check_inventory.py refs --heads "$snapshot/heads" --pulls "$snapshot/pulls.json"
```

- 对照范围包含[原 204 个分支](branches-2026-12-12.csv)、[#236 的固定版本](recovery-2026-12-12.md#本次增量)、#235、[前五段](review-2026-12-13.md)、[第六至八段](review-followup-2026-12-13.md)、[第九、十段](review-guest-mobile-2026-12-13.md)、[成就收藏墙](#成就收藏墙增量)和[#238 全站布局](replay-238/README.md)。#235 默认与执行时的本地 `HEAD` 比较。在其他分支上复核时加 `--organization-ref` 和独立确认的整理提交号。主线合入后保留原始快照，下一次盘点另行标注基线。
- PR 按编号比较来源仓库、来源分支、提交号、目标分支和草稿状态。原快照中 #230、#231、#232 以及后来加入的 #235、#237、#238 为非草稿。新增或缺少的 PR 需到 GitHub 核对，缺少可能是合并、关闭或导出不完整。脚本不判断合并结论。
- `head disagrees` 表示 PR 来源提交与同期分支列表不一致，先重新采集两份数据。`recheck target` 表示目标已变化或缺失。例如 #207 来源分支移动时，#208 自身提交未动也要复查。目标版本取自分支列表，避免把较早的 PR 基准提交误当成当前分支尖端。

## 成就收藏墙增量

2026-12-13 新增 [#237](https://github.com/2667598938/yanshi/pull/237)（`feat/me-achievement-wall` → `main`）。[2dfcaeeb](https://github.com/2667598938/yanshi/commit/2dfcaeeb2c4a0088af73768137f3fa67e95dbdd4) 直接基于 `89aee4c7`，仅改 11 个前端文件。纳入 `refs` 后比对 217 个分支、30 个开放 PR。原 `paths` 的 978 条记录和 `reviews` 的十段历史对照保持原范围。

随后 `refs` 更新至 [caa509e9](https://github.com/2667598938/yanshi/commit/caa509e921e071d6bf28f5706c5544162b1552a2)。第二个提交仅修改收藏墙组件、物理效果与测试，未变更锁文件。以下命令也可将 `2dfcaeeb` 替换为 `caa509e9`，与 #230 的 59 个冲突路径相同。**[跨午夜试合](replay-237/README.md)发现 #236、第八段和第十段与收藏墙组合时，连续学习天数与明细存在差异。**

1. 先核对[新依赖和审计差异](dependency-audit-2026-12-13.md#收藏墙的依赖变化)。#237 与 #235、#236、十段审阅候选分别试合均无 Git 冲突。#236 和十段审阅候选都与它同时改了 `timer.js` 和 `MeView.vue`。保留[完整番茄计数](https://github.com/2667598938/yanshi/blob/2dfcaeeb2c4a0088af73768137f3fa67e95dbdd4/web/src/stores/timer.js#L175-L180)，再按 [#197 混版回放](replay-197/README.md#升级时保留旧标签)复查旧页、切换账号和重复结算，核对收藏墙记录归属。
2. 接 #230 改版时，[个人名片插槽](https://github.com/2667598938/yanshi/blob/2dfcaeeb2c4a0088af73768137f3fa67e95dbdd4/web/src/components/ProfileCard.vue#L115)与[按账号挂载的页面](https://github.com/2667598938/yanshi/blob/2dfcaeeb2c4a0088af73768137f3fa67e95dbdd4/web/src/views/MeView.vue#L159-L161)一起处理。#230 与主线试合有 58 个冲突路径，换成 #237 后有 59 个，唯一新增的是 `web/src/components/ProfileCard.vue`，`MeView.vue` 已在原冲突中。提交前复跑 [收藏墙测试](https://github.com/2667598938/yanshi/blob/2dfcaeeb2c4a0088af73768137f3fa67e95dbdd4/web/tests/achievement-wall.test.js)，实体手机倾斜体验仍待验证。

2026-12-13 随后新增的 [#238](https://github.com/2667598938/yanshi/pull/238) 已包含 #237。`refs` 固定到 `24f1703` 后覆盖 218 个分支、31 个开放 PR，历史 `paths` 和 `reviews` 仍不改写。[堆叠边界和固定冲突矩阵](replay-238/README.md)区分相对主线的 46 条路径与真正布局增量的 36 条路径，并列出 #236 的 12 条冲突。

取得上述提交后在根目录运行。后两条试合均预期退出 1，分别比较输出中以 `conflict:` 开头的路径。试合仅核对源码冲突、文档和迁移，不执行组件测试。

```sh
git diff --name-status 89aee4c7 2dfcaeeb
python tools/check_integration.py HEAD 2dfcaeeb
python tools/check_integration.py 89aee4c7 82329dec
python tools/check_integration.py 2dfcaeeb 82329dec
```

## 检查固定提交链接

`python tools/check_docs.py` 验证本地相对链接。若文档引用其他分支的代码或历史证据，另跑[固定链接检查](../../tools/check_pinned_links.py)。例如同一文件在主线有 300 行，在被引用版本只有 200 行，指向后者第 250 行的链接会报错。

```bash
python tools/check_pinned_links.py
```

如需同时复核 [#235](https://github.com/2667598938/yanshi/pull/235) 的说明，可先用已登录的 GitHub CLI 保存正文。只有取正文这一步需要访问 GitHub。

```bash
snapshot=$(mktemp -d)
gh pr view 235 --repo 2667598938/yanshi --json body --jq .body > "$snapshot/pr.md" &&
  python tools/check_pinned_links.py --pr-body "$snapshot/pr.md"
```

| 退出码 | 如何处理 |
| --- | --- |
| 0 | 本地可解析全部受检链接。看输出中的链接和版本数量，确认覆盖了预期材料。 |
| 1 | 按文件与行号定位，`<PR>` 代表 PR 正文。核对提交类型、文件与目录、大小写、行号或章节。历史原件保留，在可维护的入口补正。 |
| 2 | 检查不完整。浅克隆可能缺少历史对象。对照 `unavailable revision` 后的完整 SHA 和来源，确认属于本仓库后按需运行 `git fetch --no-tags origin <完整SHA>`，再复查。若同时报告链接错误也要处理。读取文件或 Git 失败时先排除环境问题。 |

工具从 Git 索引取得 Markdown 文件名，读取工作区正文，忽略行内代码和围栏示例。只检查本仓库指向 40 位提交号的 GitHub `commit`、`blob`、`tree` 行内链接。路径和行号取自对应提交，Markdown 章节使用与本地检查相同的规则。脚本不联网、不检出旧代码、不执行目标文件。分支名、短 SHA、Issue、审查评论、Actions 和外站需另查。行号存在也要人工确认所指逻辑。

## 按提交复核整理交接

[第二十批独立审查](https://github.com/2667598938/yanshi/pull/235#pullrequestreview-6318698757)覆盖 [a5d8c4e3](https://github.com/2667598938/yanshi/commit/a5d8c4e3b8d9c8bafb641d2f7112c819fa2e9bb1) 及之前的 21 个提交、175 条摘要。审查另从两棵树重建首批 93 条路径，报告的 `first-batch.tsv` SHA-256 为 `92e8dc2224b4d03d57a211f4b112b5338cae87342c504555a896a4acc9497f57`。原台账仍只登记首批 6 条。GitHub 状态为同账号 COMMENTED，后续增量另审。

核对 [#235](https://github.com/2667598938/yanshi/pull/235) 时，先从 GitHub 确认候选的完整 SHA。使用带有[检查脚本](../../tools/check_handoff.py)的工作树，传入该 SHA。省略参数时检查本地 `HEAD`。下面用[第十六批](https://github.com/2667598938/yanshi/commit/cc48598b89872e7250a267ef8faecd234dfabc14)作为可重复的例子。

```bash
python tools/check_handoff.py cc48598b89872e7250a267ef8faecd234dfabc14
```

每行左侧是[交接台账](../specification-baseline/management/HANDOFF-REGISTER.json)里的 `code_base_ref` 前缀，右侧是**写入这条交接的完整提交号**。用右侧提交读取当时的文件。前三次交接最初在数组开头，后来移至末尾，按任务和父提交查找可避开位置变化。第二次提交还给首条补了 PR、候选号和 CI 记录。

- 示例应有 17 个提交、144 条 SHA-256 全部匹配。若直接用第十六批的文件对照所有旧摘要，84 条会因后续编辑而不同。可用下面的命令手工核对首条的开发顺序文档。
- [首批](https://github.com/2667598938/yanshi/commit/6cee00653d5dfde6e6370a2cc7c078f3b8c5ab32)仅登记 6 条摘要。排除交接台账自身、将 36 次移动各计为删除和新增两个路径，实际涉及 93 个路径。输出 `6/93` 和 `87 unlisted path changes` 如实保留这一缺口。用第二条命令按重命名查看整个首批差异。
- 后续提交逐一比对改动路径与摘要，检查既有记录保留情况。允许的范围为 `docs/`、`tools/`、根目录的 README 和贡献指南。范围检查只看路径，内容和用途仍需人工审查。

```bash
git cat-file blob 6cee00653d5dfde6e6370a2cc7c078f3b8c5ab32:docs/development/next.md | sha256sum
git diff --stat -M 89aee4c75d0fcfc61aec987359e27d28b3112d67 6cee00653d5dfde6e6370a2cc7c078f3b8c5ab32
```

退出码 0 表示所列摘要和历史范围复核通过。退出码 1 时先核对提交和路径，缺对象时补齐从固定基线到候选的线性历史。合并或压缩后请传原始 PR 尖端，合并结果另做[集成检查](recovery-2026-12-12.md#复查任意两个提交)。脚本只读本地 Git 对象，不执行台账中的命令。CI、独立审查与上线验收分别核对。

## 三个新增审阅分支

以下为第九批快照。后续新增凭证与邮箱注册两段，见[五段对照与验收记录](review-2026-12-13.md)。

2026-12-13 首次复核时在 206 个已知分支之外发现以下三个分支，已纳入 `refs` 的对照范围。共 209 个分支，29 个开放 PR。未查到这三个尖端的开放 PR 或 Actions 运行记录。它们共用前面的提交，按下表从上往下审阅每段增量，避免把同一批改动合入多次。

| 分支与固定提交 | 相对上一行的改动（首行相对 main） | 与 #230 / #231 / #232 / #236 分别试合的冲突路径数 |
| --- | --- | --- |
| [review/yanshi-dev-20261212](https://github.com/2667598938/yanshi/commit/f778c5caa5facbd83a087724938d2beb121bf4ac) | 2 个提交，339 条路径。先查账号、同步和订单，再看钱包流式输出、重连与结算。 | 105 / 4 / 7 / 75 |
| [review/yanshi-extras-20261212](https://github.com/2667598938/yanshi/commit/f07604e28388bbe982323073aac00fa799fd7544) | 1 个提交，25 条路径。单独核对七组增量，包括部署脚本、页面和测试。 | 107 / 4 / 7 / 75 |
| [review/yanshi-ai-receipt-20261212](https://github.com/2667598938/yanshi/commit/0722af9b0fe23b54ffb787926a3d9858e15ddaad) | 2 个提交，8 条路径。区分用量待核和断流，复核页面测试及格式调整。 | 107 / 4 / 7 / 75 |

三者分别与 [#235 第八批](https://github.com/2667598938/yanshi/commit/2cf0ee506c4053da9a1742bfa7de57a01d967908)试合均只冲突于根目录 `README.md`。接入时保留整理后的导航和单执行者入口，逐项核对候选的模型授权说明、离线演示验证和管理员恢复说明。处理后再查链接。冲突数按每对提交独立计算，不能相加。

- 三个版本的 `server/app/services/coupon.py`、`web/src/stores/timer.js` 和 `web/src/db/index.js` 与 #236 相同。其他文件仍可能影响行为，按 [#234 旧库](replay-234/README.md)和 [#197 双标签](replay-197/README.md)在最终候选上重跑。文件一致无法证明修复完成。
- 相对 #236，三者的迁移目录只多 [f8c47a13e021](https://github.com/2667598938/yanshi/blob/0722af9b0fe23b54ffb787926a3d9858e15ddaad/server/alembic/versions/f8c47a13e021_wallet_stream_outcome.py)，承接 `e40b76fd213a`。新列已有非空记录时脚本会拒绝降级。后续已补[第五段 SQLite 回退对照](review-2026-12-13.md#钱包迁移回退边界)。此前的 [PostgreSQL 组合实验](recovery-2026-12-12.md#三个迁移头如何处理)未覆盖这个版本。

在已取得以上固定提交的仓库中复核末段。前两条命令检查祖先关系，返回 0 表示后者已包含前者。最后两项预计均返回 1，分别列出与 #236 的 75 个冲突，以及四个候选叠加后的 70 个迁移和三个头 `51db6b2c73a8`、`f7a1c9e2b3d4`、`f8c47a13e021`。静态检查不执行数据库升级。

```bash
dev=f778c5caa5facbd83a087724938d2beb121bf4ac
extras=f07604e28388bbe982323073aac00fa799fd7544
receipt=0722af9b0fe23b54ffb787926a3d9858e15ddaad
recovery=9a89aa829fca8bf29982ea04f6562b4abd1bd34e
git merge-base --is-ancestor "$dev" "$extras"
git merge-base --is-ancestor "$extras" "$receipt"
git diff --no-renames --name-status "$extras" "$receipt"
python tools/check_integration.py "$receipt" "$recovery"
python tools/check_integration.py --migrations-only "$receipt" \
  82329decb6ee7ae238042fa256ab4f87926cc8eb e213deff30a1def3612bed34a6605f02fb3816a1 "$recovery"
```

## 固定文件与冲突

在有相关历史对象的检出中执行以下命令，无需访问 GitHub API。若只取了主线，先按[分支清单](branches-2026-12-12.csv)获取相关候选及其目标分支，另取 `fix/local-candidate-recovery`。远端已前进时仍要保留原提交对象。

```bash
python tools/check_inventory.py paths
```

脚本逐项重算[原 27 个 PR 的 713 条记录](pr-paths-2026-12-12.csv)和 [#236 的 265 条记录](recovery-paths-2026-12-12.csv)。#235 自身不属于这两份历史清单。改动类型按候选和其**当时目标分支的共同祖先**计算，重命名拆成删除与新增。两侧文件对象号分别取自固定主线和候选。例如 #208 相对 #207 计算改动，而 `main_blob` 仍取主线文件。

2026-12-13 复核时，下面三个 PR 的共同祖先早于[固定主线 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)。两种算法的统计用途不同。

| PR | 共同祖先 | PR 引入的路径数 | 直接比较主线与候选的差异路径数 |
| --- | --- | ---: | ---: |
| [#206](https://github.com/2667598938/yanshi/pull/206) | [4bb15f9a](https://github.com/2667598938/yanshi/commit/4bb15f9aff7abf229f6b4b6b22a38c05c81e0188) | 28 | 270 |
| [#228](https://github.com/2667598938/yanshi/pull/228) | [ece85801](https://github.com/2667598938/yanshi/commit/ece858010d78e327713c86dc09732d0ec9900be1) | 65 | 110 |
| [#230](https://github.com/2667598938/yanshi/pull/230) | [c206e219](https://github.com/2667598938/yanshi/commit/c206e219f35026ea460ee77f0e3dd81d1520bc66) | 309 | 231 |

以 #230 为例，第一条差异命令用于复核 PR 清单，第二条用于看两个版本还差哪些内容。直接比较会包含主线后来独有的修改，也会略去双方已改成相同内容的路径。

```bash
base=89aee4c75d0fcfc61aec987359e27d28b3112d67
head=82329decb6ee7ae238042fa256ab4f87926cc8eb
git diff --no-renames --name-only "$base...$head"
git diff --no-renames --name-only "$base" "$head"
```

脚本还用 `git merge-tree --write-tree` 分别试合 #236 与 #228、#230、#231、#232，生成本地临时 Git 对象。输出中 `55 of 86` 表示与 #230 的全部 86 个冲突路径中，55 个属于 #236 的变更清单。其余 31 个不在该表的记录范围内。进一步检查合成文档和迁移头，见[试合检查](recovery-2026-12-12.md#复查任意两个提交)。

## 退出码

| 退出码 | 处理 |
| --- | --- |
| 0 | 所选范围与清单一致。实际候选仍需验证 CI、独立审查和业务行为。 |
| 1 | 有差异。按输出核对分支、PR、文件或冲突标记，保留原始证据。差异条数可能包含同一改动影响的多个 PR。 |
| 2 | 检查未完成。检查导出格式、重复记录、网络与 Git 历史。缺少共同祖先或比较区间有浅克隆截断时先补齐历史，有多个共同祖先时单独复核。 |
