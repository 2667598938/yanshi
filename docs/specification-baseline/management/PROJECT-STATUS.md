# 历史记录 · C2

> [STATUS.md](STATUS.md) 是唯一当前状态入口。以下保留各日期的原始核对结果。

## 2026-12-29 独立复核 #352 的提交、CI、分支保护与业务风险

[草稿 #353](https://github.com/2667598938/yanshi/pull/353) · [证据](../evidence/20261229-review-352/README.md)

两名未参与实现的 Codex 审查者复核 #352，结论 fail。dev 未启用保护，main 最低批准数为 0，均未设置必需状态检查。保持 #352 草稿，隔离修复账号与数据库错配、凭证和运营素材误删、未同步副本丢失，复审新提交。另跟踪 #196 及发布路径风险。

## 2026-12-29 图片依赖安全与全量 CI

[修复 #351](https://github.com/2667598938/yanshi/pull/351) 接续 #350，移除 Pillow 及临时回补，增加格式和隔离环境回归检查。[集成草稿 #352](https://github.com/2667598938/yanshi/pull/352) 的固定候选 `a24381459273f4b0c636585dd8cb3ae989cb96be` 已通过完整 CI、PostgreSQL 迁移和 R1 身份验收。锁文件审计覆盖 85 个应用依赖、含 CI 工具共 90 项，0 项跳过、0 个已知漏洞。[同提交证据](../evidence/20261229-image-codecs-ci/README.md)保留各作业和补跑结果。[#343](https://github.com/2667598938/yanshi/issues/343) 仍待独立审核和保护规则核实。未合并或部署。

## 2026-12-29 旧版同步队列的本机版本核对

[草稿 #350](https://github.com/2667598938/yanshi/pull/350) 隔离同编号的分歧副本，其他记录可以继续同步。未同步任务可在「数据与关于」核对选择，云端冲突仍需另行确认。[开发复验](../evidence/20261229-sync-divergent-copies/README.md)记录双库浏览器验证和适用边界。独立审核、同提交集成 CI 及 [#343](https://github.com/2667598938/yanshi/issues/343) 仍待完成。

## 2026-12-29 备份与清理的账号边界

[草稿 #349](https://github.com/2667598938/yanshi/pull/349) 将备份、恢复及清空操作绑定到原账号与原本地库。接手时复验账号切换与同步边界 83 项通过，交接记录由 #350 补记。

## 2026-12-29 换号撤销旧弹窗与计时裁决

[草稿 #348](https://github.com/2667598938/yanshi/pull/348) 切换会话时取消旧弹窗，绑定计时裁决与原始选择，屏蔽迟到轮询。 [开发复验](../evidence/20261229-confirm-account/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 计时校验与排除时长

[草稿 #347](https://github.com/2667598938/yanshi/pull/347) 限制旧校验结果的作用范围，统计提示使用冲突前秒数。 [开发复验](../evidence/20261229-session-rejection/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 固定集成候选与合并检查结果

[草稿 #346](https://github.com/2667598938/yanshi/pull/346) [工单 #343](https://github.com/2667598938/yanshi/issues/343) 对应的 [#345](https://github.com/2667598938/yanshi/pull/345) 固定 #344 交接提交。CI 未通过，后端依赖审计阻塞，独立审计待办。未合并或发布。 [验收记录](../evidence/20261229-ci-gate-343/README.md)与[工作流明细](../evidence/20261229-ci-gate-343/checks.json)。

## 2026-12-29 恢复旧版首次同步留下的重复记录

[草稿 #344](https://github.com/2667598938/yanshi/pull/344) 将旧版首次登录遗留的相同副本合并。若原操作只包含一个副本则原样重放，只有重复编号使命令无法提交时才重建。保留新编辑和删除，不一致的记录留待核对。 [开发复验](../evidence/20261229-sync-legacy-duplicates/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 跨窗口刷新冲突与首次同步原子入队

[草稿 #342](https://github.com/2667598938/yanshi/pull/342) 收发学习记录时核对当前库中的冲突状态。旧窗口不会因过期弹窗漏掉新版本。首次登录并发初始化时，待发列表和完成标记共同提交，失败可以重试。 [开发复验](../evidence/20261229-sync-conflict-refresh/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 避免并发上传阻塞前一个请求的提交

[草稿 #341](https://github.com/2667598938/yanshi/pull/341) 上传流程交给 FastAPI 工作线程执行，等待限流写锁的请求不会卡住前一次提交。保留限流、容量校验、权限检查和崩溃恢复。 [开发复验](../evidence/20261229-upload-commit-progress/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 校验云端学习记录并隔离本机草稿键

[草稿 #340](https://github.com/2667598938/yanshi/pull/340) 只有显式空值才表示删除。遇到数据残缺、编号错配或分页无法继续时，保留上次成功拉取的位置。学习同步仅能在本地键值表中操作个人资料和学习偏好。 [开发复验](../evidence/20261229-sync-pull-integrity/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 多窗口学习同步批次与回执保护

[草稿 #339](https://github.com/2667598938/yanshi/pull/339) 多个窗口同时重连时共用同一份命令。旧请求的成功或失败回执不能清除后续批次，回执中的记录必须逐项匹配。待补传图片不再阻塞后面的普通任务。 [开发复验](../evidence/20261229-sync-batch-ownership/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 保护未发送的 AI 草稿与附件

[草稿 #338](https://github.com/2667598938/yanshi/pull/338) 转入错题或院校资料前先确认是否替换，若其他窗口已经修改则保留最新稿。当前窗口的文字不再搭配其他草稿的图片和文档。 [开发复验](../evidence/20261229-ai-draft-transfer/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 错题详情、选图和草稿的会话隔离

[草稿 #337](https://github.com/2667598938/yanshi/pull/337) 在切换账号时关闭旧详情、清除选图和筛选，并拦截旧回执的错误跳转。 [开发复验](../evidence/20261229-mistake-book-session/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 错题删除与跨窗口复习保护

[草稿 #336](https://github.com/2667598938/yanshi/pull/336) 保护另一窗口刚保存的题文、题图和复习进度，避免改写待裁决冲突及已经排队的删除。 [开发复验](../evidence/20261229-mistake-delete-guard/README.md)通过，仍待独立审查与集成 CI。

## 2026-12-29 附件清理重试

[草稿 #335](https://github.com/2667598938/yanshi/pull/335) 接续 #328。云存储客户端创建、删除或关闭失败时，保留该对象的重试登记，继续处理同批其他文件。SQLite 与 PostgreSQL 各通过 20 项[附件恢复与配额回归](../evidence/20261229-attachment-cleanup-retry/README.md)。七牛路径使用模拟客户端，实际服务和独立复验仍待核对。

## 2026-12-29 多窗口错因回执

[台账草稿 #333](https://github.com/2667598938/yanshi/pull/333) 已记录至 #332 的候选和证据。[草稿 #334](https://github.com/2667598938/yanshi/pull/334) 接续 #322，修复另一窗口已删除的错因被旧回执写回、同编号的新错因被旧回执误删的问题。错因专项 17 项通过，Chromium 在 SQLite 和 PostgreSQL 上均完成[多窗口与离线复验](../evidence/20261229-reasons-receipt-order/README.md)。仍待独立复核、集成 CI 和真机验收。

## 2026-12-29 自习室、错题与复习进展

截至 [#332](https://github.com/2667598938/yanshi/pull/332)，已逐一核对 #314 后 14 个草稿的父分支、代码提交、草稿最新提交及复验记录。对应的 PR 均未合并，未见独立审查通过或项目集成 CI 通过的记录。下表仅列各候选的开发自测，跨批次数量有重合。

| 流程 | 复验记录 | 尚待验证 |
|---|---|---|
| 房间换号、到期及撤权 | [#315 换号](../evidence/20261229-room-session-switch/README.md)、[#316 到期](../evidence/20261229-room-sharing-expiry/README.md)、[#317 多端撤权](../evidence/20261229-room-sharing-revoke/README.md)、[#318 断网与回执丢失](../evidence/20261229-room-network-recovery/README.md) | 真机休眠、弱网和多设备 |
| 错题图文与离线草稿 | [#320 新建和编辑图片](../evidence/20261229-mistake-photo-entry/README.md)、[#323 离线重开](../evidence/20261229-mistake-local-drafts/README.md)、[#327 放大和识别稿校对](../evidence/20261229-mistake-image-proofread/README.md) | 真实剪贴板、拍照、系统强杀及实际识别 |
| 自定义错因 | [#321 缓存与改名](../evidence/20261229-mistake-reasons/README.md)、[#325 并发修改](../evidence/20261229-reasons-concurrency/README.md) | #322 双窗口、并发越限独立复验 |
| 复习与到期 | [#324 八轮排期](../evidence/20261229-review-clock/README.md)、[#329 筛选](../evidence/20261229-review-today/README.md)、[#332 跨端时区](../evidence/20261229-review-study-day/README.md) | #331 现行规则独立复验，档案时区参数另定 |
| 附件重试与配额 | [#326 回执丢失](../evidence/20261229-mistake-upload-receipts/README.md)、[#330 写入中断](../evidence/20261229-attachment-recovery/README.md) | #328 实际存储服务与独立复验 |

[中央队列](FOUR-CODEX-QUEUE.json)与[交接台账](HANDOFF-REGISTER.json)均记录代码提交 `code_candidate_sha` 和包含证据的草稿最新提交 `candidate_sha`。当时的自测以各草稿的证据为准。下方为较早的检查点。

## 2026-12-29 研时交付检查点

本次核对的 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。以下工作沿 [#300](https://github.com/2667598938/yanshi/pull/300) 的草稿分支继续，尚待独立审查、集成和发布验证。

| 用户流程 | 当前可核验结果 | 仍需核验 |
|---|---|---|
| 结算、用券和支付异常 | [#301](../evidence/20261229-payment-exceptions/README.md) 将重复到账和关单后迟到支付纳入人工复核，同一笔回放不重复履约 | 保持真实扣费关闭，商户联调和资金操作不在本轮范围内 |
| 任务与专注 | [#302](../evidence/20261229-learning-sync/README.md) 验证任务双向同步、冲突两种选择与刷新。[专注联调](../evidence/20261229-mistake-uploads/README.md) 验证任务关联、暂停与计时入账 | 真机锁屏、弱网与跨设备长时间运行 |
| 休息与学习统计 | [两轮专注与日历](../evidence/20261229-focus-cycle/README.md) 验证按分钟设置、休息后手动开始、断网刷新、四种周期汇总、热力图及任务完成撤销 | 跨日计时归属、独立审计与真机系统通知 |
| 错题与备份 | [恢复与补传](../evidence/20261229-mistake-uploads/README.md) 验证断网恢复、删题后重新合并、两组图片和另一会话回读 | 现行编辑页按文字收录。旧清单中的新建选图步骤不能据此计为通过 |
| 错题隐私 | [三图与权限核验](../evidence/20261229-mistake-privacy/README.md) 覆盖同房账号的全量、增量、原图访问限制，以及本人跨端读取、离线恢复和旧缓存清理 | 未开放按对象和版本主动分享，私有云存储与物理设备另验 |
| 换号、自习室和动态 | [双账号验证](../evidence/20261229-mistake-uploads/README.md) 覆盖待同步任务隔离、私密房移出和换码、离线发帖成功后响应丢失 | 真实弱网、用户多设备切换 |
| 一起学位置与撤权 | [房间核验](../evidence/20261229-room-privacy/README.md) 覆盖显式进入与离开、跨页保持计时、按房间查询状态、隐私开关、被移出后清理及旧心跳 | 计时归属、多设备接管和真实媒体另验 |
| 房间授权与在线人数 | [#309](../evidence/20261229-room-sharing-scopes/README.md) 拆分逐房授权并验证 106 条成员迁移往返。[#310](../evidence/20261229-room-position/README.md) 验证成员卡、房间列表和管理概览只显示当前有权查看的位置 | 真机弱网和独立审计 |
| 跨设备共学 | [#311](../evidence/20261229-room-takeover/README.md) 验证主动接管、过期心跳、复制标签页、刷新恢复及排行区间 | 真机锁屏和长时弱网、计时跨端同步另验 |
| 房间真实迁移回归 | [#312](../evidence/20261229-room-postgres-runtime/README.md) 在 PostgreSQL 17.12 上验证 69 项接口、106 条成员往返和三会话 Chromium 断线、重连与接管 | 真实系统休眠、音视频和独立审计另验 |
| 跨房间专注排行 | [#313](../evidence/20261229-room-focus-bounds/README.md) 统一按账号和专注编号限制有效时长，排除重复样本和历史重叠 | 缺少分段记录时无法还原每次暂停的起止，真机补报另验 |
| 退出登录与共学 | [#314](../evidence/20261229-room-session-end/README.md) 清除本次登录的共学位置，阻止迟到心跳和旧页面登出干扰新登录。Chromium 旁观者在退出响应后 3.50 秒看到离线 | 网络中断仍靠心跳超时，真机和独立审计另验 |
| 帖子编辑与删除 | [冲突回归](../evidence/20261229-community-conflicts/README.md) 覆盖采用云端、修改后重试、离线删除后另存以及迟到的列表 | 收藏真机同步 |
| 离线打开与恢复 | [本地恢复演练](../evidence/20261229-offline-recovery/README.md) 验证 HTTPS 断网关页重开、备份校验、恢复至新目录及独立端口登录 | 物理设备通知、正式存储和生产发布 |

按[统一验收清单](../../acceptance-checklist.md)继续核对任务、计时、排行和历史范围的独立授权。历史共享步骤与 SOC-D05 不一致时按批准的最小共享范围处理。AI 供应商、邮件、物理设备、生产环境和独立审计单列。每次先用已有流程复现，再修复确有影响的缺口。

后端按测试编号核对 1,012 项全部通过。首次执行中断前 865 项通过，继续运行其余 143 项和 4 项专用 PostgreSQL 测试，未重复计数。详见[回归范围](../evidence/20261229-community-conflicts/README.md)。

前端在 [#304](https://github.com/2667598938/yanshi/pull/304) 对应的隔离副本中运行，Node 5 项通过，Vitest 935 项通过。默认跳过的 AI 管理浏览器用例在本地模拟网关上单独通过。随后离线恢复专项 29 项通过。在 [#307](https://github.com/2667598938/yanshi/pull/307) 的隔离副本中，Node 5 项、Vitest 948 项通过，默认跳过 AI 管理浏览器用例 1 项。各批次有重合。

在 SYNC-01 交付点，[需求矩阵](DELIVERY-CROSSWALK.tsv) 共有 1,773 行，1,683 行的验证状态仍为 `unreconciled`。这个数字代表待核对的证据量，不能据此估算功能完成率。当前候选、依赖和下一步见[中央队列](FOUR-CODEX-QUEUE.json)和[交接台账](HANDOFF-REGISTER.json)。

## 历史进度

2026-12-09 装修与运营扩展：已新增网站装修版本（草稿/预览/发布/历史归档/回滚）、SSE 实时公告与消息、定向公告、帮助中心、运营驾驶舱和用户分群；同日新增微信支付 API v3 / 支付宝 RSA2 适配器（下单签名、回调验签解密、查单），真实扣费总开关默认关闭；新增营销折扣券在人工/在线订单的抵扣、锁定、取消释放与履约核销；新增客服工单图片附件（`attachment_keys` 建单与双方回复、归属校验、用户与后台鉴权展示、客服回图对提交者可见、纳入回收引用）；新增客服满意度评价（结束工单一次性 1–5 星、重开清空、驾驶舱平均分/评价人数/低分数）；新增客服工单分配（未分配/我的筛选、回复自动认领、手动改派与解除）；新增帮助文章反馈处置（待处理/已处理/已忽略筛选、备注处置、用户修改后重开、统计与驾驶舱待办、评语/文章/用户搜索与分页）；新增客服首次响应与解决时长（公开回复计时、内部备注不计入、驾驶舱均值与未响应数）；新增折扣券锁超时释放（访问时原子恢复 active）和用户端折扣券正确展示；新增 QQ 邮箱验证码/密码/QQ 邮箱注册公开登录策略，第三方与手机号渠道保留但默认关闭；真实微信/支付宝退款申请、查询与异步同步已接入后台；当前后端全量 `541 passed, 1 skipped`，前端分片全量 `754 passed, 1 skipped`，生产构建通过。2026-12-08 扩展范围：已落地会员/Token 订单、沙箱支付履约、退款与财务流水、客服工单，以及默认人工交易模式、运营联系方式、人工订单待联系→待付款→待审核→确认收款→履约→退款闭环、动态会员套餐字段、后台运营指标，和营销活动规则、定向资格、幂等奖励、优惠券与业务事件统计；真实微信/支付宝仍因商户凭证关闭。验证基线为后端全量 `500 passed, 1 skipped`、前端分片全量 `745 passed, 1 skipped`、生产构建通过，并完成本地 Chromium 人工购买→待付款→凭证→管理员确认→履约→客服联系方式闭环，以及活动发布→用户领取→后台统计闭环。运行说明见 [commerce-support-operation.md](../../commerce-support-operation.md)、[manual-commerce-operation.md](../../manual-commerce-operation.md) 与 [marketing-operation.md](../../marketing-operation.md)。

2026-12-08 全项目对账见 [RECONCILIATION-2026-12-08.md](RECONCILIATION-2026-12-08.md)：1,773 行矩阵仅 70 行完成台账对账，555 项 F5 与 114 项不变量仍为候选 `not_run`；本轮修复游客计时双标签重叠并完成本地、空库与生产只读核验。

## 单执行者接手 · 2026-12-07

检出 main `591ad256a69d0e30e276ba58f1b125934fd6bc49`，工作树干净。历史角色停止项目写入的指令已登记，外部会话实际状态待核实。保留旧分支、草稿和记录。当前状态见[中央队列](FOUR-CODEX-QUEUE.json)和[交接台账](HANDOFF-REGISTER.json)。

- #32 仍是草稿，候选 `70a64119dbf37a047831b2db5c02a12313c6acc6` 的身份专项保留 73 项通过与独立制品回读。按最后交接基于最新 main 建立替代候选，完整的 48 项正式验收仍须逐条核对。[身份证据和接手要求](https://github.com/2667598938/yanshi/pull/32#issuecomment-7471888420)
- main 常规 CI 通过。镜像发布运行的部署作业跳过。生产首页返回 HTTP 200，运行 SHA、digest 和备份恢复状态待核。[主线 CI](https://github.com/2667598938/yanshi/actions/runs/47841304307) · [镜像运行](https://github.com/2667598938/yanshi/actions/runs/47843033172)

最新候选、运行证据及恢复入口见[串行检查点](../evidence/serial-handoff-20261207/README.md)。身份 #145、矩阵 #146、解散修复 #147 均保留待审草稿。

- 热力图科目筛选 #168 已推送 `4ec0e4cf0b5b40915cf464be3ce0999838532027`。日期内的专注合计、次数、明细及空态共用热力图的科目范围。定向 9 通过、全量 692 通过、1 跳过，构建通过。与 #167 的一处重叠已在隔离组合树验证，定向 9 通过。#130 的发布变量复查仍为 HTTP 403。[统计续作](https://github.com/2667598938/yanshi/pull/168) · [房间集成](https://github.com/2667598938/yanshi/pull/130)
- 统计 CSV #169 已推送 `7cf46c3c44813b41027bfe62657b9a5f1b305a20`。导出识别前导控制字符及空白后的半角、全角公式前缀，并保留文本内容与列结构。定向 11 通过、全量 700 通过、1 跳过，构建和真实 Chromium 下载检查通过。与 #167、#168 的隔离组合树定向 19 通过。[CSV 续作](https://github.com/2667598938/yanshi/pull/169)
- 历史录分页 #166 已推送断线恢复整改 `0381e5cb59174fc815f26d2dd4e9c535c0906504`，套卷及二刷明确提示读取失败并支持重试。定向 15 通过，前端全量 697 通过、1 跳过，构建通过。待当前候选 CI、独立复审及父 #165 集成。[验证及接力](https://github.com/2667598938/yanshi/pull/166#issuecomment-7499461453)
- 热力图日期详情 #167 保留「未分类」及归档科目，候选 `868cab3ab4351d995baa86da483bf4595a51131d`。定向 9 通过，全量 692 通过、1 跳过，真实 Chromium 两种视口及构建通过。专注原任务 #124 已合入 main，隔离身份负例 #125 已合入身份集成分支并由 #145 继承。[统计候选](https://github.com/2667598938/yanshi/pull/167) · [专注集成](https://github.com/2667598938/yanshi/pull/124#issuecomment-7468461220) · [身份集成](https://github.com/2667598938/yanshi/pull/125#issuecomment-7468395388)
- 全项目对账 #146 修正 55 行代码父提交。验证覆盖 1,773 个需求编号以及 F5 的 555 个用例和 114 个不变量的结构。逐域运行验收以各候选的证据为准。[矩阵验证](https://github.com/2667598938/yanshi/pull/146#issuecomment-7499546615)
- 游客专注 #160 的双标签重叠缺陷已由 `31456788` + `f7665155` 修复：`start()` 在 Web Locks 原子互斥下复查持久化快照，第二个标签返回“另一个标签页正在计时”，超过单颗上限的崩溃残留会被清理。真实 Chromium 双标签复验仅 1 次开始、1 条 `guest_local` 记录、`outbox=0`。[复验证据](../evidence/20261208-guest-timer-two-tabs/README.md)。本地全栈浏览器冒烟（代码提交 `31456788`）通过：管理员 `/login` → `/admin` 渲染管理概览；独立游客上下文在 `/guest/tasks` 新建任务并刷新后仍存在。[冒烟证据](../evidence/20261208-local-browser-smoke/README.md)。空库 HTTP 全链路冒烟 18 项通过、0 失败；AI 对话因“平台模型计量与结算尚未启用”按外部阻断跳过，不计通过。[API 冒烟](../evidence/20261208-api-e2e/README.md)。生产发布候选 #164 的容器冒烟通过。公开生产 `/health/ready` 返回 ready、`/api/v1/ping` 返回 0.3.0，但 `/health/version` 404、`/version.json` 返回 HTML，生产镜像早于当前 main；`DEPLOY_ENABLED` 未配置且仓库 secrets/variables 均为 0，生产 SHA、镜像 digest 及恢复条件待核。[生产核验](../evidence/20261208-production-check/README.md)。[容器 CI](https://github.com/2667598938/yanshi/actions/runs/47881009907)
- AI 稳定性已继承 #134 的冻结候选及 #141 的组合提交，已按同候选独立意见与 Git 祖先关系回填中央队列。供应商语音、Brave、#29 正式安全与生产开放仍按各自门禁验收。[独立意见](https://github.com/2667598938/yanshi/pull/134#pullrequestreview-6219808916) · [组合 CI](https://github.com/2667598938/yanshi/actions/runs/47805187136)

## 当前交付状态 · 2026-12-07

取样 main 为 `5035e8b40bc64ec9c3a22fc9a595e9efd17fc935`。Owner 已按 AUTH-OWNER-FULL-20261206 授权已批准范围的实施、验收和集成。正式产品合同、技术闸门、独立审查及发布证据仍逐项核验。[授权台账](AUTHORIZATION-LEDGER.json) · [当前队列](FOUR-CODEX-QUEUE.json)

- **身份。** #32 草稿 `9b1a22c44ae7945ffda0fea3cc929d50e3125e22` 已集成正式入口验收设计，当前头专项 73 项已独立回读。Codex 2 接续环回代理预演。旧账号过渡、正式入口、Owner、钱包和部署仍按各自门槛。 [设计集成](https://github.com/2667598938/yanshi/pull/126#issuecomment-7468511171) · [专项归档](https://github.com/2667598938/yanshi/pull/32#issuecomment-7468545053) · [代理派工](https://github.com/2667598938/yanshi/pull/126#issuecomment-7468485002)
- **学习。** 任务行键盘编辑和专注结果确认原任务已合入。Codex 3 接续热力图当日下钻未分类。 [任务行](https://github.com/2667598938/yanshi/pull/121#issuecomment-7468350544) · [专注集成](https://github.com/2667598938/yanshi/pull/124#issuecomment-7468461220) · [热力图派工](https://github.com/2667598938/yanshi/pull/124#issuecomment-7468503874)
- **协作与 AI。** 房间失联状态修正已通过同 SHA 独立复审和 CI 并合入。房间留言成功回执及旧轮询竞态修复已合入。Codex 4、5 按可用时间支援。#29 发布仍待原 Business 的固定整改候选。 [房间集成](https://github.com/2667598938/yanshi/pull/86#issuecomment-7461749731) · [#29 整改](https://github.com/2667598938/yanshi/pull/29#issuecomment-7458548940) · [留言集成](https://github.com/2667598938/yanshi/pull/111#issuecomment-7467981704)
- **历史与后续研究。** HIST、R-B1/R-B2/R-02 以及原 A00/F0 技术闸门按现有记录跟踪。下列内容保留历史取样，当前授权和可访问验收以本节及关联证据为准。

## 历史检查点 · C2 管理归档

基线规范 948243aadca54c3da806b9d0b47eefaffd268d43；隔离证据 5a9aba64299a533b3f19aa3979a19fa79eac20d7。R1 原件 54/54 已回读 SHA-256；历史归档尚未完成。A1–A5 本地真实进度未知、48项运行验收无本轮可访问证据；不填写虚假百分比。B1/B2/R1-02 候选准备存在但后续研究待 HIST 闸门；均未获业务实施授权。

分别统计研究范围完成、决策批准、规范完备、远端原件核验、代码实现、运行验收、独立审计。分母未知则 null，不将已有原型或静态检查计为运行通过。研究进度与开发进度独立。每轮更新本文件及所有受影响任务、Issue、索引和交接记录。

已新增下一任务领取合同；本次历史 ZIP 追加三件，待固定提交 SHA-256 回读，仍有 F4-04 原件、独立文件及隔离台账待处置。A 实施状态未变。

## 最新补充：R-HIST 第二轮
R-HIST 第二轮：历史49 ZIP中45条已有固定远端SHA-256回读记录（38此前、7本轮）；F4-04原ZIP待远端归档、3条隔离待处置。96独立文件：77同摘要父ZIP成员、2固定远端Git blob匹配、17待处置；并非96条独立远端SHA-256验证。HIST仍open，R-B1/B2/R-02研究阻断。
Owner已批准本轮文档、证据及管理入口更新；原始报告、交接、审计、候选索引、7项回读证据、摘要清单已原样回读；原研究ZIP及disposition.json尚未入库。A1–A5真实本地进度仍未知，V-A1–A5 awaiting_evidence；无新增业务实施授权。F0/A00及B实施闸门保持。
