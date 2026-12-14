# 开发导航

[返回文档](../README.md) · [提交约定](../../CONTRIBUTING.md) · [当前任务](../../AGENTS.md)

| 目标 | 打开 | 使用方式 |
| --- | --- | --- |
| 启动与定位 | [本机开发](local.md) · [代码入口](modules.md) | 按页面找到接口、存储与测试 |
| 领取工作 | [开发顺序](next.md) · [交接台账](../specification-baseline/management/HANDOFF-REGISTER.json) · [逐提交复核](verify-inventory.md#按提交复核整理交接) | 核对最新主线、在途 PR 和实际任务 |
| 核对分支和 PR | [复核命令与退出码](verify-inventory.md) | 先核对分支移动、PR 改投和草稿状态，再核对[文件与冲突](verify-inventory.md#固定文件与冲突) |
| 核对身份专项 #27 | [四项部分覆盖与来源复查](replay-27/README.md) · [三种构建](replay-27/README.md#区分默认构建与两个专项构建) | 区分主应用功能清单和 R1-01A 的 48 项专项验收 |
| 复核历史链接 | [固定提交与 PR 说明](verify-inventory.md#检查固定提交链接) | 按目标版本检查路径、章节和行号，区分本地缺对象与链接错误 |
| 复核依赖审计 | [五次 CI 与锁文件](dependency-audit-2026-12-13.md) · [比较新候选](dependency-audit-2026-12-13.md#比较新候选) | 查 5 项中等风险的路径、公告与 CI 阈值 |
| 接手 2026-12-14 依赖候选 | [#239–#241 声明、锁和冲突](replay-dependencies-2026-12-14/README.md) · [离线清单](replay-dependencies-2026-12-14/inventory.py) | #240 先解收藏墙锁并验路由；#241 先补后端锁，绿色 CI 仍是旧版本 |
| 处理审阅分支的 README 冲突 | [双版本试合](readme-conflict-2026-12-13.md) · [离线演示](readme-conflict-2026-12-13.md#离线演示对照) | 定位 22 处旧路径，核对模型、账号恢复和候选文档 |
| 验证升级时仍打开的计时页 | [七组混版回放](replay-197/README.md#升级时保留旧标签) | 旧页暂停、恢复或保存后，关页重开检查第二轮 ID |
| 验证公开游客入口 | [登录页与任务页重试](replay-197/README.md#公开入口与重试) · [桌面任务标题](replay-197/README.md#游客任务桌面布局) | 用完整构建检查第二次初始化，区分记录遗漏与布局问题 |
| 接手游客迁移与窄屏适配 | [第九、十段](review-guest-mobile-2026-12-13.md) · [167 条路径](review-guest-mobile-2026-12-13.csv) | 对照[新旧版本导入](review-guest-mobile-2026-12-13.md#游客跨版本回放)和[八种宽度](review-guest-mobile-2026-12-13.md#窄屏对照) |
| 接手专注、退款和人工券 | [第六至八段](review-followup-2026-12-13.md) · [174 条路径](review-followup-2026-12-13.csv) | 查看[游客复测](review-followup-2026-12-13.md#第八段复测)与[退款迁移](review-followup-2026-12-13.md#迁移与恢复) |
| 接手前五段 | [五段接入顺序](review-2026-12-13.md) · [378 条路径](review-paths-2026-12-13.csv) | 复核付款凭证、邮箱注册与[钱包迁移回退](review-2026-12-13.md#钱包迁移回退边界) |
| 核对累计修复 | [#236 接入前检查](recovery-2026-12-12.md) · [265 个文件](recovery-paths-2026-12-12.csv) | 筛选同名路径与冲突，复查三条迁移和候选修复 |
| 重放故障 | [订单、登录和学习记录](regression-2026-12-12.md) | 运行 [#234 旧券升级与下单](replay-234/README.md)和 [#197 游客计时与导入](replay-197/README.md) |
| 接手引导与梦校 | [七版引导与档案回放](replay-196/profile.md) | 核对 #172 实际合入内容、日期初始化顺序和梦校目录恢复 |
| 接手手工录分 | [五版录分与分页回放](replay-196/README.md) | 先核对游标接口和旧奖励，再接入套卷、二刷页面 |
| 验证旧房主转让 | [旧库升级和双方回读](replay-236/room-transfer.md) · [共享说明](../room-sharing-2026-10-29.md) | 区分房主角色、共享同意和实际可见成员 |
| 复测 #236 新发现 | [两组隔离用例](replay-236/README.md) | 区分启动与[站内刷新](replay-236/README.md#站内刷新)，核对[AI 旧轮遗漏](replay-236/README.md#ai-历史扫描)和实际派发 |
| 排查错题同步 | [旧基线、主线与 #236 代码对照](../history/learning-sync.md) | 从[日期转换和入队](../history/learning-sync.md#旧错题转换和上传)查到[双设备冲突](../history/learning-sync.md#服务端冲突和恢复)，按[两版命令](../history/learning-sync.md#复测命令)验证 |
| 接手 #237 收藏墙 | [跨日复测](replay-237/README.md) · [名片冲突](verify-inventory.md#成就收藏墙增量) · [锁文件变化](dependency-audit-2026-12-13.md#收藏墙的依赖变化) | 与 #236 组合后，连续天数与明细可能不一致 |
| 接手 #238 全站布局 | [堆叠边界与冲突矩阵](replay-238/README.md) · [依赖沿用](dependency-audit-2026-12-13.md#238-沿用收藏墙锁文件) | 已包含 #237；布局增量只看后续两个提交，先解 #236 的 12 条冲突 |
| 接入 AI 长消息 | [两份合同和五版对照](replay-ai/README.md) · [复测命令](replay-ai/README.md#复测命令) | 核对页面、模型目录、报价和运行上限，验证超限草稿与同键重试 |
| 处理多人留下的代码 | [全站改版与 AI 集成检查](integration-2026-12-12.md) | 先做[多分支迁移检查](recovery-2026-12-12.md#一次检查多条迁移线)，再复现 [#230 日志测试](integration-2026-12-12.md#230-日志测试顺序) |
| 找回旧成果 | [分支和 PR 总览](inventory-2026-12-12.md) · [34 个待复核分支](review-2026-12-12.md) | 从固定提交找历史代码、设计和验收资料 |

## 2026-12-12 快照怎么查

[分支清单](branches-2026-12-12.csv)记录本整理分支创建前的 **204 个分支**。后续新增整理分支 #235 和累计修复 #236，详见[本次增量](recovery-2026-12-12.md#本次增量)。历史清单固定到当时的主线，接手前刷新实际状态。

[PR 逐文件清单](pr-paths-2026-12-12.csv)覆盖当时全部 **27 个开放 PR**，共 713 行，去重后 430 个路径。按原路径或 PR 号筛选。一行代表一个 PR 中的一条变动路径。相同路径可能出现在不同的候选中。

| 字段 | 含义 |
| --- | --- |
| `pr`、`path`、`change` | PR 编号、当时路径和 GitHub 报告的变更类别。用 PR 编号在分支清单中找到完整提交号与目标分支 |
| `vs_main` | `match` 同内容或双方均已删除，共 182 行。 `diff` 同路径不同内容，共 348 行。 `missing` 主线缺位，共 183 行 |
| `pr_blob`、`main_blob` | 两侧文件的 Git 对象号。该侧无文件时留空。删除项按结果树核对 |
| `path_after_organization` | 本次改了归档位置的运营手册，指出整合时应使用的目标路径。空值表示没有这项映射 |
| `merge_230`、`conflict_blocks` | 仅 #230 记录试合结果。对双方都修改的存量文件记录冲突块数，0 表示能自动合并。其他情况留空 |

例如，查 `web/src/views/AiView.vue` 可同时对照 #230、#231 和 #232 的版本。查旧版截图与运行证据可直接使用 [Unbound 场景索引](../history/unbound.md)。数据用于回溯，文件内容相同不保证功能通过验收。
