# 研时项目状态

**唯一状态入口**　2027-01-01 03:36:28 UTC 核对 main [`01a3d9f5`](https://github.com/2667598938/yanshi/commit/01a3d9f55a605e7d962150caebdc25219037056b)。开放 issue 33 项，排除 PR。以[开放列表](https://github.com/2667598938/yanshi/issues?q=is%3Aissue+is%3Aopen)与[合并队列](https://github.com/2667598938/yanshi/pulls)核对后续变动。文末 12 月 31 日晚间记录按北京时间保留，仅供追溯。

## 当前发布门禁

- [#490](https://github.com/2667598938/yanshi/pull/490) 已合入 [`78637254`](https://github.com/2667598938/yanshi/commit/786372545a53f28ac1028c20eb3ee1156de94ac3)。候选 [`2727a80b`](https://github.com/2667598938/yanshi/commit/2727a80be5ffcab03a703ccf85ff03e90a3caddf) 在 [`ea479633`](https://github.com/2667598938/yanshi/commit/ea47963322f49e3c3cf307558d047ae731fc024e) 的主 CI 七项、R1、迁移和快照均成功。合并树与候选一致。[合并后主 CI](https://github.com/2667598938/yanshi/actions/runs/53043231382) 七项通过，[镜像任务](https://github.com/2667598938/yanshi/actions/runs/53046408648)成功，deploy 跳过。
- #456 候选 8ed1e482 在 78637254 的 [CI](https://github.com/2667598938/yanshi/actions/runs/53043446799) 及专项共 10 项成功，含待绑定保护的三项浏览器复测通过。合入 [`8ae86a46`](https://github.com/2667598938/yanshi/commit/8ae86a46451117c29fd306bb0ea90f062c9f9914) 后核对父提交和树一致，已关闭被替代的 #433，保留原分支。[合并后主 CI](https://github.com/2667598938/yanshi/actions/runs/53047506098) 七项成功，[镜像构建](https://github.com/2667598938/yanshi/actions/runs/53050860874)成功，deploy 跳过。
- #480 候选 b2706f1d 的 [CI](https://github.com/2667598938/yanshi/actions/runs/53047647665)、迁移、R1、快照 10 项均成功。已合入 [`5826ffc6`](https://github.com/2667598938/yanshi/commit/5826ffc63d9f808d617e3fd8e3e04fa2968244c9)，双亲、合并树和标题均已回读。[主线 CI](https://github.com/2667598938/yanshi/actions/runs/53051389918) 七项通过，[镜像](https://github.com/2667598938/yanshi/actions/runs/53054516340) 构建成功且部署跳过。
- #460 的 [ae3a6f7b](https://github.com/2667598938/yanshi/actions/runs/53051505571) 和 #478 的 [e45c0d4c](https://github.com/2667598938/yanshi/actions/runs/53055562661) 各自在当时的主线上通过 10 项检查，依次合入 [`f1b32ae9`](https://github.com/2667598938/yanshi/commit/f1b32ae9464509c77f60cd73e8b35e6b3c79ff3b) 和 [`d028835d`](https://github.com/2667598938/yanshi/commit/d028835dba306b2ec0a59691f992d9b90b421bee)。#460 的[主线 CI](https://github.com/2667598938/yanshi/actions/runs/53055481941) 七项通过，[镜像](https://github.com/2667598938/yanshi/actions/runs/53058343475)成功且部署跳过。#478 的[主线 CI](https://github.com/2667598938/yanshi/actions/runs/53058994508) 七项通过，[镜像](https://github.com/2667598938/yanshi/actions/runs/53062676906)成功且部署跳过。
- [#464](https://github.com/2667598938/yanshi/pull/464) 候选 df17df81 在 d028835d 上通过[主 CI](https://github.com/2667598938/yanshi/actions/runs/53060061596) 和专项共 10 项检查，另有 15 项本地回归通过，已合入 [`2ba66e6f`](https://github.com/2667598938/yanshi/commit/2ba66e6f4eb39976d7045544d5e08a1419d9ca80)。配合 #463，确认收款后移除直接驳回和关闭入口。[主线 CI](https://github.com/2667598938/yanshi/actions/runs/53063524000) 七项成功，[镜像](https://github.com/2667598938/yanshi/actions/runs/53066481104) 成功且部署跳过。
- #458 在 2ba66e6f 的 [CI](https://github.com/2667598938/yanshi/actions/runs/53067053696) 及专项共 10 项通过，18 项待履约和收款安全测试通过。合入 [`4c911d8f`](https://github.com/2667598938/yanshi/commit/4c911d8fc1ab910fa38e119e840c2fa0292afcf1) 后核对双亲和树。[主线 CI](https://github.com/2667598938/yanshi/actions/runs/53070020801) 七项通过，[镜像](https://github.com/2667598938/yanshi/actions/runs/53072806423) 成功且部署跳过。
- #459 和 #467 分别在最新候选 [9e0ae29d](https://github.com/2667598938/yanshi/actions/runs/53073792318)、[0955b34e](https://github.com/2667598938/yanshi/actions/runs/53080198976) 完成 10 项检查，按序合入 [`7bccb68e`](https://github.com/2667598938/yanshi/commit/7bccb68e349d4fa5dcdf6549b9cf887ac3dbdde4) 和 [`01a3d9f5`](https://github.com/2667598938/yanshi/commit/01a3d9f55a605e7d962150caebdc25219037056b)。#459 的[主线 CI](https://github.com/2667598938/yanshi/actions/runs/53076626246) 七项通过，[镜像](https://github.com/2667598938/yanshi/actions/runs/53080271432) 成功且部署跳过。[当前主线 CI](https://github.com/2667598938/yanshi/actions/runs/53083015380) 核对时为 `queued`。合并标题须保留 `[images only]`，仅构建版本镜像。核对发布流程的晋级条件和 deploy 跳过记录，禁止以 CI 代替生产授权。
- [#480](https://github.com/2667598938/yanshi/pull/480) 的[上线清单](RELEASE-CHECKLIST.md)统筹两云发布、恢复和回滚，[#478](https://github.com/2667598938/yanshi/pull/478) 单列 systemd，[#460](https://github.com/2667598938/yanshi/pull/460) 记录 SFU 关闭。按[合并要求](MERGE-GATES.md)重新核对最新基线、同一候选所有检查、独立复审与保护。分支保护详情读取返回 403，不能推定没有批准要求。每合入一项就重算后续候选。
- [#462](https://github.com/2667598938/yanshi/pull/462) 的前置项已在主线历史确认 [#434](https://github.com/2667598938/yanshi/pull/434) [`1e39d999`](https://github.com/2667598938/yanshi/commit/1e39d9996617627f0642cf54a13fdd2fd38d1c30)、[#438](https://github.com/2667598938/yanshi/pull/438) [`46513afc`](https://github.com/2667598938/yanshi/commit/46513afc265f63122cdaf41521a6973dfedca234)、[#440](https://github.com/2667598938/yanshi/pull/440) [`1adecaf5`](https://github.com/2667598938/yanshi/commit/1adecaf502975e79b63afa7c1e66c86c9ba08a18)、[#457](https://github.com/2667598938/yanshi/pull/457) [`580b64a3`](https://github.com/2667598938/yanshi/commit/580b64a3bb7c7772c83959e60f78d8b018a5620b)、[#463](https://github.com/2667598938/yanshi/pull/463) [`76b9fe45`](https://github.com/2667598938/yanshi/commit/76b9fe4516642880372352c7e8216787d44086df)、[#461](https://github.com/2667598938/yanshi/pull/461) [`4ff5cc32`](https://github.com/2667598938/yanshi/commit/4ff5cc325337ead5e250614750b2f11b18f2bddb)、[#465](https://github.com/2667598938/yanshi/pull/465) [`d80550e4`](https://github.com/2667598938/yanshi/commit/d80550e41e1bdf30302e87bac25edeea10ec8ef6)、[#466](https://github.com/2667598938/yanshi/pull/466) [`047801c5`](https://github.com/2667598938/yanshi/commit/047801c552b740eb6a18ace7ba565947c67b7da6)、[#456](https://github.com/2667598938/yanshi/pull/456) [`8ae86a46`](https://github.com/2667598938/yanshi/commit/8ae86a46451117c29fd306bb0ea90f062c9f9914)、[#458](https://github.com/2667598938/yanshi/pull/458) [`4c911d8f`](https://github.com/2667598938/yanshi/commit/4c911d8fc1ab910fa38e119e840c2fa0292afcf1)、[#459](https://github.com/2667598938/yanshi/pull/459) [`7bccb68e`](https://github.com/2667598938/yanshi/commit/7bccb68e349d4fa5dcdf6549b9cf887ac3dbdde4)、[#464](https://github.com/2667598938/yanshi/pull/464) [`2ba66e6f`](https://github.com/2667598938/yanshi/commit/2ba66e6f4eb39976d7045544d5e08a1419d9ca80)、[#467](https://github.com/2667598938/yanshi/pull/467) [`01a3d9f5`](https://github.com/2667598938/yanshi/commit/01a3d9f55a605e7d962150caebdc25219037056b)、[#460](https://github.com/2667598938/yanshi/pull/460) [`f1b32ae9`](https://github.com/2667598938/yanshi/commit/f1b32ae9464509c77f60cd73e8b35e6b3c79ff3b)。前置项已齐。已同步至 db600190，仍须核对正式运行。依赖齐后同步主线，先通过草稿全量检查，再转待审。正式验收必须从日志核实严格入口、SQLite 9 项（含 390 与 1366 两项）和 PostgreSQL 分页 2 项，另有主 CI、身份、迁移、快照和最新 SHA 独审。草稿的 `--current-tree` 不能替代。
- 本地预跑采用主线 78637254、#456 8ed1e482、#458 866938ff、#459 6fca021f、#464 b4777dd4、#467 760f3730 和 #462 0aace49e 的四份工具。首次预跑缺少 Git 信息，PG 脚本退出。在同一内容树 89f4352d 的隔离工作树重新跑严格入口，SQLite 9 项和 PG 2 项通过。该树未推送，不能代替正式验收。
- [#476 混版裁决](https://github.com/2667598938/yanshi/issues/476#issuecomment-8266193211) 要求切换前停写、同版验证后开放，旧页面不提交写入，丢失回执按原键查询。[#501 退款裁决](https://github.com/2667598938/yanshi/issues/501#issuecomment-8266194541) 要求原支付、原授权和当前权益可核对，禁止误扣后续会员。未确认的旧单须单独可发现和可复核。#497、#500、#507 等按裁决联验，未放行已履约人工退款。
- [#505](https://github.com/2667598938/yanshi/pull/505) 在 [`c8b4b490`](https://github.com/2667598938/yanshi/commit/c8b4b490c526c98db0c6d770b3421be79bc5dc05) 的独立复测中，隔离网卡环形 5 轮均 50/50，全互订为 1193、1200、1200 路，未复现 SIGABRT。同步 #456 后复测 [b3b2ee50](https://github.com/2667598938/yanshi/commit/b3b2ee50e0d1790996d63fb6c3085b67d0ad6127)，脚本测试 19/19、环形 5/5 通过，全互订 0/3 通过。一轮首帧 1198/1200，另两轮未通过成员与发布轨道核对。#493 与 #426 分开保留。容量未通过，#431 继续要求 `ROOM_SFU_ENABLED=false`。[#509](https://github.com/2667598938/yanshi/pull/509) 记录验收范围和失败轮次。真机、外部服务和真实收付款均未测。

- [#510](https://github.com/2667598938/yanshi/issues/510) 阻断 T87、T107。独立在 5826ffc6 复测资料审核快照和检索，SQLite 2/2 通过，隔离迁移 PostgreSQL 17.12 两项均因 `text ->> text` 失败。后端修复后须复验可见版本、过滤顺序和权限边界。

- [#482 浏览器作业](https://github.com/2667598938/yanshi/actions/runs/53047879792/job/164262929557) 在旧基线上报错，错题离线标签回归中 Playwright 报 Route is already handled。同步后按新候选复测，不能由此认定房间转让功能失败。另见 [#514](https://github.com/2667598938/yanshi/issues/514) 的同类失败。

- [#511](https://github.com/2667598938/yanshi/issues/511) 需核实全量退出耗时。[#494 旧作业](https://github.com/2667598938/yanshi/actions/runs/53063603508/job/164314240172) 在打印 1239 passed 约 73 秒后取消，作业共 35 分 14 秒，清理时仍有 Python 进程。[#492 对照](https://github.com/2667598938/yanshi/actions/runs/53063725729/job/164314623485) 打印 1250 passed 到清理也约 81 秒。[#513](https://github.com/2667598938/yanshi/pull/513) 补充了检查注释中超过 35 分钟的记录，正在验证退出分段计时。保留取消结论，不能按摘要提前放行。

## 当前开放议题

| 主责 | 数量 | 编号 |
| --- | ---: | --- |
| 平台 | 7 | [#343](https://github.com/2667598938/yanshi/issues/343)、[#367](https://github.com/2667598938/yanshi/issues/367)、[#426](https://github.com/2667598938/yanshi/issues/426)、[#431](https://github.com/2667598938/yanshi/issues/431)、[#476](https://github.com/2667598938/yanshi/issues/476)、[#511](https://github.com/2667598938/yanshi/issues/511)、[#514](https://github.com/2667598938/yanshi/issues/514) |
| 后端 | 17 | [#199](https://github.com/2667598938/yanshi/issues/199)、[#234](https://github.com/2667598938/yanshi/issues/234)、[#328](https://github.com/2667598938/yanshi/issues/328)、[#356](https://github.com/2667598938/yanshi/issues/356)、[#430](https://github.com/2667598938/yanshi/issues/430)、[#449](https://github.com/2667598938/yanshi/issues/449)、[#450](https://github.com/2667598938/yanshi/issues/450)、[#451](https://github.com/2667598938/yanshi/issues/451)、[#452](https://github.com/2667598938/yanshi/issues/452)、[#453](https://github.com/2667598938/yanshi/issues/453)、[#454](https://github.com/2667598938/yanshi/issues/454)、[#455](https://github.com/2667598938/yanshi/issues/455)、[#471](https://github.com/2667598938/yanshi/issues/471)、[#475](https://github.com/2667598938/yanshi/issues/475)、[#493](https://github.com/2667598938/yanshi/issues/493)、[#501](https://github.com/2667598938/yanshi/issues/501)、[#510](https://github.com/2667598938/yanshi/issues/510) |
| 前端 | 3 | [#196](https://github.com/2667598938/yanshi/issues/196)、[#197](https://github.com/2667598938/yanshi/issues/197)、[#469](https://github.com/2667598938/yanshi/issues/469) |
| 文档 | 4 | [#19](https://github.com/2667598938/yanshi/issues/19)、[#20](https://github.com/2667598938/yanshi/issues/20)、[#21](https://github.com/2667598938/yanshi/issues/21)、[#319](https://github.com/2667598938/yanshi/issues/319) |
| 历史 | 2 | [#18](https://github.com/2667598938/yanshi/issues/18)、[#27](https://github.com/2667598938/yanshi/issues/27) |

## 历史证据与关闭条件

[#504](https://github.com/2667598938/yanshi/pull/504) 的候选 [`3b40b136`](https://github.com/2667598938/yanshi/commit/3b40b136e5f25e3f6bc18933583a6f0fc19a9053) 与清单逐项比对，39/39 原件摘要及 Git 对象吻合。002 旧提案 SQL 和说明两份迁入归档，原位保留指引，另 37 份保留现有路径。迁移、运行依赖和测试入口继续使用。该核验不代表归档 PR 已合入。五项均保留开放。

| 议题与核对记录 | 现有证据 | 关闭前仍需 |
| --- | --- | --- |
| [#18](https://github.com/2667598938/yanshi/issues/18#issuecomment-8266265544) | 重新计算映射中 237 份摘要全部一致，含 F4-04 的 47 份 | 回读指定原包，核对第二轮原件及 17 份文件和 3 个包的处置。受限材料只记处置依据 |
| [#19](https://github.com/2667598938/yanshi/issues/19#issuecomment-8266266007) | 六项恢复与身份绑定操作，支持合同未批准，B 组 63 项均未运行 | #18 完成后确认 G-B01 至 G-B03 及研究交付，实施另行授权 |
| [#20](https://github.com/2667598938/yanshi/issues/20#issuecomment-8266266384) | 两项 Owner 身份操作，协助恢复仍受 G-B06 阻断 | 接续 #18、#19，明确 G-B04 至 G-B06 的 MFA、会话、再次验证与协助边界 |
| [#21](https://github.com/2667598938/yanshi/issues/21#issuecomment-8266266883) | 49 条准备清单均未冻结、未运行 | 接续前述研究，核实来源、权限、版本和时间规则，逐项签收或明确移交 |
| [#27](https://github.com/2667598938/yanshi/issues/27#issuecomment-8266267250) | A5 覆盖表中 44 项覆盖、4 项部分覆盖 | 补 T19、T23、T41、T48，T32/T35 在规定资源下复验，补正式入口、过渡、回滚及分片独审 |

---

## 2026-12-31 历史快照

**历史核对**　2026-12-31 22:14（北京时间）核对 [main `d80550e4`](https://github.com/2667598938/yanshi/commit/d80550e41e1bdf30302e87bac25edeea10ec8ef6)。开放 issue 共 28 项，含新建的 [#476](https://github.com/2667598938/yanshi/issues/476)（#453 与 #471 请求标识切换顺序待裁决）。[实时列表](https://github.com/2667598938/yanshi/issues?q=is%3Aissue+is%3Aopen)不含 PR。

## 晚间进展

- 23:29 核对 [#462 新候选](https://github.com/2667598938/yanshi/commit/68de669216286db306e8cde5d5a40345fddbccd8)，仍为草稿，六条业务依赖未齐。#459 的历史 SFU 关闭态需分别验证 390 和 1366 像素，任一宽度缺失均阻断，重复同一宽度不能替代另一宽度。隔离组合预检不能代替依赖合入后的严格验收。
- [#493](https://github.com/2667598938/yanshi/issues/493) 单独跟踪回环客户端在日志回调尚未返回时进入解释器终止阶段引起的 SIGABRT。首帧缺失和进程退出分别验收，#426、#431 保持阻断。

- 23:08，[#461](https://github.com/2667598938/yanshi/pull/461) 合入 [main `4ff5cc32`](https://github.com/2667598938/yanshi/commit/4ff5cc325337ead5e250614750b2f11b18f2bddb)。#462 仍缺 #456、#458、#459、#464、#466、#467，待全部合入后按下述步骤执行严格验收。旧基线的 CI 与独审须随主线同步重新核对。

- 23:06 补查当时的主线 `d80550e4`。[CI](https://github.com/2667598938/yanshi/actions/runs/52978811486)、手动隔离补跑的[迁移](https://github.com/2667598938/yanshi/actions/runs/52984161512)与 [R1](https://github.com/2667598938/yanshi/actions/runs/52984165291) 均成功。[镜像工作流](https://github.com/2667598938/yanshi/actions/runs/52983310890)的 images 成功、deploy 跳过。部署手册与清单在 [#478](https://github.com/2667598938/yanshi/pull/478) 和 [#480](https://github.com/2667598938/yanshi/pull/480) 复审。独立 [SFU 回环复测](https://github.com/2667598938/yanshi/issues/426#issuecomment-8256647998)分别收到 944 和 1,169 / 1,200 路首帧。环形两轮收齐首帧后仍有进程异常退出。保持关闭。


- 自下午快照后，#438、#434、#440、#444、#457、#463、#465 已依次进入 main。[当时的主线 CI](https://github.com/2667598938/yanshi/actions/runs/52978811486) 在 22:14 核对时仍运行。#457 合入后的[浏览器失败](https://github.com/2667598938/yanshi/actions/runs/52968099777/job/163997088922)及后续通过记录保留在 [#343](https://github.com/2667598938/yanshi/issues/343)。
- [#472](https://github.com/2667598938/yanshi/pull/472) 索引、[#473](https://github.com/2667598938/yanshi/pull/473) 状态和 [#460](https://github.com/2667598938/yanshi/pull/460) SFU 说明均待合并。按[合并门禁](MERGE-GATES.md)复查同版 CI、独审及规则。完整保护接口返回 403，检查来源与审批条件未核实。
- [#462](https://github.com/2667598938/yanshi/pull/462) 在 22:14 保留草稿，当时尚缺后端 #461、#466 和前端 #456、#458、#459、#464、#467。全部进入 main 后再同步，在隔离环境构建 Web，运行 `python tools/check_candidate_browsers.py`（不带 `--current-tree`），核对 SQLite 9 项和 PostgreSQL 分页 2 项均无缺失、跳过或失败。正式候选还需全量 CI 与独审。
- 发布目标为[阿里云 ECS](../../../deploy/aliyun/README.md)。[Azure](../../../deploy/azure/README.md) 仍有 GHCR 构建和条件部署路径。未获生产授权，合并标题保留 `[images only]`。#367 隔离回归不覆盖现网恢复，#426、#431 仍阻断开启 SFU。生产 SHA、SMTP、HTTPS、真机 PWA、异地恢复与告警待核验。

## 下午快照

17:20 时开放 25 项，18:30 增至 27 项，详见[快照后进展](#快照后进展)。

快照基线为 [main](https://github.com/2667598938/yanshi/commit/42bdc963b137b827689c23f28660e63b19d9c3cc) `42bdc963b137b827689c23f28660e63b19d9c3cc`。新进展在此更新，逐项证据留在 PR 和 issue。变更后先刷新远端，按完整候选和基线回读。旧[项目状态](PROJECT-STATUS.md)、交接、队列和矩阵仅供追溯及核验依赖。

## 合并与发布

- [四通道 #435](https://github.com/2667598938/yanshi/pull/435) 和[主线 CI #437](https://github.com/2667598938/yanshi/pull/437) 均已合入，见 [#435 CI](https://github.com/2667598938/yanshi/actions/runs/52881837099) 和 [#437 CI](https://github.com/2667598938/yanshi/actions/runs/52885971438)。平台、后端、前端、文档按目录独占并行，目标为 main。旧 dev 停用。
- Web 已将锁文件中的 `ws` 从 8.23.1 升至 8.23.4。[前端审计](https://github.com/2667598938/yanshi/actions/runs/52889453853/job/163737634112) 通过高危门禁，仍报告两项中危。检查策略及实际保护核对见 [#343](https://github.com/2667598938/yanshi/issues/343)，状态快照不能替代正式 CI。
- [Azure 与 SFU #441](https://github.com/2667598938/yanshi/pull/441) 已合入。[隔离验收](https://github.com/2667598938/yanshi/actions/runs/52889453853/job/163737633991) 覆盖迁移前备份、缺库阻断与恢复失败。未核验生产，保持 `ROOM_SFU_ENABLED=false`，不开放 25 人付费入口。合并、独审、生产放行分别记录。
- [#446](https://github.com/2667598938/yanshi/pull/446) 归档清单、[#447](https://github.com/2667598938/yanshi/pull/447) [#244 只读评估](PR-244-DECISION.md)、[#468](https://github.com/2667598938/yanshi/pull/468) 校园布局和 [#470](https://github.com/2667598938/yanshi/pull/470) 文档复核已合入。快照基线的 [main CI](https://github.com/2667598938/yanshi/actions/runs/52934358278) 七项通过。#469 撤图场景另行验收。

## 下午草稿与依赖

17:20 时下列 12 项均为草稿，原基线为 `886d6b99`。每项转待审前同步最新 main，核对实际差量和同一候选的主 CI 七项、R1 身份验收、PostgreSQL 迁移及其他适用检查。转待审后跟进重新触发的检查。基线或候选变化时重新核验，合入前须完成独立复审。

| 顺序 | PR | 依赖与验收 |
| --- | --- | --- |
| 1 后端 | [#457](https://github.com/2667598938/yanshi/pull/457) → [#463](https://github.com/2667598938/yanshi/pull/463) → [#461](https://github.com/2667598938/yanshi/pull/461) → [#465](https://github.com/2667598938/yanshi/pull/465) → [#466](https://github.com/2667598938/yanshi/pull/466) | #449 待履约统计及终止保护、#452 永久权益、#454 营销审计、#455 待审分页。#466 与 #465 联验审核及审计。 |
| 2 前端 | [#456](https://github.com/2667598938/yanshi/pull/456) → [#458](https://github.com/2667598938/yanshi/pull/458) → [#459](https://github.com/2667598938/yanshi/pull/459) → [#464](https://github.com/2667598938/yanshi/pull/464) → [#467](https://github.com/2667598938/yanshi/pull/467) | #456 联验 [#434](https://github.com/2667598938/yanshi/pull/434)、[#438](https://github.com/2667598938/yanshi/pull/438)，合入 main 后再关闭被替代的 [#433](https://github.com/2667598938/yanshi/pull/433)。#458 对应 #457，#459 验证 SFU 关闭，#464 对应 #463，#467 对应 #465、#466。 |
| 2 文档 | [#460](https://github.com/2667598938/yanshi/pull/460) | 与 #459 核对禁用示例、历史房间入口和令牌拒绝，保留 #426 容量阻断。 |
| 3 平台 | [#462](https://github.com/2667598938/yanshi/pull/462) | [候选 68de6692](https://github.com/2667598938/yanshi/commit/68de669216286db306e8cde5d5a40345fddbccd8) 含 #455 分页与 #459 双宽度用例。业务依赖进入 main 后同步，在最终候选执行严格组合。SQLite 9 项、PostgreSQL 分页 2 项均须通过，草稿检查和本地组合不能替代。 |

## 开放 issue

17:20:00 的快照共 25 项，排除 PR，较上次 23 项新增 #455、#469。快照后新增的议题单列在表后。

按主责单列，联合事项在原单互链。分类不改变写入路径、验收标准或授权。实时增减核对 [GitHub 开放列表](https://github.com/2667598938/yanshi/issues?q=is%3Aissue+is%3Aopen)。

| 主责 | 跟踪 | 下一项核验 |
| --- | --- | --- |
| 平台 | [#343](https://github.com/2667598938/yanshi/issues/343) | 复核独立评审和保护规则，持续核对 PR 自动触发主 CI 与两个专项 |
| 平台 | [#367](https://github.com/2667598938/yanshi/issues/367) | 保留隔离验收证据，实际发布前另验备份、恢复和回滚 |
| 平台 | [#426](https://github.com/2667598938/yanshi/issues/426) | 固定 SDK 和资源配置，25 人全互订 1200 路首帧、跨网及长稳独立复测 |
| 平台 | [#431](https://github.com/2667598938/yanshi/issues/431) | 保持 SFU 关闭，容量签字后另行评审启用 |
| 后端 | [#449](https://github.com/2667598938/yanshi/issues/449) | 核对实收订单终止时的退款、履约和账务一致性 |
| 后端 | [#450](https://github.com/2667598938/yanshi/issues/450) | 验证 AI 商品可用性、正式价目和供应商预算 |
| 后端 | [#451](https://github.com/2667598938/yanshi/issues/451) | 用合成凭据核实退役 BYOK 后历史密钥不会自动使用 |
| 后端 | [#452](https://github.com/2667598938/yanshi/issues/452) | 验证购买和赠送不会覆盖永久会员权益 |
| 后端 | [#453](https://github.com/2667598938/yanshi/issues/453) | 复测管理员赠送的业务幂等性和独立审计 |
| 后端 | [#454](https://github.com/2667598938/yanshi/issues/454) | 核对营销领取、审核及分群写入的审计持久化 |
| 后端 | [#455](https://github.com/2667598938/yanshi/issues/455) | 退款与营销待审独立计数、稳定翻页。用 101 / 201 条更新记录验证旧申请仍可达，核对并发变更、权限、驳回和审计（#465、#466、#467、#462） |
| 后端 | [#430](https://github.com/2667598938/yanshi/issues/430) | 跨设备保护待同步原图及解析图，联动前端重传 |
| 后端 | [#356](https://github.com/2667598938/yanshi/issues/356) | 核查所有业务引用与回收、删除和恢复边界 |
| 后端 | [#328](https://github.com/2667598938/yanshi/issues/328) | 复测对象写入、删除与数据库提交之间的中断恢复 |
| 后端 | [#234](https://github.com/2667598938/yanshi/issues/234) | 复测旧折扣券在升级后的结算兼容性 |
| 后端 | [#199](https://github.com/2667598938/yanshi/issues/199) | 核对房主转让双方确认、并发和权限 |
| 前端 | [#469](https://github.com/2667598938/yanshi/issues/469) | 梦校相册撤下旧图后让新图加载失败，验证撤下的旧图不再显示且迟到响应不能恢复。两种浏览器覆盖 390 / 1366 像素、切校和换号，仅用合成图 |
| 前端 | [#197](https://github.com/2667598938/yanshi/issues/197) | 核对游客过期计时和迁移重试 |
| 前端 | [#196](https://github.com/2667598938/yanshi/issues/196) | 主线逐项核对引导、梦校与历史录分 |
| 文档 | [#319](https://github.com/2667598938/yanshi/issues/319) | 核对 ROOM-09 至 12 的证据、审计与任务登记，管理区由平台回填 |
| 文档 | [#19](https://github.com/2667598938/yanshi/issues/19) | R-B1 恢复与身份绑定研究，受 HIST 阻断 |
| 文档 | [#20](https://github.com/2667598938/yanshi/issues/20) | R-B2 Owner 独立身份研究，依赖历史核验及 B1 合同 |
| 文档 | [#21](https://github.com/2667598938/yanshi/issues/21) | R-02 档案、目标及偏好研究，按依赖推进 |
| 历史 | [#18](https://github.com/2667598938/yanshi/issues/18) | 历史资产远端固定版本核验与敏感材料隔离 |
| 历史 | [#27](https://github.com/2667598938/yanshi/issues/27) | R1-01A 逐切片独立审计，不能凭已合并关闭 |

快照合计 25 项，平台 4 项，后端 12 项，前端 3 项，文档 4 项，历史 2 项。#234 是 issue。#244 只读，保持开放并保留原分支，禁止作为清理分支处理。

### 快照后进展

- 17:20:20 新增 [#471](https://github.com/2667598938/yanshi/issues/471)（后端，前端配合）。管理员直接续期与 #453 商品赠送分开验收。验证回执丢失、并发重试只续期一次，旧页面须识别期限变化，核对通知与审计去重。
- 17:24，前端提交 [#474](https://github.com/2667598938/yanshi/pull/474) 跟进 #469。开发者报告用合成图片在 Chromium、Firefox 的两个宽度复现并复测。[候选 CI](https://github.com/2667598938/yanshi/actions/runs/52939880014) 通过。[同上下文断网重开](https://github.com/2667598938/yanshi/issues/469#issuecomment-8250566844)由开发者报告四组通过，范围为合成素材、组件与 Service Worker。完整登录、浏览器进程冷启动、真实图片授权及署名、独审仍待核实。
- 18:20:21 新增 [#475](https://github.com/2667598938/yanshi/issues/475)（后端，前端配合）。合成测试额度发放后模拟响应丢失、切换面板和刷新，核对原操作回执、流水来源及防重复发放。至此共 **27 项**，后端增至 14 项，其他类别数量不变。

### 转待审记录

以下链接指向 `42bdc963` 基线上的主 CI。除 #459 外，其余 10 项均在主 CI 七项、身份验收、迁移和状态检查通过后转待审。转待审触发的复验和后续独立审查须另查最新提交。

- 后端依次为 [#457 `4f37942a`](https://github.com/2667598938/yanshi/actions/runs/52940707904)、[#463 `0486470a`](https://github.com/2667598938/yanshi/actions/runs/52940753015)、[#461 `50d4f1bb`](https://github.com/2667598938/yanshi/actions/runs/52940782428)、[#465 `1ec37cbd`](https://github.com/2667598938/yanshi/actions/runs/52940816932)、[#466 `565353aa`](https://github.com/2667598938/yanshi/actions/runs/52940844682)。#465 首次发生本机上传连接重置，原 SHA [重跑隔离作业](https://github.com/2667598938/yanshi/actions/runs/52940816932/job/163920410816) 通过，含浏览器 82 项、钱包 5 项。
- 前端依次推进 [#456 `0abd550f`](https://github.com/2667598938/yanshi/actions/runs/52940900768)、[#458 `869e2ec7`](https://github.com/2667598938/yanshi/actions/runs/52940925070)、[#464 `f6215821`](https://github.com/2667598938/yanshi/actions/runs/52940952392)、[#467 `8f3acc25`](https://github.com/2667598938/yanshi/actions/runs/52940981633)，随后是文档 [#460 `e741bef4`](https://github.com/2667598938/yanshi/actions/runs/52941006204)。[#459 `f0732d05`](https://github.com/2667598938/yanshi/actions/runs/52939482062) 已于 17:26 提前转待审，当时新候选检查尚未结束，之后十项通过。
- 18:29，#438 合入 [main `46513afc`](https://github.com/2667598938/yanshi/commit/46513afc265f63122cdaf41521a6973dfedca234)。截至 18:30，#456 未合入，#433 继续开放。#462 等待 #434、#456、#457、#458、#459、#465、#466、#467 合入后同步，按最终基线重验。

## 仓库清理

[逐项复核与归档清单](PR-ARCHIVE-20261231.md)记录 #206 至 #243。评论后关闭 30 个 PR，当时保留 4 个。此后 [#448](https://github.com/2667598938/yanshi/pull/448) 合入成就墙，#237 已另行关闭，#240、#242、#243 仍开放。31 个标签均已回读，30 个 PR 分支和旧 dev 已删除。独有差量从归档标签提取。
