# F4-01 信息架构与页面注册（候选）
源：远程 f19df568d04da287dcc69a6975970c342a8dfb3d 的07、17、54、55、57，v2.7.12承接台账、v2.7.15第172号阶段交接，用户已批准隔离F4。不是业务路由或开发授权。

## 双端架构
桌面一级入口固定为今日、计划、专注、复习、AI、共学；移动底栏今日/计划/专注/复习/AI，共学从今日快捷和更多明确进入；头像个人中心，顶部消息、搜索；资料归复习、复试调剂归计划阶段。全局AI与迷你专注条独立，不遮挡。游客仅允许公开目录与本地体验，登录后显式预览导入。
Owner 独立身份及 shell；15类逻辑工作区按经营（01/12）、产品（03/04/05/10）、商业AI（06/07/08）、用户社区（02/09/11）、发布运行安全（13/14/15）分组。工作区首页不是数据库列表，先待办/异常/行动，业务权威仅一处。

页面候选共 116 项，其中用户端 66、Owner 50（含15工作区）。含抽屉/对话框及子流程，不等于独立页面开发数量。U01–26继承历史ID，新增子ID候选。旧O01–21作为映射，不额外生成重复后台。U14等dialog:是交互标识，不是HTTP路径。原有专题CAT等细分ID尚待逐一对齐，不宣称全部旧深链已迁移。

