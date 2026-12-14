# 全站布局 #238 接入对照

[开发导航](../README.md) · [接入顺序](../next.md#3拆开改版与跨模块修复) · [收藏墙跨日回放](../replay-237/README.md) · [依赖审计](../dependency-audit-2026-12-13.md#238-沿用收藏墙锁文件)

**[#238](https://github.com/2667598938/yanshi/pull/238) 已包含 #237，不能把两条 PR 当成互不相关的候选重复接入。** 2026-12-13 固定版本 [24f1703](https://github.com/2667598938/yanshi/commit/24f1703ba29d62fe10ea28a309749f61959ada3e) 相对主线有 46 条路径；真正的布局增量应从 #237 的 [caa509e9](https://github.com/2667598938/yanshi/commit/caa509e921e071d6bf28f5706c5544162b1552a2) 比到 24f1703，共两个提交、36 条路径。

| 层次 | 固定提交 | 如何使用 |
| --- | --- | --- |
| 主线 | `89aee4c7` | 当前共同基线 |
| #237 收藏墙 | `caa509e9` | Matter.js、收藏墙和计时归属；先看跨日缺口 |
| #238 布局首版 | `1af59302` | 页面、导航和后台布局增量 |
| #238 相册修正 | `24f1703` | 只展示已选梦校相册，去掉占位图和名称占位 |

若采用 #238，它已带上 #237。若 #237 先合入，更新 #238 基线后应只剩上表最后两个提交。只抽取布局时以 `caa509e9..24f1703` 为边界，不用 `main..24f1703` 的 46 条路径冒充布局改动。

## 固定冲突矩阵

下表用 `git merge-tree --write-tree` 对每一对固定提交独立计算。数目不能相加，也不代表功能已经兼容。

| 候选 | 与 #238 的冲突路径 | 接入提示 |
| --- | ---: | --- |
| #230 全站旧改版 | 68 | 两套全站布局不能整体叠加，按业务模块重取 |
| #231 AI 历史 | 2 | 只冲突 AI 预览页面和样式 |
| #232 网关可靠性 | 0 | 仍需组合测试和同一迁移头验收 |
| #236 累计修复 | 12 | 先保留数据修复和计时规则，再处理页面布局 |
| 第一段审阅 `review/dev` | 15 | 以第一段为起点逐段接入 |
| 第二至十段审阅 | 各 16 | 新增冲突随堆叠继承，不能跳段取最终树 |

#236 的 12 条冲突为：

```text
web/src/assets/styles/home-redesign.css
web/src/components/DesktopNav.vue
web/src/components/SchoolHero.vue
web/src/components/WorkspaceSection.vue
web/src/main.js
web/src/views/AdminView.vue
web/src/views/DreamWallView.vue
web/src/views/HomeView.vue
web/src/views/MeView.vue
web/src/views/StatsView.vue
web/tests/dream-wall.test.js
web/tests/school-hero.test.js
```

脚本不仅核对数量，也固定 #231、#232、#236 的路径集合。相同数量下替换了冲突文件同样会失败。#230 和十段审阅分支仍只固定数量，改动范围较大，出现变化时先重新导出逐文件清单。

## 逐路径取舍

不要对 12 个文件统一选“ours”或“theirs”。下表把 #236 已验证的修复与 #238 的布局目标分开，正式候选须同时满足两侧对应测试。

| 冲突路径 | 以哪一侧为骨架 | 必须带回的另一侧行为 |
| --- | --- | --- |
| `assets/styles/home-redesign.css` | #238 的整页新样式 | 用深色主题重新验证 #236 的不透底画布，不直接照搬旧选择器的三行补丁 |
| `DesktopNav.vue` | #238 的品牌栏、搜索和顶部工具 | #236 的键盘 Enter 导航与 `enterPrimaryPage`，并检查完整可读名称和焦点落点 |
| `SchoolHero.vue` | #238 的 `schoolWithAlbum` 和本校真实相册 | #236 的取消后焦点恢复、实时减少动效、手动切图、UTC+8 换日及不拿纹章充照片 |
| `WorkspaceSection.vue` | #238 的图标、横向滚动和内容容器 | #236 的命中尺寸、可换行标签、主题色与清晰的 `:focus-visible` |
| `main.js` | 两侧逐行合并 | 保留 #238 的 `campus.css`、`sections.css`，同时保留 #236 对账号 owner 和 `isSessionRejected` 的会话保护；富文本样式加载方式另按通知测试决定 |
| `AdminView.vue` | #236 的业务模板和确认流程 | 只把 #238 的折叠快捷入口、待办卡和窄屏布局套在已保留的队列、帮助和权限确认外层 |
| `DreamWallView.vue` | #238 的空相册和照片过滤 | 保留 #236 的 UTC+8 日期边界、待补照片语义和无全屏入口断言 |
| `HomeView.vue` | #238 的首页结构 | 逐项移入 #236 的任务顺延同步门控、可访问入口、校园行为和原回归，不以视觉相似代替 |
| `MeView.vue` | #238 的收藏墙插槽和个人中心布局 | #236 的“近七天”口径与不足 1 分钟显示；再跑收藏墙完成日回放 |
| `StatsView.vue` | #236 的统计计算 | 仅采用 #238 文案和布局，保留 `studyDayRows`、完成日次数、CSV 原记录与跨日口径说明 |
| `dream-wall.test.js` | 合并两侧用例 | 同时覆盖空相册、纹章过滤、UTC+8 换日和补图后状态 |
| `school-hero.test.js` | 合并两侧用例 | 同时覆盖本校照片去重、断网无占位、焦点恢复、减少动效和手动切图 |

建议先解 `main.js`、`HomeView.vue`、`StatsView.vue` 的账号、任务和统计行为，再解梦校组件与两份测试，最后处理导航、后台和样式。每一步都从固定测试名找行为来源，不按冲突块大小判断优先级。

其中 `MeView.vue`、`DreamWallView.vue` 和两份梦校测试会影响 #237 的收藏墙、跨日口径及 #238 的相册行为。解决源码冲突后再跑[跨午夜与账号切换回放](../replay-237/README.md#复测命令)，不能用单分支 CI 代替。当前 #238 与 #236 不能直接生成组合树，回放脚本在源码冲突处退出属于正确保护，不是已经验证业务一致。

## 重放清单

先取得上表和脚本内的固定提交，在仓库根目录运行：

```bash
python docs/development/replay-238/inventory.py
python tools/check_integration.py 89aee4c7 24f1703
python tools/check_dependency_audit.py 24f1703
```

第一条预期输出 `#237 + 2 layout commits`、`46/36` 路径以及上表冲突数并退出 0，同时核对 #231、#232、#236 的精确冲突集合。第二条核对 #238 单独接主线，预期无冲突、文档链接与迁移单头通过。第三条预期退出 1，因为 #238 沿用 #237 的新 `matter-js` 锁文件；应结合对应 CI 日志确认审计仍为相同 5 项中等风险，而不是把输入变化当成漏洞增加。

[#238 当前四项 CI](https://github.com/2667598938/yanshi/actions/runs/49121186100)通过，前端为 803 项通过、1 项跳过。它只证明该分支自身可构建和测试。接入前仍需：

1. 先确定 #237 跨午夜记录采用完成日的正式修复，再把 #236 或审阅分支的数据修复移入同一候选。
2. 对 12 条冲突逐条保留业务测试，再运行完整前后端、容器、迁移和[游客旧标签回放](../replay-197/README.md#升级时保留旧标签)。
3. 实机检查新布局的桌面、窄屏、浅深色与减少动效。PR 说明中的 5 所无相册学校及图片授权仍是内容验收项，不能由占位图掩盖。
