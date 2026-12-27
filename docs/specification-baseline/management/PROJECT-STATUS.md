# 研时研发状态

[当前任务](NEXT-TASK.md) · [授权](AUTHORIZATION-LEDGER.json) · [产品规则](../../product/rules.md) · [交付矩阵](DELIVERY-CROSSWALK.md) · [验收定位](../../development/release-evidence.tsv) · [发布准备](../../development/release-phase-one.md)

**#244 尚未放行。** 接手基准 `4fbed552df086b4652442a9057bb7e6bd539ef80`，main `89aee4c75d0fcfc61aec987359e27d28b3112d67`，领先 67、落后 0，差异 1183 文件。最新头以 PR 实时回读为准。前端已解冻，原 103 张卡沿用编号，只有 RELEASE-CHECK-20261226 持有写入权。旧四人派工、冻结及各阶段测试数仅供追溯。

## 当前实施与未验范围

实施至 141ea49e09f9a27bb0d104ef0edcaf14776dccd6。AI 对话分支、长文本整轮计价、超时释放、异端来源删除与备份恢复已定向核验，未放行。先核 #244 最新候选和 CI，再核旧端续期与共享、身份和权益、L1–L8 跨日换机、历史分支剩余差异、实机和独立审查。 详见[定向复验](../../development/backend-readiness.md)。下文保留此前快照。

### 此前状态

实施截止 `dd540181d7a46498635083b759b33b4245077e3e`。SOC-D05、后台会员调整幂等、六组前端缺陷子场景及只读发布核对已做隔离或自动化验证，未放行。见[修前与修后证据](../../development/backend-readiness.md)和[上线核对方法](../../development/release-phase-one.md)。交接头另查 PR，只有同一候选的作业可作为该版本证据。先回读 #244 候选及 Actions。重现跨房位置、旧标签与撤权并发和续期跨标签丢包和旧客户端无键重发，再核主站会话、附件、支付对账、恢复与 L1–L8。

原 33 组仍按各自限定条件判断。A19、20、21、26、28、31 有新子场景证据，A30 等待品牌口径，A17 缺实机，A25 缺独审，九组外部依赖仍在。无旧审计工作簿时按原编号、源码和当前证据恢复，不能用新建工作项替代历史 80 包或声称逐行为审完全部分支。

### 历史分支复核

#236 的刷新限流、错题迁移与订单历史导航已有对应回归，五个文件本地 24 项通过。#231 的指定回答分支在当前主应用缺创建路径，AI-D07 仍需按现有钱包、上下文及删除规则移植。#232 两条历史测试在生成前因缺少目录长度字段和生成超时配置而终止，当前不据此判定扣款异常，也未批准沿用旧额度。补丁详情见[最新回归](../../development/backend-readiness.md)。

## 接手差异与串行顺序

|范围|核实结果与处理|
|---|---|
|分支与重复成果|222 个分支中 144 个头已在候选历史中，另 78 个需按行为核对。35 个开放 PR。#206–228、230、237、238 的布局、计时、排期、公告与个人中心和现有模块有重叠。#231、232、236 的 AI、登录、同步和交易需比对新接口。#233、235 为文档，#240、242、243 为依赖。未按文件差异推定功能缺失，未批量合并。|
|P0 共享与权限|SOC-D05 优先于 10 月整房共享，包括旧测试的入房前可见。覆盖字段、历史、隐私、撤权、图片、排行榜及缓存。主站管理员与隔离 R1 分开。T19、23、41、48 仍需合同复核，#27 待独审。#18 为归档，#19–21 仅研究。|
|P0 资金与数据|#234 旧券、#199 转让均有回归，继续核对存量兼容。查支付、退款、赠额、重复履约、跨账号、附件及回退。不得批量修历史数据。会员权益和定价不据旧界面调整。|
|P0 发布|SQLite 与 PostgreSQL 分库验证，旧回执及转让记录限制降级。阿里云手册与 main 的 Azure 成功后自动镜像发布并存，目标待负责人决定。100 账号与 2 核 2G 不能证明并发能力。历史 42 项仅 12 个明确编号及 03 旁证，未知不补写。|
|P1 学习与跨端|#196、197 已有回归，逐行为核对。L1–8 同账号串联。ExamPlanView 本地 weeklyPlan、addWeeklyPlan 与 v3 计划确认分离，复习、模考会话与分析仍需逐入口联调。统计和分制必须按同源数据比对。|
|P1 界面与运营|A19、20、21、26、28、30、31 可进入复现。品牌与启动时长冲突待定，先保留已批准视觉。核对 AI 旧 40920、平台文本路径、额度和默认关闭渠道，排查运营、客服及通知重试。|
|证据边界|229 项归属 33 组。15 组仅原范围通过，7 失败、9 外部阻塞、A17 缺实机、A25 缺独审。历史 1773 行中 1703 行未对账，旧路径按 release-paths.tsv 查找。555 原子含 114 不变量。实现、测试、独审和发布分开登记。|

