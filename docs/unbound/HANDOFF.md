# Unbound 串行交接

## 2026-12-09 主线组合检查点

截至读回，`main` 已移到 `ba13c18c11ef4d14ca6e51b1a9ca2f03f1e23667`。续开发基线 `94b79685ae90bd2f2db723fd172c49ec3fe9970a` 在公告服务与运营说明两处直接合并冲突。隔离组合树 `121bbd206b3e2c6f93febbdf4f18e4289da19bc4` 保留先检查受众、有效期和展位再限量的规则，以及新增的本人最新消息已读投影。页面搜索快捷键检查已打开的原生或声明式模态，已有强制弹窗保持优先。隔离组合构建及前端 8 项、后端 9 项定向回归通过，独立 SQLite 迁移完成。Chromium 实测 31 条其他展位公告、强制弹窗、读回已读及随后打开搜索。当前公开草稿的分支来源与旧候选保持，组合树待单独集成与审查。[候选冲突解法](evidence/main-combination/resolution.patch) · [运行记录](evidence/main-combination/run.json)

## 2026-12-09 UB-03B 首页梦校轮播

候选 `9638355fbf106de10ef739492b06613263520830` 接续 #226 的回归修正 HEAD `f38559483fe187f3319cae5742f097fef9836b3f`。生产 Chromium 与隔离 FastAPI 验证真实目标学校和两张附件。第二张失败时第一张继续显示，重试观察到两张图片同时可见并连续改变不透明度。七视口布局、减少动态效果、开始学习导航和后端相册回读通过。最终前端全量 769 项通过，1 项跳过；格式和生产构建通过。后端同步、认证、院校 29 项通过。切片状态 `INTEGRATION_PASSED`，等待独立审计。下一切片为错题详情和真实复习状态验收，继续复核全站覆盖差异。[运行记录](evidence/home-campus/run.json)

## 2026-12-09 UB-04B 梦校墙相册

接续 #225 的 `2f1b493d9e1a4a8f6c49184180d058bacd46e9f2`，实现候选 `16dbf2d4d44eec17c7b1ff5805972b71560f78a6`。继续使用本人的真实院校目录与附件读取。Chrome 生产构建使用隔离 FastAPI 上传三份仓库已有照片并回读相册顺序，实测全屏过渡、缩放拖动、手机滑动、键盘及焦点恢复、附件读取失败重试、七视口和深浅主题。后端同步、认证渠道和相册回归 29 通过。状态 `INTEGRATION_PASSED`，等待独立审计。[运行记录](evidence/dream-album/run.json)

## 2026-12-09 UB-03B 页面搜索

继续 #224 回读的 `3dab86b115621ddd3a34bfe746856adbe3c82bee`，实现候选 `e062483713faa85b4a34ab4b5a4f09e847cd5c7d`。页面搜索以实际路由和 `authorizeRoute` 作为索引边界，分别在学员桌面及手机和管理员入口提供。生产 Chromium 使用隔离真实账号验收 7 个视口、深浅主题、键盘焦点、触控、重复打开和取消、权限隔离与页面加载失败后重开。工作台状态 `INTEGRATION_PASSED`，等待独立审计。[运行记录](evidence/page-search/run.json)

## 2026-12-09 UB-07 Motion Studio 专注物件

候选 `d0f6be21dc867be07cd60c36d22703d4e5ab9d33`。继续 #223 回读的 `d8f0ec24e711fcab9954127d952d29e4006f4073`，使用独立入口 `/motion-studio.html`。正式构建加 Chromium 通过六种实际 SVG 物件的首尾阶段、播放控制、七个视口、深浅主题、减少动态效果和业务隔离。切片状态 `RUNTIME_PASSED`，等待独立审计。实际番茄采样与截图见 [运行记录](evidence/motion-studio/run.json)。修正离线壳对含 Origin 的静态模块请求匹配，真实浏览器离线返回游客任务通过。下一切片推进 UB-03B 页面搜索。

## 2026-12-09 UB-04B 单日可排时间预览

