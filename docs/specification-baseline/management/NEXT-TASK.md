# 研时当前任务

## 当前任务

单执行者接续 [PR #244](https://github.com/2667598938/yanshi/pull/244) 的 `refactor/yanshi-modules-20261226`。先回读远端和工作树，按[授权记录](AUTHORIZATION-LEDGER.json) AUTH-OWNER-PR244-FULL 与[队列](FOUR-CODEX-QUEUE.json) single_writer 串行工作。前端已解冻。接手基准 `4fbed552df086b4652442a9057bb7e6bd539ef80`。查[当前状态及顺序](PROJECT-STATUS.md)、[交接分册](HANDOFF-REGISTER-RELEASE-CHECK-20261226.json)。不合并、不部署、不启用真实渠道。

实施至 1651aba5fff65de7acbf9d0afe2ed6ef336bb11b。续期、备份换号、社区冲突、邮件领取、模考计时、薄弱章节、周计划及撤权增量已定向复验，未放行。先回读 #244 最新候选和 CI，再核旧客户端差异、L1–L8 跨日换机、实机和独立审查缺口。 见[最新证据](../../development/backend-readiness.md)。

前次记录。P05 无键续期拒绝和回执查询、P02 指定房间在场隔离与迟到增量定向自测通过，未放行。回读 #244 最新 CI，复验跨标签异键丢包、旧端与撤权并发，再核身份管理、交易、恢复与 L1–L8。 见[证据](../../development/backend-readiness.md)。

此前实施截止 `dd540181d7a46498635083b759b33b4245077e3e`。SOC-D05、后台会员调整幂等、六组前端缺陷子场景及只读发布核对已做隔离或自动化验证，未放行。先回读 #244 候选及 Actions。重现跨房位置、旧标签与撤权并发和续期跨标签丢包和旧客户端无键重发，再核主站会话、附件、支付对账、恢复与 L1–L8。见[当前证据及回退边界](../../development/backend-readiness.md)。测试按[贡献指南](../../../CONTRIBUTING.md)运行。实现提交与证据分开，记录修前、修后、回退和未验边界。

## 历史交接快照

以下限制与计数仅在原检查点有效。

接手 [PR #244](https://github.com/2667598938/yanshi/pull/244)，分支 `refactor/yanshi-modules-20261226`，单执行者 `RELEASE-CHECK-20261226`。规范 `0e45e53738a219c49726c89f35d9193d4c517bb7`，最新实现 `1734f083934afbbb88e959b18ced7647505f09bd`，代码父提交 `c898e25d9fa8ff804c49d9a50c04c45d7e31fe6a`。验收候选为其后独立的交接提交，以远端 PR #244 头和对应 Actions 为准。按[后端验收报告](../../development/backend-readiness.md)继续，只改后端、测试和交接文档。历史前端步骤待解冻。

### 本轮交接

**交接台账** 自 L7 起先读[本次发布检查分册](HANDOFF-REGISTER-RELEASE-CHECK-20261226.json)，更早记录保留在[原台账](HANDOFF-REGISTER.json)。

- **16、22、37 证据与工单、下单重试** 实施 `1734f083934afbbb88e959b18ced7647505f09bd`。先读[首发核对单](../../development/release-phase-one.md)、[229 条定位](../../development/release-evidence.tsv)与[历史路径](../../development/release-paths.tsv)。修后定向 18 和 45、PostgreSQL 64 通过，收集 741。最终精确交接头看 PR #244。独审和真实验收未完成。
- **修复历史附件错链、人工凭证回收、订单限购、券锁失效后履约及活动发放与审计** 实施 `168ce511df8a03873a15b45842a790b0863b6397`，固定 PostgreSQL 入口 56 项，迁移头仍为 `d61c7a930ef2`。见[首发核对单](../../development/release-phase-one.md)、[验收台账](../../development/backend-readiness.md)及 PR #244。15 组在原范围通过，1 未测、9 外部阻塞、7 失败、1 待独审，未放行。
- **修复计时结算、错因编号、退房在场、旧回执撤销、邮件领取、公告刷新、运营图片回收与二维码校验** `c78be009c70d204baa1cf239ed1e10e3040c7fed`。新迁移 `d61c7a930ef2` 仅重建 SQLite 错因表，保留历史数据。PostgreSQL 固定入口增至 37 项。精确结果见 PR 和[台账](../../development/backend-readiness.md)。15 组通过、1 未测、9 外部阻塞、7 失败、1 待独立审查。单执行者自测。
- **修复 A25 未完成回复导入与删除后回执串用、A19 错因并发超额、A21 后台设备覆盖前台位置** `0335830f69bab7720c37a471410b68a1ea746dfe`。SQLite 升级至 `c5f0312de7b9` 并恢复验证，已有回执时禁止直接降级。PostgreSQL 固定入口 28 通过。接手头 4 个工作流与 7 个作业全绿。当前 15 通过、1 未测、9 外部阻塞、7 失败、1 待独立审查。单执行者自测，详见[续验结果](../../development/backend-readiness.md)。
- **核定 T216 反馈鉴权，补齐 PostgreSQL 换机恢复、额度与 T107 资料检索回归** `08f93cd26016dacf06dea269fc0ecb2229c55deb`。T216 依固定规范纠正验收表，权限未变。PostgreSQL 固定 24 项通过，扩展 110 项全部通过，资料检索故障修后另批 28 项通过。旧 108 通过、1 失败为上阶段记录。33 组仍为 15 通过、1 未测、9 外部阻塞、7 失败、1 待独立审查。单执行者自测。
- **A31 知识库与反馈后端回归通过，复核 18 组，保留旧端和实机缺口** 交接 `f87cf3461cd5e0535e74a54db0ad1905a4ed75ab`，直接父提交为 `d9568783d53d024977f1d74b5f691b229a158b93`。原头与此交接的 4 项 Actions 均成功。扩展 108 通过、1 项调用 SQLite 专用备份在 PostgreSQL 失败，分库恢复另验通过。全部 33 组为 15 通过、1 未测、9 外部阻塞、7 失败、1 待独立审查。详见[本次后端复验](../../development/backend-readiness.md)。
- **此前检查点 · A31 帮助可见性、事务与检索分页，隔离回归中** `d9568783d53d024977f1d74b5f691b229a158b93`，父提交 `4d210cb983691470808b3d885ea2396c542ffa68`。修前新测 4 项失败，另复现同标识竞争 500。SQLite 27 通过，321 命中全部可查，100 条页从 205 降至 4 次 SELECT。PostgreSQL 扩面尚未计入。 单执行者自测。
- **A28 公告发布、收件隐私、分群统计与事务审计** `81a701ae5fdadb557f4c5857e679d187e9c55063`，父提交 `243a7c94f45bf2801166ae29409d8d2fc85bd11a`。重复发布 409，名单不下发，10001 人无漏收，单人读取仅加载本人。T194 半断网列表差异仍在。 单执行者自测。
- **A31 时区、窗口校验、快照并发与 18 组补验** `b88da233eba6b0558598dbe50c6ad98aa4d9da5d`，父提交 `81105f66a373266332c9fbb03965c2c26ece91b9`。重放旧表单，UTC 时段可核对，过期版本拒绝覆盖。A23、A32 隔离通过。A28 已复现重复投递和审计丢失。 单执行者自测。
- **A12 / A09 在途退款额度保留与单次冲正** `c79d64037b7eca867d502f26a4e9ef52ab582057`，父提交 `2265524efe2309ed385866d2e5b196e93739ff9b`。渠道处理中保留原订单额度，回查不一致不解锁。151 项 SQLite、14 项 PostgreSQL 通过，仍需实账核对。 单执行者自测。
- **L8 薄弱点逐条分页及旧本掌握后新增失分，补验历史上限和社区通知** `2d603389cfaeef89802d4b66354347e0ec735835`，父提交 `0c53bcb682dc097d483d5283ab846e2405ce3384`。修前 2 项失败，修后 49 项学习回归、21 项 PostgreSQL 环境检查通过。1000 对同章数据 4 SQL。98 表冷恢复一致。 单执行者自测。
- **L7 重考可比性、对应成绩编号及历史补录** `ab07511d7b3e37337aa9e5d19e689a4916917977`，父提交 `0692f5ae240880b9433996e5dfa6e1d21b19f9de`。两个缺字段场景已补。40 项回归、独立 PostgreSQL 19 项及同版冷恢复比对通过。 单执行者自测。


- **L2 周计划逐科说明建议分钟、已有任务与未排原因** `2009d63dca5f4137e8a37be0303d670a8dd7c09d`，父提交 `66addbda90c13b38f5f4c375281bde7bfe4ab09e`。三种预算与原快照一致，SQLite 40 项和 PostgreSQL 15 项通过。 单执行者自测。


- **核实支付成功证据、重试与并发，更新十组验收映射** `b9f35d27063cefc57e15ff6dcca3dc35eff3b371`，父提交 `1c51edf502429aeee3616f0ee3453a15cc162191`。T200 防止误确认和重试冲突。65 项交易回归、9 项 PostgreSQL 与 4 项支付重放通过。229 项按 33 组保留原编号，13 通过、9 未测、9 外部阻塞、1 失败、1 待独立审查。 单执行者自测。


- **退出后实时消息隔离、访问日志、AI 撤销与客户端兼容复验** `fd5326f53eaaddea9fc45df3289d88dfc729ba31`，父提交 `34d477b514fb66ecb75a337dd342c398909b3c6e`。修复退出后旧设备仍能取消息及访问日志含票据。9 项事件和本地代理、5 项 PostgreSQL 专项通过。实际外部渠道和独立审查待验。

- **退款实付核验、重复履约与人工订单审计** `39eb4d754021fea3825c02670b8abf2133af6794`，父提交 `293428364385d99904291d58e7e955c90ec90598`。P0 并发履约、退款核额与审计回滚已修，51 项定向、3 项 PostgreSQL 并发和 2 项数据库专项通过。真实商户及历史账务另核对。

- **会员与凭证隔离、沙箱禁用、模考成绩保留回归** `656d7a5e792c8a9e2c1927f7b12075263e49f963`，父提交 `64367e194c10df67024ea04237600d82158efef4`。新增 5 条，定向分两批 59 和 15 项通过。33 组指定检查通过 13、未测 12、外部阻塞 8。客户端隔离导出 62 项通过。双账号交接初跑超时，原条件复跑两次通过。619 条全量及最新工作流见 PR。无真实渠道和独立签字。

- **换机同步与计时批量读取 T19-READ、核心流程备份恢复** `9b580b66e40ab9c87c844c2b944f5432d4b9445c`，父提交 `9ea39d60f30334ae6e5b23671a9c2300fe2d8da6`。1000 条会话下全量、增量首页、冲突查询为 3/4/2 次。42 项定向、1 项连续恢复、2 项 PostgreSQL 专项通过。8 次并发只写所选 2 项，恢复后重试不重复。前一实现的现有客户端 186 个视口路由组合通过。最终 614 条回归与工作流见 PR 最新头。未合并或发布。

- **离线错题重发冲突 T20-REVIEW** `f78983241fb8b2ee43461cb958220a5f3691ff41`，父提交 `55cc5828cd7df1e01c5ac35ae37197bb010a55dc`。换设备重发分叉历史，保留拒绝原因并提供可单独挂起的本人记录。41 项定向、PostgreSQL 2 项、33 项仓库检查通过。现有 Chromium 学习链及双账号交接通过。重复选本机仍不会覆盖云端作答，真实设备待联调。

- **正式版验收范围、229 条历史映射与离线计时多选裁决 T93-PG** `98b8c20f183415fb79c545c94ebac79029ae1c35`，父提交 `78a538c9449934867e078ccc914b6186a94c9f7c`。首次将历史 T 用例归为 33 组。长操作号原使 PostgreSQL 裁决失败，定长后恢复 4 段 6000 秒。常规 610 通过，1 条默认跳过在隔离新库另测，连同旧库升级共 2 项通过。备份还原结果一致。前端只读导出复验。部署元数据 403，独立审查待办。

- **院校核对与周计划事务** `9711c9855dc93649f8ac6f1a70f443172a32c65a`，父提交 `1ca418c7a408b5c2e0cecb76d20a7e1978b2ab2f`。本轮 [12 项后端清单](../../development/backend-readiness.md) 已实现并完成定向验证，后端新增接口未改前端。周计划、成绩和复习 10 项定向通过。PostgreSQL 17.12 旧库迁移后实测模考关联、错题作答、分科排期和重放通过。SQLite 新库升级到 ea2c9bd047d1 并通过模型检查。最终 609 项回归与 CI 以 PR 最新头实测为准。
- **模考关联、成绩分析与薄弱反馈** `89a1a39eb8fc403f46e91d82bbeb8c4bae744041`，父提交 `2ee987b475538796a61ed187c75166e950c04e8e`。新增可空模考关联与账号内唯一索引 ea2c9bd047d1。手工录分保留，旧数据不推定模考。有模考关联时拒绝降级。SQLite 迁移 3 项、PostgreSQL 17.12 旧库升级及业务检查、成绩与相关回归 35 项通过。详见 [后端清单](../../development/backend-readiness.md)。
- **错题间隔复习与离线进度** `7805472960bf7573fd2c328c76f19308c9cab9a1`，父提交 `d2035fb12165365d498259c50b50fa19a16c6d7b`。本人到期队列、间隔作答、历史兼容与同步回归 31 项通过。含新增并发场景的 3 项再测通过，同一版本两个请求仅一个成功。API 注记见 [后端清单](../../development/backend-readiness.md)。
- **专注租约、奖励和成绩边界** `5fe329dc8a9d4d1cec8e5920e042709202e9f7aa`，父提交 `e57edf071e5a3e85b5f5cffd567a487e52db073d`。同一任务完成只奖励一次，保留旧余额。复盘先到时记录本人备注，等本人无冲突且有实际时长的会话上传后再结算。结算同步释放租约，拒绝旧开始时间覆盖新一轮。初试、复试和目标分受满分约束。后端定向 46 项通过，去除弃用调用后复测星光规则通过。
- **后端学习查询与执行日** `5942f903b820a96a648d40ff1d8224437b487f52`，父提交 `aeac7a56f2034862a000af4a66200755e1036f4c`。本轮转为只开发后端。见 [12 项后端清单](../../development/backend-readiness.md)。首次在 PostgreSQL 17.12 旧库升级后查总览复现 json_extract 未定义，修复后总览、任务顺延、本人摘要、共享及账号隔离在同一临时库通过。SQLite 定向回归 57 项通过。此前 aeac7a5 本地后端三组 592 通过，独立 PostgreSQL 配额并发 1 通过。
- **界面走查、备考流程与双账号验收** `92f0cfefe99dab436a21b46c04fc26da23e7ac62`，父提交 `678de1c851ad07d09f5a9988e419a8ee18661849`。删去复盘重复标题，调整表格固定列、按钮、专注、头像和后台概览。目标院校移到基本信息，更换后须核对再保存。错题按校时后的剩余时间展示，旧日期按北京时间迁移。浏览器 186 组静态页面、11 个学习节点各 3 种宽度通过，两个隔离账号实测撤回、拒绝、模拟到期、接任和刷新后双方权限。前端 5 个 Node 用例和 821 个 Vitest 用例通过，默认跳过的管理端 Chromium 用例单跑通过，构建及依赖审计通过。初次后端全测进程跨越代码变更，旧 ORM 与新迁移产生两次差异，已在新进程复验 3 个迁移用例和全新 SQLite 建库比对通过。相同后端的父提交 678de1c GitHub CI 全绿，最终提交需单独核验。
- **分科周计划与执行日** `e3c8d16120f6c0f2f8d40c8d6fefc8282b555287`，父提交 `b44db250f895646341da7f05ad56315b58e8ed8e`。新增 /plan，可保存专业和分科目标，按可用时间、错题及同分制最近成绩预览，逐项确认后在本机事务内加入任务与同步队列。执行日优先于截止日。后端 69 项、前端分批 75 和 20 项、构建通过；PostgreSQL 旧房间迁移和配额并发实测通过。
- **真题模考与失分复盘** `86d270622d6ad03778f15a2e2361b16ee1fb6407`，父提交 `0e45e53738a219c49726c89f35d9193d4c517bb7`。新迁移 d14e9c238af6 在 SQLite 升级、模型检查、旧记录往返及含反馈拒绝降级通过。分数、错因及账号隔离等后端 20+1 项通过，前端 75 项通过，生产构建通过。交接基线的 Chromium 122 组和依赖审计通过，本轮需复跑。

**接续** 逐项回读 PR #244 最新精确交接头、4 个工作流 7 个作业及 PostgreSQL 56 项。优先独审 A05、A07、A10–A15、A25、A27。核对历史券锁、已付未发、附件错链和旧活动通知。接手前先看首发核对单及最新 PR 证据，等待发布目标、真实渠道、实机、前端解冻和独立审查，勿重复已验实现。单执行者，不合并或部署。

### 恢复与验收顺序

接手时按以下命令只读核对，确认工作树干净、远端包含本次实现，且与 PR 来源和头部一致后才快进。实现、交接、独立审查与发布各自记录。不要套用下方旧版本的实测数量或“未配置”结论。

```bash
git status -sb
git fetch origin
git log -6 --oneline
git rev-list --left-right --count HEAD...origin/refactor/yanshi-modules-20261226
git merge-base --is-ancestor 9b580b66e40ab9c87c844c2b944f5432d4b9445c origin/refactor/yanshi-modules-20261226
gh pr view 244 --json state,headRefName,headRefOid,baseRefName,reviews
gh pr checks 244
```

后端优先执行 `cd server && python -m pytest -q app/tests/test_sync_cursor.py app/tests/test_spaced_review.py app/tests/test_integrity_workflows.py app/tests/test_study_recovery.py`。PostgreSQL 专项每次准备全新合成库，复用配额库会留下同邮箱测试行。前端兼容验证在临时导出副本执行。

1. 先读 `AGENTS.md`、[中央队列](FOUR-CODEX-QUEUE.json)和[交接台账](HANDOFF-REGISTER.json)。先检查 `git status -sb`，再执行 `git fetch origin refactor/yanshi-modules-20261226`，确认 PR 最新头包含上述实现提交。已有工作区只做快进同步，禁止覆盖其他修改。查看最新 CI 失败日志，优先修复启动、迁移、功能回归和安全审计问题。
2. 按 `CONTRIBUTING.md` 配置隔离环境。使用 Node 22，运行 `cd web && npm ci && npm test && npm run build && npm audit`。使用 Python 3.12 和全新测试库，在 `server` 执行 `python -m pip install --require-hashes -r requirements.lock`、`python -m pip check`、`python -m alembic upgrade head`、`python -m alembic check`、`python -m pytest -q`。用独立审计环境执行 `python -m pip_audit -r requirements.lock`。本次将 Pillow 改为 pyvips 和 pyvips-binary，重点检查 Linux 镜像加载、WebP、透明图、头像裁剪、附件访问和 AI 图片读取。禁止跳过审计。
3. 构建后在安装了 Playwright、Chromium、后端依赖的测试环境，从仓库根目录执行 `AI_ADMIN_CHROMIUM=/usr/bin/chromium python tools/check_release_ui.py /tmp/yanshi-ui`。脚本创建临时账号和数据库，按 320、390、1366 像素检查访客、学员和管理员静态页面，包括越界按钮。再运行 `AI_ADMIN_CHROMIUM=/usr/bin/chromium python tools/check_study_flow.py /tmp/yanshi-flow` 和 `AI_ADMIN_CHROMIUM=/usr/bin/chromium python tools/check_room_flow.py`，仅使用本机临时账号和数据库。手测页面返回、导航焦点、弹窗、长标题和窄屏键盘遮挡。
4. 按学习顺序验收。新账号可跳过日期和梦校，首页选择或创建任务，携带科目进入专注，结束后勾选任务。跨午夜、离线、冲突以及新增另一任务后验证只顺延已确认的任务。逐项重排逾期任务。错题先作答再看解析，按最早到期顺序复习，重复提交不能推进两次。真题按同年同科多次录分，检查超过 500 条、删除确认、切换账号和跨科目均分。手动录分不再奖励星光，保留历史余额。
5. 管理端检查人工订单深链与筛选。用两个测试账号实测房主转让、拒绝、撤回及过期。邀请暂定 24 小时。迁移 `adc0e2b6d419` 含转让历史时拒绝直接降级。确认备份和恢复路径，再由独立审查者核验最终 SHA。支付、邮件、AI、对象存储、生产配置与真实发布均未验收。不要直接合并或部署。
6. 当前优先核对使用体验，暂停堆叠新功能。以已填资料和空白账号分别检查每页，按优先级消除重复入口、遮挡、误导性数字和无法恢复的输入。分科周计划已按个人预算、执行日、错题和同分制成绩生成可勾选建议，不能代替招生目录或录取预测。新账号默认保留数学、英语、政治、其他，专业课按个人方向在科目管理里选择。不得批量覆盖原有课程。
7. 回退界面时同时回退组件、样式和测试，保留个人数据。回退数据库前做隔离恢复演练，含新增反馈的 `d14e9c238af6` 及含交接记录的 `adc0e2b6d419` 均有降级保护，不要强制清列或清表。

### 0e45e53 交接时的历史验证边界

阶段性前端回归两批分别通过 92 和 65 项，范围有重合。后端学习相关 26 项、交接 8 项、图片规范化 4 项通过，独立 PostgreSQL 迁移与配额检查通过。前端 npm 审计当时为零已知漏洞。上述数据属于分批自测。

第二轮浏览器检查 122 组中有 2 组报告院校开关缺少可访问名称，已补标签，须复跑。早先两处跳转分别是旧房间入口与非会员发布资料的权限引导，脚本已显式校验目标。顺延空列表测试按现有 API 的 400 响应修正。最后一批改动、图片依赖替换、完整 CI 和生产风险仍须核实，不能把阶段结果当成上线结论。

## 历史领取顺序（2026-12-08 对账）

2026-12-08 对账结果：R1-01A 身份集成分支的 PR #32 已于 2026-12-08 合入 main（批次 PR #174），开发侧 D-A1–D-A5 的 Issue #22–#26 已关闭；当前没有已授权且无阻断的实施切片可直接领取。

剩余事项按性质区分：

1. **独立审计**：Issue #27 `[V-A] R1-01A 逐切片独立审计` 仍开放，V-A1–V-A5 保持 `awaiting_evidence`。单执行者自查不能替代独立审计。
2. **研究闸门**：Issue #18 HIST、#19 R-B1、#20 R-B2、#21 R-02 仍开放，缺 Owner 实施授权与已入库的远端核验交接包。
3. **外部配置**：生产部署所需的 `DEPLOY_ENABLED`、Azure OIDC secrets 与服务器执行权限均未配置；完成代码与本地运行验收后仍不能宣称上线完成。

按[单执行者研发协议](../COLLABORATION-PROTOCOL.md#当前协作模式)及[授权台账](AUTHORIZATION-LEDGER.json)执行。每次开工核对远端与工作树；没有可领取的已授权切片时，返回 `NO_AUTHORIZED_TASK/BLOCKED` 并列明原因，只做整改、回归或证据整理，不制造新功能。

历史记录：优先接续 4C-ID-001 的 #32 替代候选及未闭合验收。并行角色和授权限制见下方历史记录，适用合同和技术依赖继续逐项核对。

## 历史 C2 领取方式

> **四个 Codex 领取任务时**，从[四人队列](FOUR-CODEX-QUEUE.json)读取总控已分配给自己的卡片，并按[协作手册](FOUR-CODEX.md)交接。以下 C2 规则用于核对既有任务及依赖，实施权限参照[最新授权](AUTHORIZATION-LEDGER.json)。

本文件落实已批准 C2 Q1–Q6，不授予新开发或远端写入权限。

每次开工、恢复、切片完成后，读取 main 最新 [开发入口](../DOUBAO-START-HERE.md)、[待开发任务池](READY-BACKLOG.json)、[实施池](DEVELOPMENT-BACKLOG.json)、[依赖](DEPENDENCY-GRAPH.json)、[授权](AUTHORIZATION-LEDGER.json)、[交接](HANDOFF-REGISTER.json)、[阻断](BLOCKER-REGISTER.json) 与 [审计池](AUDIT-BACKLOG.json)，固定实际 spec_ref，并单独报告本地代码父基线。

1. 对照本地 git status/log/diff、合成迁移与运行证据；只跳过已有真实通过证据的工作，不重复开发，不覆盖本地成果。
2. 按任务 ID 与依赖拓扑领取首个未完成、已授权、前置条件已满足的切片。A1→A2→A3→A4→A5。下一切片的硬依赖必须核验，不需等待无关切片的审计；依赖审计发现 blocker 时停止受影响链。候选、待审批、待证据的记录不能当作通过。
3. 每片完成后保留本地提交或 diff、命令/环境/退出码/真实输出、测试 ID、证据 SHA-256、失败与阻断；交 Owner 转给独立审计。禁止在没有代码推送授权时上传代码或自行更新 GitHub。无远端写权限时本地记录进度，不假设远端任务池已同步。
4. 再读最新任务池，比较规范变更；如影响已做工作，提交差异审计，不自行改变合同。若存在已授权且无阻断依赖的任务，继续执行。若没有，返回 NO_AUTHORIZED_TASK/BLOCKED 与原因；只做已授权的整改、合成回归或证据整理，不制造新功能。
5. A5 完成后，B1/B2/R1-02 必须分别具备 Owner 实施授权、已入库并远端核验的交接包、依赖及安全准入。研究完成或 Issue 已创建都不等于实施准入。研究方持续更新队列，Owner 不需复制全部规范。

返回格式：task_id, spec_ref, code_base_ref, local_commit/diff, test_results, evidence_paths_sha256, blockers, next_task_id, next_task_eligibility, next_task_reason。明确 pass/fail/blocked/not_run；独立审计由 ChatGPT 根据证据完成。两 AI 不具备默认直接通信或后台自动执行，须由 Owner 触发工作并交接尚未共享的证据。

## 已批准第二轮审计补充
A1 tests=[]不得视作验收通过，按原worklist提供字段差异、FK、真实隔离迁移及回滚证据；A5执行全48项。分别记录local_status和audit_status，不能自行签署独立审计；同类失败既有授权内最多3次自动修复，超过上限报告阻断。参见[原始持续开发交接](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/DOUBAO-CONTINUE.md)。原权限和依赖不变。
