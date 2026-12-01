# R0-04 Owner Academic Hub、数据合同、决策与验收
CAT-D01–10 Approved（09–10按本轮补充修订），测试not_run；不开发代码、不采集生产数据。

## 1 Owner工作区（不是大型CRUD）
| 工作区 | 设计/业务职责 |
|---|---|
| CAT-O01 数据概览 | 招生年度覆盖、已验证单位/专业/考试方案数量、待更新、冲突、来源失败、分类覆盖；按真实分母及日期下钻 |
| CAT-O02 招生单位地图 | 单位树/院系、搜索、别名合并候选、历史关系、图片管理；批量预览而非逐项大表单 |
| CAT-O03 招生目录编辑 | 左单位/院系、中招生方案表格、右证据/字段差异；考试单元选择组可视编辑、验证总分和条件 |
| CAT-O04 来源与导入 | 来源授权、更新策略、手动上传/受控获取、解析预览、去重、批量任务、错误队列、停止及重试 |
| CAT-O05 审核与更正 | 原文与结构化并排、字段证据、冲突比较、审批、撤回、补充来源、纠错工单 |
| CAT-O06 科目与大纲工作台 | 年度版本对照、科目命名空间、官方大纲索引/分类映射、考试方案引用检查 |
| CAT-O07 分类编辑器 | 左树、中标签及层级编辑、右来源/审核；批量草稿、覆盖报告、节点拆合，不建设教学内容编辑器 |
| CAT-O08 发布中心 | 草稿、diff、影响范围、确认、原子发布、撤回/回滚、历史；数据版本和Studio展示版本独立 |
| CAT-O09 用户端预览 | 同一渲染器，合成游客/不同年度/未发布/冲突场景；不读取私人档案；预览不产生写入或AI费用 |
| CAT-O10 AI数据助手 | 查询缺失、比较版本、提取候选字段、生成分类草稿、整理审核队列；不自动发布/改官方来源 |
Owner 可维护公共数据、编辑分类模板、配置来源更新、触发批处理、排程发布、控制公开页面显示、设分群通知。核心证据、来源许可、历史版本、审计、权限不可被Studio隐藏或绕过。发布按钮须校验角色/版本/风险；单Owner阶段可先用本人二次确认和审核记录，不伪造独立审查；专业校验无法完成时不标已审。

## 2 API与事件候选（无OpenAPI实现）
公共 GET /catalog/institutions?year=&q=&cursor=；GET /catalog/institutions/{id}；GET /catalog/offerings/{id}/versions/{rev}；GET /catalog/subjects/{id}/versions；GET /catalog/classifications/{id}；GET /catalog/releases/{id}。分页稳定排序，查询返回 snapshot/release、字段状态、来源引用、coverage_scope；公有数据可缓存但明确过期。对比 POST /catalog/compare（确定性只读）；无隐藏副作用。
私有 POST /me/study-profiles/{id}/goals；POST /me/goals/{id}/change-preview；POST /me/goals/{id}/apply-change（幂等键、expected_revision、差异摘要）；POST /me/subjects/{id}/mapping；POST /me/notes 或 /me/tags；PATCH/归档采用版本校验；所有owner从会话取，不信请求传入。响应区分未发布/无权/冲突/非法方案/目录版本失效，必要时提示重选而非覆盖。
后台 POST /owner/catalog/import-jobs（source_ref,file_ref,dry_run,hash）；GET job/errors/diff；POST draft/review/publish/withdraw/rollback 命令带权限、理由、revision、幂等、发布清单；GET /owner/catalog/coverage；所有索引从发布事实构建。事件候选 catalog.release.published, catalog.claim.corrected, catalog.offering.changed, classification.revision.published, goal.change.applied。outbox事务与幂等通知；用户订阅通知仅含必要差异，禁止向未授权人披露私人目标。R0-13再定通知偏好。数据表沿用20/21逻辑名称，最终合并08 ERD，不随意新增重复表；已批准的个人档案和科目事实仍在学习领域。

