# Unbound 设计与验收资料

[历史索引](README.md) · [主线模块](../development/modules.md) · [分支复核](../development/review-2026-12-12.md) · [逐文件对照](../development/pr-paths-2026-12-12.csv)

找旧版截图、回归记录和设计确认时，先从这里进入。下列链接都指向固定提交，旧测试结果只适用于当时的版本。集成时保留当前主线的功能和修复，按场景重新验收。

## 五个设计来源

| 设计 | 原始资料 | 复核重点 |
| --- | --- | --- |
| 首页 V3 | [说明](https://github.com/2667598938/yanshi/blob/8e6f90a3a103f0f0174c4b7083885c2465ef6c8c/docs/unbound/approved-designs/home-v3/README.md) · [目录](https://github.com/2667598938/yanshi/tree/8e6f90a3a103f0f0174c4b7083885c2465ef6c8c/docs/unbound/approved-designs/home-v3) | 首页动效、展开与收起、桌面和手机布局 |
| 登录 V4 | [说明](https://github.com/2667598938/yanshi/blob/8c0c7875046bea28c78391e9dcc33eba422f8bb4/docs/unbound/approved-designs/login-v4/README.md) · [目录](https://github.com/2667598938/yanshi/tree/8c0c7875046bea28c78391e9dcc33eba422f8bb4/docs/unbound/approved-designs/login-v4) | 开场、登录及弹窗交互 |
| 学习空间 R1 | [说明](https://github.com/2667598938/yanshi/blob/f000dbb1b095ef2f872e5cb24607e4ebc503c511/docs/unbound/approved-designs/space-r1/README.md) · [目录](https://github.com/2667598938/yanshi/tree/f000dbb1b095ef2f872e5cb24607e4ebc503c511/docs/unbound/approved-designs/space-r1) | 切换、选中状态和转场 |
| 专注 R3 | [说明](https://github.com/2667598938/yanshi/blob/88653964b6f68f3b58a4c485c4cfe3c771303768/docs/unbound/focus-r3-integration/README.md) · [目录](https://github.com/2667598938/yanshi/tree/88653964b6f68f3b58a4c485c4cfe3c771303768/docs/unbound/focus-r3-integration) | 物件切换、计时状态和回归记录 |
| AI 二维版 | [说明](https://github.com/2667598938/yanshi/blob/cae2f003a1f519c902b1d672d676023cf3ba72fb/docs/unbound/approved-designs/ai-2d-fluid/README.md) · [目录](https://github.com/2667598938/yanshi/tree/cae2f003a1f519c902b1d672d676023cf3ba72fb/docs/unbound/approved-designs/ai-2d-fluid) | 流体背景与聊天内容可读性 |

## 从 #206 到 #227 的资料

截至 [#227 的候选提交](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/)，`docs/unbound/` 下有 **105 份文件**。其中 7 份为交接和索引，其余 98 份按下表的 23 个场景存放。对照 [#228 的发布说明](https://github.com/2667598938/yanshi/blob/53f13f47cbf98fa842e156ca7e20c92200030ff4/docs/unbound/release-r1-checkpoint.md) 和 [#230 的设计说明](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/docs/unbound/design-system.md) 时，注意这两个候选的同名目录各只有一份文件。此前的 105 份资料在固定主线 `89aee4c7` 上均无同路径文件。

- [总览](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/README.md) · [交接](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/HANDOFF.md) · [动效说明](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/motion.md)
- [前端路由](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/routes.tsv) · [前端页面](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/frontend-surfaces.tsv) · [服务端路由](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/server-routes.tsv) · [工程来源](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/engineering-sources.tsv)

每行的「资料」打开该场景在 #227 的完整目录。「记录」打开同一目录内的 `run.json`。同一场景在不同 PR 中有更新时，保留所有相关 PR 号。有些目录只含截图摘要，无法据此还原原图。

| 场景 | 相关 PR | 文件数 | 固定链接 |
| --- | --- | ---: | --- |
| 品牌开场 | [#206](https://github.com/2667598938/yanshi/pull/206) | 6 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/brand) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/brand/run.json) |
| 专注计时物件 | [#207](https://github.com/2667598938/yanshi/pull/207) | 8 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/focus) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/focus/run.json) |
| 双空间与考研首页 | [#208](https://github.com/2667598938/yanshi/pull/208) | 4 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/workspaces) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/workspaces/run.json) |
| 统计页与数据复查 | [#209](https://github.com/2667598938/yanshi/pull/209)、[#215](https://github.com/2667598938/yanshi/pull/215) | 4 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/statistics) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/statistics/run.json) |
| 登录渠道和密码找回 | [#210](https://github.com/2667598938/yanshi/pull/210) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/auth) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/auth/run.json) |
| 公告和消息重连 | [#211](https://github.com/2667598938/yanshi/pull/211) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/realtime) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/realtime/run.json) |
| 公告展位及受众 | [#212](https://github.com/2667598938/yanshi/pull/212) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/notice-placement) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/notice-placement/run.json) |
| 装修版本与审计 | [#213](https://github.com/2667598938/yanshi/pull/213) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/appearance-audit) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/appearance-audit/run.json) |
| 支付渠道与订单详情 | [#214](https://github.com/2667598938/yanshi/pull/214) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/payment-availability) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/payment-availability/run.json) |
| 分群条件预览 | [#215](https://github.com/2667598938/yanshi/pull/215) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/segment-preview) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/segment-preview/run.json) |
| 旧 AI 会话续接 | [#216](https://github.com/2667598938/yanshi/pull/216) | 1 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/ai-history) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/ai-history/run.json) |
| 任务周排期 | [#217](https://github.com/2667598938/yanshi/pull/217)、[#219](https://github.com/2667598938/yanshi/pull/219) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/task-week-planner) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/task-week-planner/run.json) |
| 统计日详情与排期 | [#218](https://github.com/2667598938/yanshi/pull/218) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/stats-task-planning) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/stats-task-planning/run.json) |
| 月历与单日视图 | [#219](https://github.com/2667598938/yanshi/pull/219) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/task-calendar-views) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/task-calendar-views/run.json) |
| 当日排期与估时 | [#220](https://github.com/2667598938/yanshi/pull/220) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/task-day-budget) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/task-day-budget/run.json) |
| 从日历新建任务 | [#221](https://github.com/2667598938/yanshi/pull/221) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/calendar-task-creation) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/calendar-task-creation/run.json) |
| 日历内完成、重开与专注 | [#222](https://github.com/2667598938/yanshi/pull/222) | 5 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/calendar-task-actions) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/calendar-task-actions/run.json) |
| 每日可排时间 | [#223](https://github.com/2667598938/yanshi/pull/223) | 6 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/calendar-capacity) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/calendar-capacity/run.json) |
| 动效预览和番茄帧 | [#224](https://github.com/2667598938/yanshi/pull/224) | 10 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/motion-studio) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/motion-studio/run.json) |
| 页面搜索 | [#225](https://github.com/2667598938/yanshi/pull/225) | 6 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/page-search) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/page-search/run.json) |
| 梦校相册转场 | [#226](https://github.com/2667598938/yanshi/pull/226) | 6 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/dream-album) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/dream-album/run.json) |
| 首页校园图片切换 | [#227](https://github.com/2667598938/yanshi/pull/227) | 6 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/home-campus) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/home-campus/run.json) |
| 主线组合与冲突记录 | [#227](https://github.com/2667598938/yanshi/pull/227) | 3 | [资料](https://github.com/2667598938/yanshi/tree/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/main-combination) · [记录](https://github.com/2667598938/yanshi/blob/2e9aebce48ec4ca5a5c4ef5f762c61574d8d2189/docs/unbound/evidence/main-combination/run.json) |

## 改版时需要对照的文件

[#228](https://github.com/2667598938/yanshi/pull/228) 的 65 个改动路径中，43 个与主线一致，1 个为发布说明。其余 21 个逐项与 #230 的完整树比对后可分为两组。

- **8 个在 #230 与主线一致。** 后端装修服务和测试、前端装修状态、动效组合函数、品牌配置、学习空间、登录页和登录测试。保留主线，按原验收场景回放。
- **13 个在三个版本中各不相同。** 登录样式、后台导航、桌面导航、学校主图、应用入口、路由，以及分群、梦校墙、首页、消息、订单、统计和任务页。先核对入口与导航，再核对页面的数据来源、操作和动效。逐文件版本见[对照表](../development/pr-paths-2026-12-12.csv)。

上述分类只比较 Git 对象。它不能证明页面已经通过手机、桌面、深浅色、减少动效和断网恢复测试。
