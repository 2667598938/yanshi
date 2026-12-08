# 2026-12-07 单执行者研发检查点

规范与代码父基线均为 `591ad256a69d0e30e276ba58f1b125934fd6bc49`。测试运行在临时 Cloud Linux x86_64 环境。旧分支和草稿保留，远端分支回读与表中候选一致。

| 任务 | 固定候选 | 证据 |
|---|---|---|
| 4C-GOV-001 协作迁移和队列 | `2b4358a9dc8446f1e853e796cdcefeae93bd2d62` 初始切片 | [#144](https://github.com/2667598938/yanshi/pull/144) |
| 4C-ID-001 身份替代候选 | `99766bb7ece0d89c785ee925b0bb822c4ac7fdb8` | [#145](https://github.com/2667598938/yanshi/pull/145) · [原 #32 交接](https://github.com/2667598938/yanshi/pull/32#issuecomment-7487855053) |
| 4C-GOV-001 交付矩阵 | `5d91ac2a84c423c8641f69bbdb069c11ca45f665` | [#146](https://github.com/2667598938/yanshi/pull/146) |
| 4C-COLLAB-AI-009 解散房间 | `c0812b176335ad1abaa647ce66295310c780d90e` | [#147](https://github.com/2667598938/yanshi/pull/147) |

## 运行证据

- 身份后端使用 Python 3.12.14、Docker 29.9.2、无网络 PostgreSQL 17.12。运行 `python rebuild/r1-01a/tools/migrate.py up`、`python -m pytest --tb=line -q rebuild/r1-01a/tests`、迁移 `down` 及再次 `up`，全部退出 0。73 项通过、0 失败、0 跳过，1 条依赖弃用警告。迁移应用、回滚和重新应用均提交事务。命令实录 SHA-256 `f8c3cb75e80607f6318d2d61fd7aaa67ce6d69aa159031f5ece6cb233f208bd2`。GitHub 同一候选身份专项及常规 CI 成功。回读的 [CI ZIP](https://github.com/2667598938/yanshi/actions/runs/47859056394/artifacts/16075929435) SHA-256 `b39e4fe31f271e02ff7bfa5d2a9ec435c20980deaf202e12621783e16e6c336b`，脱敏 XML SHA-256 `91e0fffb5e3f6d5d90198f2af67157f6824553366dca89d65e183d9f287c44c9`，73 通过、0 失败、0 跳过。[常规 CI](https://github.com/2667598938/yanshi/actions/runs/47859056321)
- 身份前端执行 `npm test --prefix web -- --run src/api/identity.test.js src/api/identity-legal-pagination.test.js src/api/identity-storage-lifecycle.test.js`。8 通过、0 失败、0 跳过，退出 0。原始输出 SHA-256 `cc776c476dd13e2ee52b56d328fe628f4c4dc6686feb4e6d323484fe81cdc2b5`。
- 身份浏览器用 Chromium 156.0.8078.79、隔离 PostgreSQL 和环回 TLS。运行 `python -m pytest -q --tb=line rebuild/r1-01a/tests/browser_session_check.py -k 'not a5_entry_proxy'`。22 通过、0 失败、0 跳过，2 项代理另跑，退出 0。原始输出 SHA-256 `1580cf688f47a761d22be365c5f89c2a261ab21b61446eda63afa9b1e8e270f9`。
- 代理复验运行同一浏览器文件的 `-k a5_entry_proxy`，`YANSHI_A5_PROXY_PREVIEW=1`，使用独立解释器运行合成旧栈。Nginx 镜像为 `nginx@sha256:30f1c0d78e0ad60901648be663a710bdadf19e4c10ac6782c235200619158284`。两项实际通过、0 失败、0 跳过，22 项已在直接浏览器集合运行，退出 0。原始输出 SHA-256 `4ac17e79ade55740011f98241d0e3b49ab3fa60e94582b0620e92c04ebdb5a92`。前序一次镜像源 503、两次临时脚本格式错误均发生在执行用例前；本次已补齐该用例范围。
- 房间测试使用 Node v24.22.3、npm 11.19.1。基线带新增回归执行 `npm test --prefix web -- --run tests/room-lifecycle.test.js`，退出 1，取消确认后重复队列和离页提交两项失败；修复后同一命令 6 通过，最终整个前端 `npm test --prefix web` 694 通过、1 跳过、0 失败，退出 0。该证据覆盖房间操作界面，SOC11-T44 的其他业务条件继续按原合同验收。
- 矩阵重新核对 154 产品决策、12 工程方向、555 F5 行及其中 114 个不变量，另关联 48 身份和 64 AI 专项。原 `python docs/specification-baseline/validation/verify_f5.py` 退出 0。此处为规格和追踪结构验证。

本目录文件摘要见 [SHA256SUMS](SHA256SUMS.txt)。以上是本执行者验证和 CI 制品回读，新增候选需独立审查。身份正式入口、真实外部渠道、生产旧数据及发布准备沿原门禁继续。Cloud 未观察到其他本地写入者；其他会话状态仍未核实。

## 游客专注双标签阻断复现

固定候选 #160 `89e5cb6b3f2ae95fc6218fce946ff240b5185f82`，Python 3.12.14、Chromium 156.0.8078.79。候选目录以锁定依赖运行 `npm run dev --prefix web -- --host 127.0.0.1 --port 27341 --strictPort`。执行[探针](guest-timer-two-tabs.py)时，在同一全新 Chromium 上下文打开两个标签，调用候选的实际 Pinia 计时和 IndexedDB 结算，两个标签均开始并保存 2 秒记录，两个区间重叠；同步队列为 0。单写验收失败，退出 1。探针通过本机装载测试入口调用计时 store，正式游客路由尚未验收。见[原始输出](guest-timer-two-tabs.txt)。

公开生产检查 `/`、`/health`、`/health/ready` 均 HTTP 200。镜像发布工作流构建成功，部署作业跳过，生产实际 SHA 与 digest 尚无主机证据。[镜像运行](https://github.com/2667598938/yanshi/actions/runs/47843033172)

## 下一检查点

- 房间历史迁移 [#148](https://github.com/2667598938/yanshi/pull/148)，候选 `e933f0ffee81524cf366a56ae51d928d213e90e5)，继承 #140 的 `23669d0e48ebf4c200df9dfdcdce4a67465844b3`。在无网络 PostgreSQL 17.12、psycopg 3.3.2 下，基线迁移退出 1，候选升级、回滚、重新升级至 `a1c7e3f5b9d2` 退出 0。七个旧房间和 106 条成员关系的投影与预期逐字节一致。SQLite 兼容回归作为单独检查运行 2 通过、0 失败、0 跳过。归档原始输出为 `room-capacity-*.txt.gz`。
- 排行榜跨日用例 [#149](https://github.com/2667598938/yanshi/pull/149)，候选 `f52c2bb337717da527cf14f3b62a8f421894088d`。原 [#146 CI](https://github.com/2667598938/yanshi/actions/runs/47859789265/job/146770472798) 实际 476 通过、1 失败。修复用例后按固定周一凌晨验证已有聚合逻辑，测试房间及复用夹具的四个模块本地 30 通过、0 失败、0 跳过。矩阵新候选 `ef40a495853cead8ea776b05581d2603a5207cf6` 记录 #147、#148、#149 的有限验收范围。两项变更候选的独立审查均待办。
- #147 房间后端回归在命令沙箱内卡住于 TestClient 线程调度，超时退出 137。使用相同固定代码与锁定依赖在可正常调度线程的 Cloud 执行模式重跑，6 项通过，0 失败、0 跳过。前端构建与同候选 GitHub CI 通过。两次结果均保留。
- 同一规范的 R1-01A 归档结构验证需要 `jsonschema[format]==4.26.0`。仅安装 `jsonschema` 时日期格式负例失败，加装格式校验依赖后 21 个正向形状与 74 个负向用例通过。归档文件未改。
- 镜像工作流记录的主线 API digest 为 `sha256:fc4333e697a347d33c6012712bc6ea5ea63a68c4f10692e5a062963db1bc8c66`，Web digest 为 `sha256:185a6780833b217fb00dc9b20269bf63ec7f77447770ec1a360c815fbebf95e4`。生产是否使用这些制品仍未知。读取当前自动部署变量时 GitHub 集成返回 403，无法据上一次跳过推断此时仍关闭。
- GitHub 分支 API 显示 `main` 的 `protected=false` 且没有所需检查或有效规则。A00-05 历史精确目标为隔离底座分支，仍须单独验证 PR 工作流、实际检查强制和可用审查路径。R-HIST 在全部现有远端 refs 可达对象中未发现原 ZIP 对应大小或路径，未找到可核验的处置文件。原件位置与摘要仍按 [#18](https://github.com/2667598938/yanshi/issues/18#issuecomment-7460536357) 追踪。

## 引导与统计接力

- [#150](https://github.com/2667598938/yanshi/pull/150) `5e26c5b2fac18a6228ba6047bc1460cd3172ee34`，已完成用户可从账号设置进入只读指引。定向 61 通过，前端全量 693 通过、1 跳过，CI 已通过。
- [#151](https://github.com/2667598938/yanshi/pull/151) `f49fceea4462de5c6de270a5c29db95bc4cc07cd`，作为 #150 的子切片逐项略过未知考试日期和梦校，定向 62 通过。[固定分支手动 CI](https://github.com/2667598938/yanshi/actions/runs/47865884313)。父候选满足集成条件后重新定位 PR base，并以当前 SHA 的正式 PR 检查作为合并证据。
- [#152](https://github.com/2667598938/yanshi/pull/152) `ea8d0fb10041976261a9556ebd01e14302d1b059`，首页、梦校墙及校园相册读取个人日期，缺失状态无伪造倒计时。定向 13 通过，前端全量 695 通过、1 跳过。已回填到矩阵 [#146](https://github.com/2667598938/yanshi/pull/146) 的 `39f3c3e876333035c4153382ce25d64cf9aee10b`。
- [#153](https://github.com/2667598938/yanshi/pull/153) `da44937afd630dc0737f2c944b7ba57facf19b37`，主页、桌面导航、名片和周统计区分未知目标、休息日与有效目标，名片按未取整分钟计算进度。定向 16 通过，前端全量 696 通过、1 跳过。#150 至 #153 当前候选均待独立审查。
- 此前 Codex 1 实施的退出房间 [#130](https://github.com/2667598938/yanshi/pull/130#issuecomment-7488390505) 已完成只读独立复验。候选与最新 main 的组合各 9 项通过，作用范围为已有退房防重及计时分离。保留原 PR，核实自动部署开关和适用合并门禁后处理。
- A00-05 的精确隔离底座分支 `rebuild/r1-00-foundation` 当前 `b0d6890084e7aafdd37fdee7c362078150bdc97a`，GitHub 分支 API 返回 `protected=false`、required checks 为空。待核对 PR 触发工作流与独立审核账号。
- AI 分支祖先验证确认 #137、#138、#139 已进入 main。#140 的旧 UTC 账单修复由 `fbe6ba7119f5a5b642d418726e6a8e3f152c5866` 覆盖，PostgreSQL 迁移补丁已提取到 #148。保留在途历史并继续实现已批准的每日调用和全局默认免费额度。

## 免费 AI、备份与游客隔离

- [#154](https://github.com/2667598938/yanshi/pull/154) `e386292f15e3a61a9b1e4ce62814c08c3f495e6f`。AI 免费额度定向应用 2 项通过，AI 后端回归 59 项通过；前端 693 通过、1 跳过。无网络 PostgreSQL 17.12 双独立连接同时争抢最后一个名额，仅一条预留成功。拒绝后没有 Run 残留，派发前释放可重新预占，真实并发用例 1 通过。原基线空库启动失败归档，候选环境用 #148 初始化。未验证真实供应商费用或生产策略。
- [#155](https://github.com/2667598938/yanshi/pull/155) `da5649a7e91603c370663172fd170120c9694392`。本地附件缺失及截断在基线 2 失败，修复后备份与部署回归 7 通过。对隔离 SQLite WAL 和合成附件实际执行 `backup.py --keep 1`、`restore.py`，截断使新备份明确失败且保留原包，原包校验及新目录恢复成功。生产备份、恢复及远程对象仍待验。
- [#156](https://github.com/2667598938/yanshi/pull/156) `55566242c8f0a00920c5a25beecf3d18261bc33a`。旧登录自动复制游客任务，新增基线用例 1 失败。中间全量用例有 1 个依赖游客错题自动迁移的夹具失败。改用本人库的历史错题继续验证日期升级和入队。最终定向 67 通过，前端全量 694 通过、1 跳过。显式导入的来源、选择去重、同步及确认回执仍受 B09 合同和环境验收约束。
- 三项均已从远端 PR 回读固定提交，独立审查待办。前四节中的各候选证据继续适用。

## 个人梦校、注册隐私与游客本机任务

- [#157](https://github.com/2667598938/yanshi/pull/157) `7192cedb682587079ab9f6fa95d113dfcd50b8df`，仅用当前账号的梦校，未选状态不显示旧缓存。基线 1 失败，叠加 #153 的最终候选定向 21 通过、前端全量 697 通过、1 跳过。[固定分支手动 CI](https://github.com/2667598938/yanshi/actions/runs/47871906113) 通过。父候选集成后重定位 PR 再执行常规门禁。
- [#158](https://github.com/2667598938/yanshi/pull/158) `92608dc8110a6aaae8ed41aed2f283a52aa89c7f`，发码与验证前统一响应，验码成功后才提供已注册指引。基线 1 失败，修复后合成邮件目录和临时库的身份回归 19 通过。归档基线日志隐去合成验证码。真实邮件和正式身份入口仍待独立验收。
- [#159](https://github.com/2667598938/yanshi/pull/159) `5a3b3da58e123c012960aea26c2a697b32188a48`，基于 #156 禁止登录自动迁移。基线 3 失败，定向 71 通过、前端全量 697 通过、1 跳过。Chromium 156.0.8078.79 在 390×844 下连接真实隔离 FastAPI，游客离线添加任务、刷新、更新状态、未入同步队列、AI 登录限制和实际账号隔离均通过。首次运行仅请求观察器误计 Vite JavaScript 模块，修正后复跑，保留原记录。主动导入、游客计时与生产部署未验。
- [#146](https://github.com/2667598938/yanshi/pull/146) 候选 `16342ca303922c59f55d09a30d4b8c456e65945a`，补齐专题、历史 QA、一致性与 F0/F5/中央阻断登记，1773 个互异源编号；同一行为仍可能有多个来源。TSV SHA-256 `bcf57d7eb2fa7e869c1b1a8f0a7cd9152fb4147d083b7c0afc18077f53117cb2`。F5 结构验证通过，审查尚未完成。

## PostgreSQL 持续验收、游客专注、梦校与发布恢复

- [#148](https://github.com/2667598938/yanshi/pull/148) 更新至 `c99b898be696320e259dc9e5322a4c076b9d0427`，保留已验证迁移并新增固定镜像、测试驱动与 CI。常规 CI 和 PostgreSQL 17.12 专项均通过。实测升级、回滚及重放后 7 个历史房间及 106 条成员身份一致。两个早期脚本业务断言通过，但套接字清理失败，修复后整段退出 0。[GitHub 制品](https://github.com/2667598938/yanshi/actions/runs/47876166678/artifacts/16084757260) 已按 ZIP 摘要 `8777c49fe64ab1512eb71191487dd5c4dce29c7303e6785e20f0d6353d8a10bc` 回读，1 通过、0 失败、0 跳过。
- [#160](https://github.com/2667598938/yanshi/pull/160) `89e5cb6b3f2ae95fc6218fce946ff240b5185f82`，新游客专注持久化自身来源，旧来源保持未知。定向 19 通过，全量 697 通过、1 跳过，手动 CI 已通过。父 #156 审查与集成待办；游客计时入口仍需跨标签页单写入验收。
- [#161](https://github.com/2667598938/yanshi/pull/161) `d381bc1756d949225450524d1cb577cb1712e608`，列表与详情直接读取共享示例和个人覆盖，目录 GET 无复制副作用。定向 17 通过，覆盖个人删除、附件权限和共享文件保留。该证据限于现有梦校，正式招生数据证据仍待专项验收。
- [#162](https://github.com/2667598938/yanshi/pull/162) `daef986ca8da14e6faec8d44c3dec262c89d0e06`，已取得本人目录或可信的空缓存时不会重插隐藏项。定向 20 通过，全量 694 通过、1 跳过。
- [#163](https://github.com/2667598938/yanshi/pull/163) `8f1b0b0a0731402e8fec9a17139b9ac4e47af60c`，实测发布备份 CLI 恢复新归档，失效外键触发校验失败、前一有效包保留、失败包独立。定向 8 通过，Shell 文件分别通过语法检查。父 #155 的独立审查与集成待办；生产主机和远程对象的恢复演练尚无证据。