## 3 跨域冲突登记
| 冲突ID | 统一候选处置 |
|---|---|
| CAT-C01 | 高校基础清单与招生资格不同；按年度验证单位 |
| CAT-C02 | 国家分类与招生专业不同；多对多版本映射 |
| CAT-C03 | 科目代码相同但单位/年度不同；命名空间及版本 |
| CAT-C04 | 选考与固定四科假设冲突；方案组合约束、2/3/4等实际单元 |
| CAT-C05 | 当前年未公布 vs 去年数据；历史参考明确，不当官方当前 |
| CAT-C06 | 官方更正 vs 用户历史；发布新版本，个人显式采纳 |
| CAT-C07 | Owner调整界面 vs 事实；Studio只配展示，数据审批独立 |
| CAT-C08 | 私人知识 vs 公共目录；ACL、显式投稿、独立审核 |
| CAT-C09 | 共享知识 vs 学习时长；事实去重，父子汇总不可相加 |
| CAT-C10 | AI生成 vs 权威数据；草稿与官方事实分层、引用必需 |
| CAT-C11 | 公开资料与版权许可；许可范围单独治理，未知不公开原文 |
| CAT-C12 | 全国覆盖目标 vs 首发能力；真实覆盖范围及自定义兜底 |
| CAT-C13 | 复试线、计划和录取统计口径不同；按年度范围与类型匹配 |
| CAT-C14 | 公共搜索免费 vs AI计量；普通查询不扣，显式AI按策略 |
| CAT-C15 | 用户更换主目标 vs 任务删除；差异预览及确认、历史保留 |
| CAT-C16 | 目录回滚 vs 安全/交易/通知；仅配置指针，不回写已发生事件 |

## 4 Owner已批准决策
| ID | 已批准产品规则 |
|---|---|
| CAT-D01 | 全国硕士招生单位均纳入目标（含科研院所），按真实可核验覆盖分批发布，支持自建 |
| CAT-D02 | 官方来源优先、字段级证据、状态和覆盖公开；冲突/未知不猜测 |
| CAT-D03 | 年度及版本化招生方案，保留院系/方向/学习方式/考试方式及选考关系 |
| CAT-D04 | 公共更新不覆盖个人档案；差异提示及用户主动采纳，历史保留 |
| CAT-D05 | 支持公开院校搜索、筛选、对比、收藏与目标变更提醒；用户可自定义 |
| CAT-D06 | 普通目录与标签查询免费；主动AI按已确定策略计量，Owner只统计消耗 |
| CAT-D07 | Owner建设独立数据工作台，支持导入、证据审核、发布回滚、覆盖分析及Studio预览 |
| CAT-D08 | 自动化仅负责发现/提取/差异/候选草稿；关键招生事实人工核验后发布 |
| CAT-D09 | 全科目目录与分类索引为长期目标，不建设教学讲解库，支持按需AI讲解 |
| CAT-D10 | 私人笔记/标签、公共分类与学习状态独立；AI可辅助，显式公开需审核，统计不重复 |

## 5 验收矩阵（均 not_run）


