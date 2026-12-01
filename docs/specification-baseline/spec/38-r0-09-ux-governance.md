# R0-09 用户端、Owner与验收
状态：R0-09产品原则 Approved；派生工程细则 Proposed；Yanshi（研时）。全部not_run；依36、37及BILL-D01。
## 十类用户工作区
| ID | 页面 | 交互 |
|---|---|---|
| STAT-U01 | 今日摘要 | 实际、目标差、任务、复习、同步 |
| STAT-U02 | 学习总览 | 日/周/月/阶段/自定义、档案、来源 |
| STAT-U03 | 热力图 | 年/月/周，图例与日明细 |
| STAT-U04 | 科目及活动 | 主科目互斥占比、未分类、目标对照 |
| STAT-U05 | 计划复盘 | 原兑现/当前/实际、延期与调整草稿 |
| STAT-U06 | 复习及考试分析 | 到期、证据、可比成绩 |
| STAT-U07 | 数据记录 | 待同步、估计、冲突裁决、修订 |
| STAT-U08 | 个人复盘 | 日周月阶段、手工反思、版本 |
| STAT-U09 | AI诊断 | 报价、证据、假设、建议及确认 |
| STAT-U10 | 导出分享 | 字段及范围、脱敏预览、权限 |
桌面全局范围及水位，首屏关键指标，趋势及分布第二层、详情侧栏；移动单列。图表有文字表格替代、键盘操作、非仅颜色编码；热力固定分钟阈值候选0/1–29/30–59/60–119/120–239/≥240，未知斜纹、未来空，不能把缺失插值为0；比例带分母、单位与更新时间。Studio可配置布局、文案、主题及阈值，不改事实，不隐藏缺失状态；AI入口明确收费，禁止打断专注/考试。