## 历史项目状态 C2

2026-12-09 装修与运营扩展：已新增网站装修版本（草稿/预览/发布/历史归档/回滚）、SSE 实时公告与消息、定向公告、帮助中心、运营驾驶舱和用户分群；同日新增微信支付 API v3 / 支付宝 RSA2 适配器（下单签名、回调验签解密、查单），真实扣费总开关默认关闭；新增营销折扣券在人工/在线订单的抵扣、锁定、取消释放与履约核销；新增客服工单图片附件（`attachment_keys` 建单与双方回复、归属校验、用户与后台鉴权展示、客服回图对提交者可见、纳入回收引用）；新增客服满意度评价（结束工单一次性 1–5 星、重开清空、驾驶舱平均分/评价人数/低分数）；新增客服工单分配（未分配/我的筛选、回复自动认领、手动改派与解除）；新增帮助文章反馈处置（待处理/已处理/已忽略筛选、备注处置、用户修改后重开、统计与驾驶舱待办、评语/文章/用户搜索与分页）；新增客服首次响应与解决时长（公开回复计时、内部备注不计入、驾驶舱均值与未响应数）；新增折扣券锁超时释放（访问时原子恢复 active）和用户端折扣券正确展示；新增 QQ 邮箱验证码/密码/QQ 邮箱注册公开登录策略，第三方与手机号渠道保留但默认关闭；真实微信/支付宝退款申请、查询与异步同步已接入后台；当前后端全量 `541 passed, 1 skipped`，前端分片全量 `754 passed, 1 skipped`，生产构建通过。2026-12-08 扩展范围：已落地会员/Token 订单、沙箱支付履约、退款与财务流水、客服工单，以及默认人工交易模式、运营联系方式、人工订单待联系→待付款→待审核→确认收款→履约→退款闭环、动态会员套餐字段、后台运营指标，和营销活动规则、定向资格、幂等奖励、优惠券与业务事件统计；真实微信/支付宝仍因商户凭证关闭。验证基线为后端全量 `500 passed, 1 skipped`、前端分片全量 `745 passed, 1 skipped`、生产构建通过，并完成本地 Chromium 人工购买→待付款→凭证→管理员确认→履约→客服联系方式闭环，以及活动发布→用户领取→后台统计闭环。运行说明见 [commerce-support-operation.md](../../operations/commerce-support-operation.md)、[manual-commerce-operation.md](../../operations/manual-commerce-operation.md) 与 [marketing-operation.md](../../operations/marketing-operation.md)。

2026-12-08 全项目对账见 [RECONCILIATION-2026-12-08.md](RECONCILIATION-2026-12-08.md)：1,773 行矩阵仅 70 行完成台账对账，555 项 F5 与 114 项不变量仍为候选 `not_run`；本轮修复游客计时双标签重叠并完成本地、空库与生产只读核验。

## 单执行者接手 · 2026-12-07

检出 main `591ad256a69d0e30e276ba58f1b125934fd6bc49`，工作树干净。历史角色停止项目写入的指令已登记，外部会话实际状态待核实。保留旧分支、草稿和记录。当前状态见[中央队列](FOUR-CODEX-QUEUE.json)和[交接台账](HANDOFF-REGISTER.json)。

