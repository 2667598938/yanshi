# 144 44项Owner配置及18组会员权益解析
44项validator及18组权益保留原候选Schema/作用域/权威版本，补充统一解析顺序及独立合并/失效。当前不批准具体默认值、费率、额度、容量、超额回收参数。Owner配置不是任意修改事实，安全及数据权利不受运营实验覆盖。配置生效前依次核验注册键/schema、类型及领域validator、真实版本和摘要、环境/受众、权限及风险审批、已付承诺下限、原子CAS及不可变分发计划；任一失败保持原有效版本，不允许部分激活。用户显式偏好优先于普通默认值，急停/撤权及硬安全独立。回滚以新激活版本处理，不倒改已付合同或历史事实。
| 配置键 | 验证器候选 | 依赖 | 保护 |
| --- | --- | --- | --- |
| identity.registration.policy | identity.registration | 协议及准入版本 | 注册确认不可关闭；F0 |
| identity.challenge.limits | identity.challenge | 认证政策、真实渠道 | 重发、TTL、次数与风控，数值未定 |
| identity.provider.availability | identity.provider | provider版本、就绪证据 | 禁止删除最后可信方式 |
| profile.onboarding.flow | profile.onboarding | 已发布引导模板 | 旧引导可恢复，显式采纳 |
| profile.preference.defaults | profile.preferences | 偏好definition版本 | 不覆盖本人显式值与隐私 |
| catalog.release.selection | catalog.release | 来源及目录版本 | 个人采纳不自动重写 |
| planning.schedule.policy | planning.scheduler | 排程政策、预算与时间规则 | 仅新草稿，原义务保留 |
| planning.template.selection | planning.template | 已发布模板版本 | 显式采纳，不改已有任务 |
| focus.mode.policy | focus.mode | 专注政策版本 | 运行会话锁定 |
| focus.lease.policy | focus.lease | 租约政策版本 | heartbeat<lease，真实并发验收 |
| focus.environment.catalog | content.asset | 授权素材集合 | 撤权即时门，基础音频保留 |
| focus.environment.mix | profile.preference | 声音及预设定义 | 用户自主播放，静音不改计时 |
| review.schedule.policy | review.policy | 复习策略版本 | 旧轮不重算 |
| exam.mode.policy | exam.policy | 试卷、严格规则 | 截止和禁止本场AI不可改 |
| material.capacity.policy | material.capacity | 基础容量、权益及对象硬上限 | 单文件<=总量；超额不删 |
| analytics.metric.selection | analytics.metric | 指标定义/单位/投影证据 | 旧快照不变 |
| analytics.report.template | analytics.report | 已发布报告模板 | 普通报告免费 |
| ai.provider.policy | ai.provider | 已注册provider及能力证据 | 密钥引用；禁止任意URL |
| ai.route.policy | ai.route | 模型、route、meter版本 | 已接受run锁定，local_only不外发 |
| ai.tool.policy | ai.tool | 工具版本、权限及DTO | 不跳确认，预算待核 |
| ai.prompt.policy | ai.prompt | 提示词版本及安全门 | 不能覆盖硬安全 |
| ai.runtime.budget | ai.runtime | 执行及成本政策 | Owner独立计量，参数待核 |
| ai.context.policy | ai.context | 同意记录、接收方、字段 | 全局允许不代表个人同意 |
| social.room.capacity | social.room | 容量/权益政策 | 在线<=成员；超额不踢人 |
| social.match.policy | social.match | 自愿及隐私政策 | 不恢复陌生私信 |
| social.media.policy | social.media | 独立发布门及能力证据 | 默认关闭，不强制监控 |
| social.presence.policy | social.presence | 心跳、stale政策 | 隐藏非离线；状态区域必显 |
| incentive.challenge.policy | incentive.challenge | 挑战规则版本 | 自愿、规则锁定 |
| incentive.reward.policy | incentive.reward | 奖励版本及库存 | 不可兑现金、Token |
| habit.template.selection | habit.template | 习惯模板版本 | 不造学习时长 |
| commerce.tier.offer | commerce.offer | 商品/等级/权益版本 | 未验不售；旧承诺保留 |
| commerce.tier.grant | commerce.grant | 发额slot及scope版本 | 基础本地专用，追加独立grant |
| commerce.meter.policy | commerce.meter | 计量版本及费率 | 已接受报价不重计 |
| commerce.payment.channel | commerce.payment | 真实签约渠道 | 查单退款不受一般停用阻断 |
| commerce.campaign.selection | commerce.campaign | 活动、预算、受众版本 | 耗尽新报价，已接受规则保留 |
| content.assets.selection | content.assets | 授权素材集合版本 | 撤权门即时生效 |
| content.editorial.selection | content.editorial | 来源及编辑版本 | 仅授权内容，非核心可关闭 |
| notification.delivery.policy | notification.delivery | 通知模板及渠道政策 | 勿扰/隐私，安全通知另审 |
| operations.studio.manifest | operations.studio | 已注册组件及manifest | 保护轮播、在线状态、AI入口 |
| operations.home.carousel | operations.carousel | 已授权校园素材 | 暂停、手动、减少动效；不删槽 |
| operations.rollout.policy | operations.rollout | 分群版本及稳定分流 | 灰度不是授权 |
| operations.job.retry_policy | operations.jobs | 作业类型及副作用政策 | unknown先核对 |
| operations.audit.retention | operations.retention | 留存、法律及财务证据 | 未核不执行删除 |
| attachment.scan.policy | attachment.scan | 扫描版本及容量政策 | 安全扫描不能关闭 |
| 权益 | 候选合并 | 到期及恢复 |
| --- | --- | --- |
| E01 ai_monthly_grant | 不参加普通权益merge；稳定cycle slot发额；本地scope基础会员专用 | 月额按合同到期、未使用按账本；购买桶独立；追加独立grant |
| E02 ai_model_access | 合法model版本集合；实时可用性与价格另核 | 到期撤增强资格；已接受run按锁定规则处理，安全撤权优先 |
| E03 ai_execution_budget | 上下文/附件/并发逐项max候选，受硬上限 | 新run检查；运行中不静默降级或额外收费 |
| E04 theme_packs | 授权素材集合 | 降默认主题，保留原选择供恢复；基础主题与无障碍保留 |
| E05 focus_environment | 素材集合+预设上限max候选 | 停止新增高级预设，保留配置；基础背景/声音及计时免费 |
| E06 study_templates | 模板集合+预设上限max | 已采纳任务保留；新增高级模板受资格约束 |
| E07 advanced_planning | 布尔增强资格 | 已确认计划保留；普通排程免费 |
| E08 advanced_analytics | 布尔增强资格 | 保留核心统计及数据；定制看板降基础、配置不删除 |
| E09 report_design | 模板集合+定时增强资格 | 未来高级自动报告暂停，历史/本人导出保留 |
| E10 material_capacity | 同单位容量max候选；实际使用+预约原子校验 | 超额限新增，允许读/删/导出；恢复后重算实际占用 |
| E11 review_enhancements | 布尔增强资格 | 不停基础复习，历史保留 |
| E12 exam_enhancements | 模板集合+布尔 | 已提交尝试保留；普通模考录分复刷免费 |
| E13 cloze_enhancements | 布尔+模板集合 | 已导入卡保留、基础复习免费 |
| E14 room_enhancements | 房主容量max候选+主题集合 | 超限停新增，不踢成员；在线状态始终展示 |
| E15 media_capacity | 独立硬门及媒体容量max候选 | 未验不售；到期新连接受限，已存在连接的安全收尾待核 |
| E16 profile_presets | 分维度max候选 | 不删除历史与备选；单当前档案不变 |
| E17 support_priority | 普通服务队列布尔资格 | 不影响安全、恢复、数据权利及申诉；风险优先 |
| E18 membership_decoration | 授权装饰集合 | 到期不展示高级装饰，用户始终能隐藏徽章 |
E01不是普通布尔/max权益合并：稳定cycle/slot独立发额，范围桶与已购通用Token分离。额度的可用、预占、消费、冻结、过期、退款必须真实账本核对。多桶按用途全局可行分配，而非把所有余额求和。价格只由SKU/meter权威版本决定，活动减免原子预算，耗尽重报价；不能因Owner热调整静默更改已接受报价。