## Owner控制中心
指标目录：metric_id、定义、owner域、血缘、版本、分母、排除、空值、覆盖及合成测试。只允许受支持参数、草稿、审核、差异、发布与回滚；新指标算法需开发，不允许任意SQL或伪造统计。
投影健康：水位、积压、失败、缺口、重复事件、generation、重建对账、缓存与删除传播。受控重放、重建、重试及审计，不改私人事实。
运营指标与私人报告分离：注册、首个确认学习行为激活、复盘使用、留存（固定cohort及窗口）、计时及同步成功、AI低高档用量、实际成本、已结算Token及优惠；分母不全不报百分比，测试主体排除且声明。Owner只读授权聚合，脱敏排障，小样本抑制防差分泄露。
复盘模板、预警阈值、提醒、模型、预算、费档、活动、Studio模拟新用户/空数据/待同步/无目标/待评/余额不足；统一AI与商业控制中心，不各自定价；发布回滚不改历史和钱包。
## 接口及逻辑实体（候选）
metric_definitions/version、projection_generation、daily_fact_slices（复用focus_day_slices）、metric_snapshot、projection_receipts、report_templates/version、reflection_reports/revisions、assessment_policy_version、report_share_grants。GET /analytics/metrics、POST /analytics/query、GET /analytics/drilldown、POST /reports/drafts、POST /reports/confirm、POST /reports/exports、POST /reports/share-grants；Owner独立权限。请求scope/profile、metric_ids、range/timezone、source_filter、as_of、metric_version；返回snapshot_id、watermark/generation、data_state、value/unit/numerator/denominator、coverage/source_breakdown、pending/excluded、evidence_refs、precision；快照分页一致，不信任客户端user_id，导出重新授权。AI同一接口，普通业务免费。
## 跨域冲突
统一首页/统计/AI/导出；实际与估时分开；跨午夜与历史时区固定；在线自报和竞争独立；缺失不补0；父子与标签不加总；目标版本和覆盖；延期取消不改基线；复习不等于掌握；部分分不当全卷；AI事实与假设分离；普通业务与AI扣费按BILL-D01；Owner仅授权聚合；Studio不改事实；删除优先历史快照；配置回滚不追溯改账本。
## 产品决策（Approved）
| ID | 建议 |
|---|---|
| STAT-D01 | 统一服务端指标、快照、首页AI导出一致、来源及下钻 |
| STAT-D02 | 有效区间、时区、来源及缺失状态；个人与竞争统计独立 |
| STAT-D03 | 日周月阶段及自定义、热力、科目活动趋势，未分类保留 |
| STAT-D04 | 原兑现、实时排期、实际完成及逐日目标版本独立 |
| STAT-D05 | 错题复习、模考、背诵证据和可比性 |
| STAT-D06 | 日周月阶段复盘、手写及确定性模板免费、快照 |
| STAT-D07 | 多维证据评估、无虚构综合分及录取概率、可关闭预警 |
| STAT-D08 | AI证据/假设/建议分离、确认草稿，遵守BILL-D01 |
| STAT-D09 | Owner指标字典、投影治理、运营聚合、模板、AI、Studio |
| STAT-D10 | 私人报告、显式分享、导出、删除传播及访问控制 |
## 55项候选验收（not_run）
| ID | 场景 | 预期 |
|---|---|---|
| STAT-T01 | 跨午夜30分钟 | 切10/20，总30 |
| STAT-T02 | DST日 | 按真实UTC区间 |
| STAT-T03 | 修改时区 | 历史归日不静默变化 |
| STAT-T04 | 暂停休息 | 排除 |
| STAT-T05 | 重复同步 | 只计一次 |
| STAT-T06 | 重叠候选 | 不覆盖确认事实 |
| STAT-T07 | 无区间补录 | 估计单列 |
| STAT-T08 | 三种来源 | 总量对账 |
| STAT-T09 | 补录参加竞争 | 独立准入排除 |
| STAT-T10 | 运行计时 | 临时估计 |
| STAT-T11 | 普通25分钟 | 番茄数不增加 |
| STAT-T12 | 跨日番茄 | 完成日一次 |
| STAT-T13 | 归档科目 | 保留时长 |
| STAT-T14 | 父子与标签 | 不重复 |
| STAT-T15 | 各科1秒 | 精确合计 |
| STAT-T16 | 未来日 | 非0 |
| STAT-T17 | 完整空集 | 0且说明未记录 |
| STAT-T18 | 接口故障 | 未知 |
| STAT-T19 | 部分同步 | 分开确认与待同步 |
| STAT-T20 | 周中日均 | 仅已到达日 |
| STAT-T21 | 目标未知 | N/A |
| STAT-T22 | 每天不同目标 | 逐日版本求和 |
| STAT-T23 | 部分目标覆盖 | 分子限覆盖日 |
| STAT-T24 | 超目标 | 保留实际百分比 |
| STAT-T25 | 3/5原计划 | 延期取消不改60% |
| STAT-T26 | 新增任务 | 不回写基线 |
| STAT-T27 | 任务拆分 | 原义务一次 |
| STAT-T28 | 重开完成 | 唯一量与事件分开 |
| STAT-T29 | 分母0 | N/A |
| STAT-T30 | 晚完成 | 不回写按时率 |
| STAT-T31 | 重复复习 | 唯一结算 |
| STAT-T32 | 提前练习 | 不吞到期 |
| STAT-T33 | 揭示答案 | 不算独立正确 |
| STAT-T34 | 周期完结 | 非永久掌握 |
| STAT-T35 | 多错题本 | 不重复 |
| STAT-T36 | 仅手工总分 | 无虚构失分 |
| STAT-T37 | 主观题待评 | 部分非0 |
| STAT-T38 | 不同卷 | 标可比性限制 |
| STAT-T39 | 周中对比 | 匹配范围 |
| STAT-T40 | 前值0 | 不报增长率 |
| STAT-T41 | 小样本 | 不报稳定趋势 |
| STAT-T42 | 普通统计复盘 | 免费 |
| STAT-T43 | 本地AI | 低档正额度一次扣个人钱包 |
| STAT-T44 | 外部AI | 高档实际用量 |
| STAT-T45 | Owner专用AI | 只计量不扣钱包 |
| STAT-T46 | 活动及重连 | 优惠可追溯不重复扣 |
| STAT-T47 | 无证据AI数字 | 拒绝或标未知 |
| STAT-T48 | 草稿版本冲突 | 重验 |
| STAT-T49 | 乱序重复事件 | 幂等不覆盖新revision |
| STAT-T50 | 删除修订 | 重算及权限阻断 |
| STAT-T51 | 并发重建 | 一致代 |
| STAT-T52 | 首页AI导出同快照 | 数值一致 |
| STAT-T53 | 跨账号缓存 | 禁止泄漏 |
| STAT-T54 | 小样本运营筛选 | 抑制及防差分 |
| STAT-T55 | 迁移导出 | 不伪造历史，防公式注入 |
## 未决
目标基线冻结时点、活跃日及预警阈值、复习允许窗口、时区策略、SLO及真实规模、隐私阈值、导出格式和费档金额待核定；无代码开发或实际测试。R0-10 AI运行时与工具，R0-12商业细则。