从只读回读的 #222 HEAD `5e863154af3bb3b830cd5aea8e33cc6827c13b99` 接续，规范对照 main `56c9472d5b0bbdabf3e46ea04ad81876260eb245`。新克隆无本地修改、未推送提交或其他工作树可恢复。原会话和附件未挂载，旧会话进程状态无法核实。开工前两次远端读取的 #222 分支 SHA 一致。

实现候选 `094d3f087a47045c4c528e1ac33425b164bfeeea`。本切片状态 `INTEGRATION_PASSED`，等待独立审计。以单日实际任务及已同步预算计算可排时间，既有任务和偏好都未被预览重写。Chromium 验证了键盘、重叠区间、离线输入、游客、七种视口和减少动态效果。前端 769 通过、1 跳过，格式与生产构建通过。固定日程、锁定时间块和确认写入仍缺正式服务与冻结的字段/API 合同（PLAN-D03-R01/R05），继续保留为阻断。下一独立切片为 Motion Studio 专注物件验收。[运行记录](evidence/calendar-capacity/run.json)

## 2026-12-09 UB-04B 周排期

`feat/unbound-task-week-planner` 的实现候选 `b19b51016368bfb0c32d227fac3afe999ae3db01` 已推送并回读。沿用 `8a2466aa4d1ae69198e4484a133595fdb7a3fb60` 的交接工作树。周排期复用任务 ID 和原同步流程，区分原定日、当前排期与截止日。当前状态为 `INTEGRATION_PASSED`，等待独立审计。前端 765 通过、1 跳过，构建与格式检查通过，后端任务和同步定向 34 通过。Chromium 复验真实拖放、键盘、离线冲突、游客重载、360 像素深色和减少动态效果。[PR #217](https://github.com/2667598938/yanshi/pull/217) · [运行记录](evidence/task-week-planner/run.json)

推送时主线更新为 `56c9472d5b0bbdabf3e46ea04ad81876260eb245`，新增部署文档、阿里云发布资产及就绪证据。与周排期候选的隔离组合树 `9ecf4980c48f79f2c97911ce08983d0d653d813a` 无 Git 冲突。下一切片将统计日详情中的排期接到对应周和日，保持现有按截止日计算的统计。月份排期、时间块及容量规划仍待推进。

统计日详情联动切片已推送并回读 `b2f11ef1cfc42e7bb0ddd6d2a2615ac36c346e76`，状态为 `INTEGRATION_PASSED`，等待独立审计。真实 Chromium 在 390 像素 viewport 验证当天排期与截止数各自取数、键盘打开相应日期及刷新后保留选中日。前端 765 通过、1 跳过，生产构建及格式检查通过。下一切片从现有周排期增加同一任务数据的月历与单日视图。[PR #218](https://github.com/2667598938/yanshi/pull/218) · [运行记录](evidence/stats-task-planning/run.json)

月历和日视图候选 `be6de33a64720cd43ef5f36cb456807537709f3f` 已推送并回读，状态为 `INTEGRATION_PASSED`，等待独立审计。Chromium 验证周一对齐、闰日月末、跨月拖放及撤销的真实同步、键盘跨月焦点、编辑返回、七种视口和减少动态效果。周排期的离线冲突和统计入口复验通过。前端 765 通过、1 跳过，构建和格式检查通过。下一切片为日排期的可配置时间预算和任务估时负荷。[PR #219](https://github.com/2667598938/yanshi/pull/219) · [运行记录](evidence/task-calendar-views/run.json)

日预算候选 `349b29c913a957396ccbf3534f89f5649f18c5c9` 已推送并回读，状态为 `INTEGRATION_PASSED`，等待独立审计。个人设置新增每日预算，空预算没有预设分钟值，已排任务的估时和待估项分开显示。Chromium 验证修改、清除、离线冲突、游客本机保存及 4 个负荷条位置。前端 766 通过、1 跳过，格式和构建通过，后端偏好与同步 37 项通过。下一切片是从日历选中日期直接新建任务。固定日程、时段、弹性时间和重排预览尚未接入。[PR #220](https://github.com/2667598938/yanshi/pull/220) · [运行记录](evidence/task-day-budget/run.json)

日历新建任务候选 `d1201637d05fd705be6d08fa2496941d1be3661d` 已推送并回读，状态为 `INTEGRATION_PASSED`，等待独立审计。Chromium 回读单条任务首次同步已包含原定日和当前排期，截止可留空，早于排期时需要显式确认。离线创建、游客重载和返回原日期及焦点通过。前端 766 通过、1 跳过，格式和生产构建通过。下一切片为日历任务的完成、重开和关联专注。[PR #221](https://github.com/2667598938/yanshi/pull/221) · [运行记录](evidence/calendar-task-creation/run.json)

任务操作候选 `4bc147f9fcc7fce3fc67560a34626d3922d45653` 已推送并回读，状态为 `INTEGRATION_PASSED`，等待独立审计。Chromium 验证完成与重开、键盘焦点、完成标记连续绘制、真实计时租约及专注记录回读。专注结束后任务状态继续等待用户确认，返回保留原日期及视图。周排期与统计日详情的真实浏览器复验通过。相对主线 `56c9472d5b0bbdabf3e46ea04ad81876260eb245` 的隔离组合树 `ea9ec163c3110caa6dc61f913470613a73194749` 通过格式检查、生产构建和前端 766 项测试，1 项跳过。下一项核对固定日程、可用窗口、时间块及冲突预览。[PR #222](https://github.com/2667598938/yanshi/pull/222) · [运行记录](evidence/calendar-task-actions/run.json)

同一隔离组合树的后端偏好、同步冲突和多设备租约复验通过 55 项。生产构建的游客月历在 Chromium 实测 1920、1440、1280、1024、768、390、360 像素，每种宽度执行四次月份切换。帧间隔中位数 16.7 ms，各视口 P95 不超过 16.8 ms，采样期间未观测到超过 25 ms 的帧间隔或长任务。真机、其余动画及全站资源验收待办。[性能记录](evidence/calendar-task-actions/frame-performance.json)

## 2026-12-09 接管检查点

本轮 Cloud 工作区只挂载空目录和附件入口，未发现上一任的原工作树、未推送提交、附件或临时运行文件。无法核实上一任在外部环境的进程状态。接管及提交前两次检查，原四个研发分支均保持同一 SHA。使用独立新克隆 `/workspace/yanshi`，新分支基于前任最后记录 `628ff55127ba6f361970456db304ba7df32be897`。初始检出无未提交修改。GitHub 默认分支为 `1750ba7cde4ad82f5d1d641b9f5dcd1681792f91`，比父基线多三项主线提交，变更路径与四个继承切片无重叠。

旧候选回读见下表。四份 PR 仍为草稿，#206 有完整 CI，#207 至 #209 只有状态快照检查。GitHub PR 级评审列表为空，既有独立复验仅按其原始候选和证据记录。五个前序 ZIP 的完整文件名和未找到的范围见 [README.md](README.md)。当前可访问文件中未找到独立的全站 56 项总合同原件，本轮沿用 Owner 当前指令和仓库已批准的合同。

| 任务 | 推送与回读 | 本轮证据 |
| --- | --- | --- |
| UB-03B-AUTH | `feat/unbound-auth-capabilities` · `a0e0a950dd61c8ee61a7d17163be3ae9413f92b4` · [PR #210](https://github.com/2667598938/yanshi/pull/210) | `INTEGRATION_PASSED`。前端完整回归 759 通过、1 跳过，密码重置整改后认证组件 19 项通过，格式和构建通过。后端认证 23 项通过。Chromium 用隔离 SQLite、FastAPI 和本地邮箱文件完成真实注册、找回及登录，其余见 [验证记录](evidence/auth/run.json)。正式邮件、短信与外部 OAuth、真机和独立审计待验。 |
| UB-03B-SSE | `fix/unbound-realtime-catchup` · `638588130c75ca1d31c723875fd4c04303ee6536` · [PR #211](https://github.com/2667598938/yanshi/pull/211) | `INTEGRATION_PASSED`。前端 760 通过、1 跳过，后端公告、消息和 SSE 9 项通过，格式与生产构建通过。Chromium 实测 #202/#203，真实流重新握手、列表回读、草稿发布、撤回和隐藏状态在路由间保留。[运行记录](evidence/realtime/run.json) |
| UB-03B-NOTICE-FEED | `fix/unbound-notice-placement` · `dbd2f0bd6c2ea2ad5a46cf3b3fd0b06809f788e0` · [PR #212](https://github.com/2667598938/yanshi/pull/212) | `INTEGRATION_PASSED`。用隔离 FastAPI 和手机视口 Chromium 复验 #200，在 29、30、32 条无关展位公告时继续显示匹配的首页公告。后端 10 项通过，生产构建通过。[运行记录](evidence/notice-placement/run.json) |
| UB-07-APPEARANCE-AUDIT | `fix/unbound-appearance-audit` · `8794c6581a7231c3dda46f47ab0f9e18e36909a3` · [PR #213](https://github.com/2667598938/yanshi/pull/213) | `INTEGRATION_PASSED`。后端累计定向回归 38 项通过；Chromium 管理员实际保存、修改、发布 v1/v2 和回滚成 v3，新会话读取 7 条审计并核对操作者、目标和源版本。[运行记录](evidence/appearance-audit/run.json) |
| UB-06-PAYMENT-AVAILABILITY | `fix/unbound-closed-payment-channel` · `462b1758648ededde987a29404f1cb237f0bb369` · [PR #214](https://github.com/2667598938/yanshi/pull/214) | `INTEGRATION_PASSED`。前端 763 通过、1 跳过，后端订单与支付 17 项通过，格式和构建通过。Chromium 在同一订单验证微信和支付宝关闭，另复验人工待联系与沙箱履约。[运行记录](evidence/payment-availability/run.json) |
| UB-07-SEGMENT-PREVIEW | `fix/unbound-segment-preview` · `79665f6012004b440cd1d9f10e38cd897d5d466c` · [PR #215](https://github.com/2667598938/yanshi/pull/215) | `INTEGRATION_PASSED`。前端 765 通过、1 跳过，后端分群和客服 5 项通过，格式和构建通过。Chromium 从真实工单验证预览条件变更、旧结果清除和保存后成员数量一致。[运行记录](evidence/segment-preview/run.json) |
| UB-05-AI-LEGACY-HISTORY | `fix/unbound-ai-legacy-history` · `dfeadf0f8b6c94972f69b50a016df919ba80e0f3` · [PR #216](https://github.com/2667598938/yanshi/pull/216) | `INTEGRATION_PASSED`。使用本机 TLS 模型夹具验证真实网关请求，只续接成功的旧历史，保留免费结算和幂等。网关与流式定向 83 项通过，最终旧标记优先级调整后 8 个历史用例通过。[运行记录](evidence/ai-history/run.json) |

UB-03B 仍为 `IN_PROGRESS`，全局搜索、导航、账号安全与实际渠道联调待接续。前任品牌、双空间及六种计时物件通过本轮烟测。品牌开场并行回归的帧间隔中位数 16.7 ms，最大 99.9 ms，全站 60 FPS 性能验收待办。统计趋势的固定时间采样不稳定，将图表置于视口内后实际捕获到 15 个不同 SVG 路径值，键盘与减少动态效果也通过。[统计回归记录](evidence/statistics/recheck-20261209.json)

候选堆叠全量后端回归分四组运行，535 项通过、1 项跳过。当前候选与主线 `1750ba7cde4ad82f5d1d641b9f5dcd1681792f91` 的隔离组合树 `54b0879a4c1c2cb27a592dc39d62d1ad6b5492af` 前端生产构建通过。组合测试只在临时目录进行。

交接前再次读取主线 `f55ca70ead39c2bb90908c7a0afb0155a6799acf`，新增 QQ 邮箱策略和退款工程。与本轮候选的隔离组合树 `97911162f6d792babc80dd654c27befe3653d4a4` 无冲突，前端 765 通过、1 跳过且构建通过，后端认证、退款适配器和 AI 历史定向 45 项通过。使用该生产构建、Chromium 和隔离邮件目录，验证非 QQ 邮箱被拒绝及 QQ 别名注册成功。组合验证未写入 main。

下一项为 UB-04B 的任务计划与日历调度。现有 `TasksView.vue` 已支持任务详情编辑和专注关联，继续从未完成的拖放、键盘等价操作及离线冲突着手。全站覆盖、Motion Studio、真机性能、真实外部渠道和独立审计仍按 [台账](README.md) 推进。本轮预览使用 3000 和隔离后端 8301，运行文件位于新环境的 `/workspace/scratch/unbound-runtime`。

## 前任交接记录

当前执行者 `codex-current`，工作目录 `/workspace/yanshi`。开工时远端默认分支及本次规范基线 `4bb15f9aff7abf229f6b4b6b22a38c05c81e0188`。下次执行先刷新默认分支、检查三个工作树及各 PR 实际 HEAD、CI 和独立审计。研发分支叠加交付，均遵守合并及生产发布门禁。交接前再次读取远端 main 为 `7ae87bf8f441af204c165747eb2949201ea27a4f`，它比开工基线领先一项帮助反馈搜索分页提交。GitHub 对比未发现与本轮源码修改重叠的路径。新基线的干净浅克隆位于 `/workspace/scratch/yanshi-upstream`，下一任务须核对该主线后继续。

| 任务 | 研发分支与已回读候选 | 验收记录 |
| --- | --- | --- |
| UB-01 | `feat/unbound-brand-motion` · `90183845343f0a7ecfd3c7cfc1210440c6767a29` · [PR #206](https://github.com/2667598938/yanshi/pull/206) | Chromium 品牌和真实登录，7 个视口深浅主题。GitHub CI `48225976034` 通过。原三项独立复验通过；遮罩点击的最终候选已自测，仍待独立回读。 |
| UB-02 | `feat/unbound-focus-objects` · `ade9d44384a4124c4c07bb9e64f8bfe81cf9d100` · [PR #207](https://github.com/2667598938/yanshi/pull/207) | 六物件可见，Chromium 覆盖沙漏位移与冻结、番茄自然结算、隔离同步。焦点、对比度与跨路由复盘已整改，最后同会话单次提交自测通过，仍待独立回读。 |
| UB-03A | `feat/unbound-study-space` · `86c3cc7df67b9815ea90bf3863f58178df500bf7` · [PR #208](https://github.com/2667598938/yanshi/pull/208) | 双空间及考研首页流程 Chromium 通过，定向 91 项通过。考公仅为未开放的入口展示。 |
| UB-04A | `feat/unbound-statistics-motion` · 实现提交 `7565102b9fe7052e350514739d57070f2f41e372` | 统计真实数据、趋势过渡、图例和键盘运行通过；证据在 `evidence/statistics/`，独立审计待办。 [PR #209](https://github.com/2667598938/yanshi/pull/209) |

组合工作树格式检查和生产构建通过，前端 756 通过、1 跳过。

## 继续执行

- 核对 UB-03B 正式认证 13 项渠道清单。仅按真实能力开放操作，完成关闭态、品牌标志、加载错误、账号安全及能力联调。推进全局搜索、通知、工作区转场与迷你计时器。
- 以既有任务和日历数据推进 UB-04B，包括任务详情编辑、键盘等价操作、拖放、重排和统计其余状态。继续 [学习、AI、商业化与后台计划](README.md)。
- 回归 GitHub #202/#203：现有 SSE 就绪、已有草稿发布和关闭详情后补读，核验现有报道与最新代码差异。后台和运营数据必须用隔离验证。
- Motion Studio、资产级覆盖矩阵、管理员工作台、真实移动 Safari/Android、业务独立审计、全链路异常与资源性能验收尚未完成。进度状态以切片证据与候选 SHA 为准。

## 本地恢复

隔离项目在 `/workspace/yanshi`；品牌与专注的只读复验服务各自使用 `/workspace/yanshi-brand-review` 和 `/workspace/yanshi-focus-review`。主浏览器预览端口 3000，隔离后端 8301，范围为工作区内隔离 SQLite。启动与复验用到的临时文件在 `/workspace/scratch/unbound-runtime`；本机凭据文件仅供隔离测试，制品只保留不含凭据的摘要、截图和跑测脚本。迁移、运行脚本和数据库随本机环境存续，生产发布另履行仓库部署流程。

本轮环境中缺少五个前序候选包。ZIP 原码、测试和画面无法继承；后续如获得附件，按已确认设计核对真实差异。涉及授权校园素材、第三方验证、真实商户、AI 有费用的功能、生产及独立验收时，继续逐项应用现有合同和门禁。