| ID | 验收标准 | 需求 | 状态 |
|---|---|---|---|
| CAT-T01 | 单位名称相同或更名仍可区分并追溯 | CAT-D01 | not_run |
| CAT-T02 | 科研院所可纳入，普通高校未验证招生资格不标招生 | CAT-D01 | not_run |
| CAT-T03 | 只公布真实覆盖，不以全国高校数充当分母 | CAT-D01 | not_run |
| CAT-T04 | 未知单位可自建并明确私人来源 | CAT-D01 | not_run |
| CAT-T05 | 代码前导0及字母完整保留 | CAT-D03 | not_run |
| CAT-T06 | 同专业不同院系/方向/年度/方式独立 | CAT-D03 | not_run |
| CAT-T07 | 两/三/四考试单元及不同总分有效 | CAT-D03 | not_run |
| CAT-T08 | 选考约束拒绝非法组合 | CAT-D03 | not_run |
| CAT-T09 | 同自命题代码不同单位不误合并 | CAT-D03 | not_run |
| CAT-T10 | 统考科目年度版本可追溯 | CAT-D03 | not_run |
| CAT-T11 | 当前未公布不冒用去年数据 | CAT-D02 | not_run |
| CAT-T12 | 字段可下钻来源及定位 | CAT-D02 | not_run |
| CAT-T13 | 来源冲突阻止无证据推荐 | CAT-D02 | not_run |
| CAT-T14 | 更正保留历史证据和时间 | CAT-D02 | not_run |
| CAT-T15 | 计划数含/不含推免区分 | CAT-D02 | not_run |
| CAT-T16 | 未披露不显示0或自动计算录取率 | CAT-D02 | not_run |
| CAT-T17 | 国家线、校线、专业线不混合 | CAT-D02 | not_run |
| CAT-T18 | 更换主目标不删历史记录 | CAT-D04 | not_run |
| CAT-T19 | 用户未采纳目录变更时档案保持 | CAT-D04 | not_run |
| CAT-T20 | 并发采纳冲突不覆盖 | CAT-D04 | not_run |
| CAT-T21 | 旧字符串未匹配时进入待处理 | CAT-D04 | not_run |
| CAT-T22 | 公开搜索可用且无私有信息泄漏 | CAT-D05 | not_run |
| CAT-T23 | 对比缺项明确未知 | CAT-D05 | not_run |
| CAT-T24 | 通知幂等且尊重偏好 | CAT-D05 | not_run |
| CAT-T25 | 普通查询不产生AI账本扣减 | CAT-D06 | not_run |
| CAT-T26 | 显式AI本地/外部按规则计量 | CAT-D06 | not_run |
| CAT-T27 | Owner AI不扣额度但留用量 | CAT-D06 | not_run |
| CAT-T28 | 导入dry run不改线上 | CAT-D07 | not_run |
| CAT-T29 | 重复导入幂等，错误行可追踪 | CAT-D07 | not_run |
| CAT-T30 | 发布失败保持旧版本 | CAT-D07 | not_run |
| CAT-T31 | 索引与release一致 | CAT-D07 | not_run |
| CAT-T32 | 回滚保留审计及个人数据 | CAT-D07 | not_run |
| CAT-T33 | Studio无法隐藏必要来源或绕权限 | CAT-D07 | not_run |
| CAT-T34 | 预览不触发实际AI/通知/数据写入 | CAT-D07 | not_run |
| CAT-T35 | AI提取未审不发布 | CAT-D08 | not_run |
| CAT-T36 | 未知授权不公开原文 | CAT-D08 | not_run |
| CAT-T37 | 资料内注入指令不执行 | CAT-D08 | not_run |
| CAT-T38 | 官方大纲/平台分类明确分层，不存在强制讲解库 | CAT-D09 | not_run |
| CAT-T39 | 未知大纲分母不报覆盖百分比 | CAT-D09 | not_run |
| CAT-T40 | 科目范围差异不因共享概念抹平 | CAT-D09 | not_run |
| CAT-T41 | 分类层级循环被拒绝，不要求先修图谱 | CAT-D09 | not_run |
| CAT-T42 | 分类修订保留历史引用 | CAT-D09 | not_run |
| CAT-T43 | 按需AI讲解无需预建教学库，公式及代码显示经真实验收才通过 | CAT-D09 | not_run |
| CAT-T44 | 私人知识不进入他人搜索或公共库 | CAT-D10 | not_run |
| CAT-T45 | AI标签建议需用户确认 | CAT-D10 | not_run |
| CAT-T46 | 自评/练习/推测掌握分开 | CAT-D10 | not_run |
| CAT-T47 | 同一专注事实总时长只累计一次 | CAT-D10 | not_run |
| CAT-T48 | 真题版本未知不做错误比较 | CAT-D10 | not_run |
| CAT-T49 | 跨设备同步私有映射不串号 | CAT-D10 | not_run |
| CAT-T50 | 撤回分类不继续推荐为现行 | CAT-D09 | not_run |

## 6 依赖及交付门
R0-04产品原则已批准；R0-05计划依赖科目/目标引用，R0-07复习依赖分类引用，R0-08真题依赖考试方案及卷版本，R0-09统计依赖事实去重，R0-10 AI依赖发布与ACL，R0-14 Owner依赖数据治理。实际全量数据采集、许可审核、专业校验、性能预算、字段级ERD/OpenAPI、UI高保真、全量验收均未完成。首发建议全国身份基础目录与可核验重点年度/科目切片分开上线，发布覆盖而非宣称全面；具体首发数据清单和资源投入需Owner确认。


---