- #32 仍是草稿，候选 `70a64119dbf37a047831b2db5c02a12313c6acc6` 的身份专项保留 73 项通过与独立制品回读。按最后交接基于最新 main 建立替代候选，完整的 48 项正式验收仍须逐条核对。[身份证据和接手要求](https://github.com/2667598938/yanshi/pull/32#issuecomment-7471888420)
- main 常规 CI 通过。镜像发布运行的部署作业跳过。生产首页返回 HTTP 200，运行 SHA、digest 和备份恢复状态待核。[主线 CI](https://github.com/2667598938/yanshi/actions/runs/47841304307) · [镜像运行](https://github.com/2667598938/yanshi/actions/runs/47843033172)

最新候选、运行证据及恢复入口见[串行检查点](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/evidence/serial-handoff-20261207/README.md)。身份 #145、矩阵 #146、解散修复 #147 均保留待审草稿。

- 热力图科目筛选 #168 已推送 `4ec0e4cf0b5b40915cf464be3ce0999838532027`。日期内的专注合计、次数、明细及空态共用热力图的科目范围。定向 9 通过、全量 692 通过、1 跳过，构建通过。与 #167 的一处重叠已在隔离组合树验证，定向 9 通过。#130 的发布变量复查仍为 HTTP 403。[统计续作](https://github.com/2667598938/yanshi/pull/168) · [房间集成](https://github.com/2667598938/yanshi/pull/130)
- 统计 CSV #169 已推送 `7cf46c3c44813b41027bfe62657b9a5f1b305a20`。导出识别前导控制字符及空白后的半角、全角公式前缀，并保留文本内容与列结构。定向 11 通过、全量 700 通过、1 跳过，构建和真实 Chromium 下载检查通过。与 #167、#168 的隔离组合树定向 19 通过。[CSV 续作](https://github.com/2667598938/yanshi/pull/169)
- 历史录分页 #166 已推送断线恢复整改 `0381e5cb59174fc815f26d2dd4e9c535c0906504`，套卷及二刷明确提示读取失败并支持重试。定向 15 通过，前端全量 697 通过、1 跳过，构建通过。待当前候选 CI、独立复审及父 #165 集成。[验证及接力](https://github.com/2667598938/yanshi/pull/166#issuecomment-7499461453)
- 热力图日期详情 #167 保留「未分类」及归档科目，候选 `868cab3ab4351d995baa86da483bf4595a51131d`。定向 9 通过，全量 692 通过、1 跳过，真实 Chromium 两种视口及构建通过。专注原任务 #124 已合入 main，隔离身份负例 #125 已合入身份集成分支并由 #145 继承。[统计候选](https://github.com/2667598938/yanshi/pull/167) · [专注集成](https://github.com/2667598938/yanshi/pull/124#issuecomment-7468461220) · [身份集成](https://github.com/2667598938/yanshi/pull/125#issuecomment-7468395388)
- 全项目对账 #146 修正 55 行代码父提交。验证覆盖 1,773 个需求编号以及 F5 的 555 个用例和 114 个不变量的结构。逐域运行验收以各候选的证据为准。[矩阵验证](https://github.com/2667598938/yanshi/pull/146#issuecomment-7499546615)
- 游客专注 #160 的双标签重叠缺陷已由 `31456788` + `f7665155` 修复：`start()` 在 Web Locks 原子互斥下复查持久化快照，第二个标签返回“另一个标签页正在计时”，超过单颗上限的崩溃残留会被清理。真实 Chromium 双标签复验仅 1 次开始、1 条 `guest_local` 记录、`outbox=0`。[复验证据](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/evidence/20261208-guest-timer-two-tabs/README.md)。本地全栈浏览器冒烟（代码提交 `31456788`）通过：管理员 `/login` → `/admin` 渲染管理概览；独立游客上下文在 `/guest/tasks` 新建任务并刷新后仍存在。[冒烟证据](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/evidence/20261208-local-browser-smoke/README.md)。空库 HTTP 全链路冒烟 18 项通过、0 失败；AI 对话因“平台模型计量与结算尚未启用”按外部阻断跳过，不计通过。[API 冒烟](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/evidence/20261208-api-e2e/README.md)。生产发布候选 #164 的容器冒烟通过。公开生产 `/health/ready` 返回 ready、`/api/v1/ping` 返回 0.3.0，但 `/health/version` 404、`/version.json` 返回 HTML，生产镜像早于当前 main；`DEPLOY_ENABLED` 未配置且仓库 secrets/variables 均为 0，生产 SHA、镜像 digest 及恢复条件待核。[生产核验](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/evidence/20261208-production-check/README.md)。[容器 CI](https://github.com/2667598938/yanshi/actions/runs/47881009907)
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