| ID | 页面/交互 | 候选路由 | 权威域 | 主要职责 | 特定状态 | 阻断 |
|---|---|---|---|---|---|---|
| U01 | 登录与注册 | /auth/login | identity | 验证身份、游客入口、协议确认 | 渠道未核、验证码失败、注册关闭 | B01 |
| U02 | 首次引导 | /onboarding | profile | 目标可跳过、档案科目时间及计划预览 | 未设置目标、断点、跳过 | B01,B03 |
| U03 | 今日 | /today | profile/planning/focus/review/analytics/ai | 今日行动、校园轮播、目标、AI输入、复习队列 | 未知日期、统计水位、轮播缺图 | B02,B06,B10 |
| U04 | 学习计划 | /plan | planning | 日周月、任务列表、日历及排程 | 排程冲突、旧版本、未排期 | B02,B03,B04 |
| U05 | 学习目标 | /plan/goals | profile/catalog | 主目标、备选目标、阶段及节点 | 未知目标、官方更新待采纳 | B02,B03 |
| U06 | 专注 | /focus | focus | 模式、主计时、任务绑定、环境音 | 断网、旧epoch、镜像、待裁决 | B04,B09 |
| U07 | 专注历史 | /focus/history | focus/analytics | 事实时间轴、异常候选、修订及删除 | 本地待裁决、统计刷新 | B04,B09 |
| U08 | 复习 | /review | review/exam/material | 待复习、错题、模考、卡片、复刷 | 无到期、未知、未开放 | B03,B04 |
| U09 | 错题本 | /review/mistakes | review | 查找、分类、捕获错题、归档 | 扫描中、空、权限 | B03,B04 |
| U10 | 错题详情 | /review/mistakes/:id | review | 题目、答案、作答、复习证据、AI草稿 | 无已核答案、版本冲突 | B04,B06 |
| U11 | 正式复习 | /review/session | review | 单实例作答与正式结算 | 离线候选、结算重复、旧版本 | B04,B09 |
| U12 | 学习分析 | /analytics | analytics | 统一时长趋势、热力、目标与事实下钻 | 零、未知、部分、水位 | B02,B05 |
| U13 | 研时AI | /ai | ai | 历史、独立对话、上下文、报价、流及草稿 | 余额不足、外发拒绝、断线、结果未知 | B06,B07,B09 |
| U14 | AI草稿确认 | dialog:ai-proposal | ai | 最终差异、影响、确认、逐组回执 | 过期、冲突、部分完成、未知 | B04,B06 |
| U15 | 共学发现 | /community/rooms | social | 搜索、我的房间、申请及创建 | 私密、容量、待审核 | B03,B09 |
| U16 | 共学房间 | /community/rooms/:id | social/focus | 成员状态、目标、留言、共享、排行 | 隐私中、待确认、退出位置、失权 | B05,B09 |
| U17 | 学习动态 | /community/feed | content/social | 学习分享、评论、举报、受控发布 | 审核待定、下架、私密 | B03,B09 |
| U18 | 资料 | /resources | material/content | 本人资料、公共授权目录、收藏、版本 | 扫描中、撤权、容量超额 | B03,B04 |
| U19 | 会员中心 | /membership | commerce | 18组权益、周期、价格、已付保护 | 未就绪不售、到期、已购保留 | B07 |
| U20 | Token钱包 | /wallet | commerce | 范围额度、预占、消耗、到期、订单 | 外部可用不足、计量未知、退款冻结 | B07 |
| U21 | 消息 | /messages | notification/social | 分类、未读、业务深链及送达状态 | 勿扰、失权、送达未知 | B09 |
| U22 | 设置 | /settings | profile/identity | 账户、安全、偏好、隐私、数据、搜索 | 继承值、同步冲突、撤权 | B01,B09 |
| U23 | 套卷与复刷 | /review/papers | exam | 固定试卷版本、尝试、录分、比较 | 严格资格、未知分数、晚到候选 | B04 |
| U24 | 挖空卡片 | /review/cloze | material/review | 卡组、编辑、多空作答 | 无答案泄露、旧版本 | B04 |
| U25 | 复试调剂 | /admission | exam/catalog | 复试任务、公式依据、调剂候选 | 未知公式、不代办、无录取承诺 | B03,B04 |
| U26 | 梦校与激励 | /motivation | profile/habit/incentive | 愿景、节点、习惯、星光及私人奖励 | 未知日期、请假非时长、奖励冲正 | B03,B05 |
| U01a | 账户恢复 | /auth/recovery | identity | 证明、本人设密、恢复结果 | 无可信渠道关闭、旧会话撤销 | B01 |
| U01b | 登录方式与安全 | /settings/security | identity | 绑定换绑、会话、设备 | 最后登录方式保护、当前权限 | B01 |
| U02a | 游客数据导入 | /onboarding/import | profile/operations | 本地数据预览、选择与确认 | 重复导入、来源、部分失败 | B09 |
| U03a | 首页个性化 | /today/customize | profile/operations | 非核心槽位、快捷入口、主题 | 保护校园轮播、AI、计时 | B10 |
| U04a | 任务详情 | /plan/tasks/:id | planning | 原义务、排期、状态、历史 | 归档、任务完成不造时长 | B02,B04 |
| U04b | 排程预览 | /plan/schedule | planning | 固定日程、弹性预算、结转、冲突差异 | 未确认不写入、旧版本 | B03,B04 |
| U04c | 重复任务与模板 | /plan/templates | planning | 日期规则、例外、模板采纳 | 历史保护、重复发生键 | B04 |
| U04d | 任务拆分 | dialog:task-split | planning | 剩余义务、叶节点预览 | 原承诺不复制、过期 | B04 |
| U05a | 院校目录 | /plan/catalog | catalog | 院校年度、方向、方式及考试单元 | 来源未知、版本 | B03 |
| U05b | 院校详情与比较 | /plan/catalog/compare | catalog | 证据、差异、备选目标采纳 | 不自动覆盖档案 | B03 |
| U05c | 收藏及更新 | /plan/catalog/watch | catalog | 收藏、更新订阅、版本通知 | 撤订、旧版本 | B03 |
| U06a | 专注模式与声音 | /focus/presets | focus/profile | 计时预设、环境音、背景 | 运行规则锁定、静音 | B04 |
| U07a | 事实冲突裁决 | /focus/conflicts | focus | 原事实、候选、有效区间 | 待裁决、拒绝、不得竞争升级 | B04,B09 |
| U09a | 捕获错题 | /review/mistakes/new | review/attachment | 文字、图片、错因、答案来源 | 未核答案、附件扫描 | B04 |
| U09b | 错题归档 | /review/mistakes/archive | review | 归档、恢复及数据权利 | 墓碑拒绝恢复、历史保留 | B03 |
| U11a | 自由练习 | /review/practice | review | 独立练习、答案与自评 | 不推进正式周期 | B04 |
| U11b | 复习计划及历史 | /review/history | review | 暂停恢复、计划预览、结算历史 | 预览不结算、固定版本 | B04 |
| U12a | 报告与复盘 | /analytics/reports | analytics | 私人报告、手工反思、AI草稿 | 水位、分享、导出免费 | B03,B06 |
| U13a | AI设置与记忆 | /ai/settings | ai | 模型资格、记忆、外发授权、用量 | 撤权、模型关闭 | B06,B07 |
| U13b | AI用量与收据 | /ai/receipts | ai/commerce | 真实交付、结算与释放 | 未知、部分交付、重放不扣费 | B06,B07 |
| U15a | 好友与搭子 | /community/friends | social | 好友请求、拉黑、自愿匹配 | 默认陌生私信关闭 | B03,B09 |
| U16a | 房间管理 | /community/rooms/:id/manage | social | 准入、转让、解散、成员权限 | 无权、房间状态与位置独立 | B09 |
| U16b | 共学媒体授权 | dialog:room-media | social | 语音视频屏幕独立同意 | 未就绪默认关闭 | B03,B07 |
| U17a | 私信 | /community/messages | social | 已授权会话、已读、举报 | 拉黑、陌生限制 | B09 |
| U18a | 资料详情及阅读 | /resources/:id/read | material/attachment | 固定源/提取版本、页码、选区、批注 | 提取变更、撤权、无自动迁移 | B04,B06 |
| U18b | 资料上传 | /resources/new | material/attachment | 上传、扫描、实际摘要、关联任务 | 申报与实际不混用 | B04 |
| U19a | 购买与续费报价 | /membership/checkout | commerce | 范围、周期、价款、条款、确认 | 过期、未验渠道不真实收款 | B07 |
| U20a | 订单与支付 | /wallet/orders | commerce | 查单、履约、付款状态 | 支付未知、迟到付款、无假成功 | B07 |
| U20b | 退款及收据 | /wallet/refunds | commerce | 试算、确认、冻结、渠道核对 | 未知不盲重试 | B07 |
| U22a | 个人工作台 | /me | profile/analytics | 私人概况、统计、档案 | 空与未知、会员徽标可隐藏 | B02 |
| U22b | 公开主页 | /people/:id | profile/social | 经授权字段、隐私控制 | 撤权不泄漏存在性 | B09 |
| U22c | 数据权利 | /settings/data | operations | 清缓存、导出、导入、删除注销 | 独立流程、免费、撤权优先 | B01,B09 |
| U22d | 偏好及通知 | /settings/preferences | profile/notification | 设置搜索、继承、重置、勿扰 | OS权限、冲突 | B09 |
| U23a | 试卷编辑与固定版本 | /review/papers/:id | exam | 题项、题组、评分规则 | 来源、固定版本、版权 | B04 |
| U23b | 严格模考 | /review/exams/:id | exam | 截止、主写、答卷保存、交卷 | 晚到候选、AI本场禁用 | B04,B06 |
| U23c | 成绩及评分建议 | /review/exams/:id/result | exam/ai | 固定提交、客观评分、确认建议 | 未知分数、真实交付证据 | B04,B06 |
| U24a | 卡片编辑与练习 | /review/cloze/:id | material/review | 多空、原文、正式/自由练习 | 版本、重复空位拒绝 | B04 |
| U25a | 复试规则计算 | /admission/scenario | exam/catalog | 规则来源、个人假设、版本及对比 | 未知规则不补默认 | B03,B04 |
| U26a | 梦校愿景板 | /motivation/vision | profile | 私人授权图片、多目标、节点 | 不公开图片、未知目标 | B03,B09 |
| U26b | 习惯与挑战 | /motivation/habits | habit/incentive | 打卡、请假、星光、奖励 | 独立学习事实、规则锁定 | B05 |
| OWN-W01 | 经营总览 | /owner/overview | operations/analytics | 经营指标、待办、异常及发布计划 | 净收款非利润、未知水位 | B02,B03,B10 |
| OWN-W02 | 用户与账户 | /owner/users | identity/operations | 脱敏用户、会话、注册准入、恢复、封禁申诉 | 无可信渠道关闭、无冒充 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W03 | 学习产品 | /owner/learning | profile/planning/focus/review/exam/material/analytics | 引导、科目、规则、模板及学习功能策略 | 运行版本锁定、私人事实不可写 | B02,B03,B10 |
| OWN-W04 | 招生数据 | /owner/catalog | catalog | 院校、导入证据、年度版本、差异及复试规则 | 未核证据不发布 | B02,B03,B10 |
| OWN-W05 | Product Studio | /owner/experience | operations | 页面树、画布、属性、设备预览、版本 | 注册组件、保护槽位、合成隔离 | B02,B03,B10 |
| OWN-W06 | AI控制中心 | /owner/ai-control | ai | 供应商、模型、路由、工具、质量、用量及预算 | 真实就绪、Owner只计量、密钥引用 | B02,B03,B10 |
| OWN-W07 | 商业控制台 | /owner/commerce | commerce | 商品权益、订阅、钱包、费率、支付、订单、退款、对账 | 已付承诺、原交易、未知查单 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W08 | 活动运营 | /owner/campaigns | commerce/operations | 礼包、券码、邀请、分群、活动预算及发布 | 预算耗尽重报价、无假优惠 | B02,B03,B10 |
| OWN-W09 | 共学社区 | /owner/community | social/incentive/content | 房间规格、搭子、媒体、挑战、举报申诉 | 不代共享、独立媒体许可 | B02,B03,B10 |
| OWN-W10 | 内容与素材 | /owner/content | content | 公共资料、授权素材、校园轮播图源、励志、帮助 | 版权、撤权、审核与发布独立 | B02,B03,B10 |
| OWN-W11 | 消息与客服 | /owner/support | notification/operations | 通知策略、送达、工单、访问授权 | 工单关闭非业务完成 | B02,B03,B10 |
| OWN-W12 | 运营分析 | /owner/analytics | analytics | 指标、漏斗、分群、质量、实验及成本 | 小样本、未知、授权下钻 | B02,B03,B10 |
| OWN-W13 | 发布中心 | /owner/releases | operations | 差异、依赖、预检、审批、灰度及回滚 | 有效与期望分离、旧版本不覆盖 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W14 | 运行中心 | /owner/ops | operations | 健康、队列、告警、事故、备份恢复 | 未知非健康、真实恢复证据 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W15 | 安全与审计 | /owner/security | identity/operations | 角色、MFA、风险命令、审计及数据权利 | 真实复核、撤权、最小权限 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W02-01 | 账户与安全详情 | /owner/users/account | identity/operations | 恢复工单、会话撤销、准入管理 | 无可信渠道关闭、无冒充 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W02-02 | 封禁与申诉 | /owner/users/appeals | identity/operations | 风险证据、处理及通知回执 | 无可信渠道关闭、无冒充 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W03-01 | 学习模板与引导 | /owner/learning/templates | profile/planning/focus/review/exam/material/analytics | 模板草稿、预览、采纳依赖 | 运行版本锁定、私人事实不可写 | B02,B03,B10 |
| OWN-W03-02 | 计划计时复习规则 | /owner/learning/policies | profile/planning/focus/review/exam/material/analytics | 当前/候选政策、真实就绪 | 运行版本锁定、私人事实不可写 | B02,B03,B10 |
| OWN-W04-01 | 证据导入与差异 | /owner/catalog/imports | catalog | 导入来源、冲突、审核 | 未核证据不发布 | B02,B03,B10 |
| OWN-W04-02 | 招生版本 | /owner/catalog/versions | catalog | 发布、回滚、个人采纳独立 | 未核证据不发布 | B02,B03,B10 |
| OWN-W05-01 | 页面地图与画布 | /owner/experience/pages | operations | 组件树、响应式画布、属性检查 | 注册组件、保护槽位、合成隔离 | B02,B03,B10 |
| OWN-W05-02 | 设备与角色预览 | /owner/experience/preview | operations | 合成游客、会员、离线及失败 | 注册组件、保护槽位、合成隔离 | B02,B03,B10 |
| OWN-W06-01 | 供应商与模型 | /owner/ai-control/providers | ai | 真实验证、凭据引用、启停 | 真实就绪、Owner只计量、密钥引用 | B02,B03,B10 |
| OWN-W06-02 | 路由与工具提示词 | /owner/ai-control/routes | ai | 版本、评估、外发及预算 | 真实就绪、Owner只计量、密钥引用 | B02,B03,B10 |
| OWN-W06-03 | 用量与质量 | /owner/ai-control/usage | ai | 真实/估计成本及错误证据 | 真实就绪、Owner只计量、密钥引用 | B02,B03,B10 |
| OWN-W06-04 | Owner AI工作台 | /owner/ai-control/assistant | ai | 独立会话、草稿及专门审批 | 真实就绪、Owner只计量、密钥引用 | B02,B03,B10 |
| OWN-W07-01 | 商品与权益 | /owner/commerce/offers | commerce | 18组权益、版本化SKU | 已付承诺、原交易、未知查单 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W07-02 | 订阅与发放 | /owner/commerce/subscriptions | commerce | 周期、稳定发放资格 | 已付承诺、原交易、未知查单 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W07-03 | 范围钱包及费率 | /owner/commerce/wallets | commerce | 账本、预占、冲正向导 | 已付承诺、原交易、未知查单 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W07-04 | 订单及支付 | /owner/commerce/orders | commerce | 查单、履约、对账 | 已付承诺、原交易、未知查单 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W07-05 | 退款工作台 | /owner/commerce/refunds | commerce | 原交易、可退试算、审批、回执 | 已付承诺、原交易、未知查单 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W08-01 | 活动向导 | /owner/campaigns/editor | commerce/operations | 范围、人群、时段、优惠、双预算 | 预算耗尽重报价、无假优惠 | B02,B03,B10 |
| OWN-W08-02 | 分群及实验 | /owner/campaigns/segments | commerce/operations | 稳定分流、估计/精确人数 | 预算耗尽重报价、无假优惠 | B02,B03,B10 |
| OWN-W09-01 | 房间与媒体治理 | /owner/community/rooms | social/incentive/content | 容量、状态及准入、故障 | 不代共享、独立媒体许可 | B02,B03,B10 |
| OWN-W09-02 | 社区审核与申诉 | /owner/community/moderation | social/incentive/content | 审核与发布分离 | 不代共享、独立媒体许可 | B02,B03,B10 |
| OWN-W09-03 | 挑战及星光 | /owner/community/rewards | social/incentive/content | 资格、规则版本、冲正 | 不代共享、独立媒体许可 | B02,B03,B10 |
| OWN-W10-01 | 素材授权与引用 | /owner/content/assets | content | 图源、alt、顺序、撤权 | 版权、撤权、审核与发布独立 | B02,B03,B10 |
| OWN-W10-02 | 公告及励志 | /owner/content/editorial | content | 来源、草稿、审核及发布 | 版权、撤权、审核与发布独立 | B02,B03,B10 |
| OWN-W11-01 | 客服工单 | /owner/support/cases | notification/operations | 目的、期限、访问范围、真实回执 | 工单关闭非业务完成 | B02,B03,B10 |
| OWN-W11-02 | 通知送达 | /owner/support/delivery | notification/operations | 渠道、失败、未知与重试 | 工单关闭非业务完成 | B02,B03,B10 |
| OWN-W12-01 | 指标与质量 | /owner/analytics/metrics | analytics | 来源、水位、指标版本 | 小样本、未知、授权下钻 | B02,B03,B10 |
| OWN-W12-02 | 实验分析 | /owner/analytics/experiments | analytics | 样本、分母、护栏 | 小样本、未知、授权下钻 | B02,B03,B10 |
| OWN-W13-01 | 发布草稿与差异 | /owner/releases/draft | operations | 版本、影响、依赖及合成预览 | 有效与期望分离、旧版本不覆盖 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W13-02 | 激活与回滚 | /owner/releases/activation | operations | generation、核验、未知查证 | 有效与期望分离、旧版本不覆盖 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W14-01 | 告警与事故 | /owner/ops/incidents | operations | 定位、有限急停、复盘 | 未知非健康、真实恢复证据 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W14-02 | 作业与队列 | /owner/ops/jobs | operations | 租约、失败、未知对账 | 未知非健康、真实恢复证据 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W14-03 | 备份及恢复演练 | /owner/ops/restore | operations | 隔离恢复、墓碑、账本核对 | 未知非健康、真实恢复证据 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W15-01 | 权限及MFA | /owner/security/roles | identity/operations | 委派、撤权、风险确认 | 真实复核、撤权、最小权限 | B01,B02,B03,B05,B07,B09,B10,B11 |
| OWN-W15-02 | 审计与隐私请求 | /owner/security/audit | identity/operations | 追加证据、逐域删除、授权下钻 | 真实复核、撤权、最小权限 | B01,B02,B03,B05,B07,B09,B10,B11 |

## 注册与深链
页面ID稳定，route可迁移；深链参数不授予访问。每个注册能力绑定权限、当前就绪、依赖、组件版本、权威投影/命令及验收。只有发布且实际可用的功能在真实环境展示；F4隔离原型可展示未就绪说明。缺失对象不可通过无权错误泄漏。刷新/后退不重复确认，用户草稿保留；失权时清理敏感预览。页面注册表不是API列表。
