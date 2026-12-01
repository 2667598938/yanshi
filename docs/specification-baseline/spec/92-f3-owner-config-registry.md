# F3-E Owner 配置注册与18组权益合同（v2.7.3候选）
输入 f7a1f1c24cb04ca3104d67573bd20be949b6f16c；依据55、54、47、50、29、40–42以及F2 70–75。保留154产品决策和12工程方向。以下44项配置、18组权益是可核定的**候选登记**，不是全站所有参数已列完或已批准默认值。JSON中default=null表示未核定，不能解释成运行时null或启用；全部readiness阻断。 [配置注册JSON](../contracts/config-registry.candidate.json)。
## 唯一权威及热更新
operations.config_definitions负责注册schema、作用域、权限、风险、依赖、readiness；config_versions保存属于配置域的值或权威领域版本引用。若值由commerce/ai/catalog/content等领域版本实体拥有，控制面**只保存版本引用**，不复制价格、额度、费率、素材或模型规则的权威值。发布bundle依赖绑定到真实领域版本，现行release_items仅config_version_id，若不能表达类型化领域版本及hash需F2候选扩展，禁止构造空假版本。已售承诺、运行会话/报价、个人隐私及硬安全优先。Owner可调控未来合法授予、新报价和体验，追加grant独立命令；不能直接写钱包或私人学习事实。
| key | Owner工作区 | 权威 | 生效点 | 守卫 |
|---|---|---|---|---|
| identity.registration.policy | W02 | auth policy version / config reference | new_intent | 不能关闭协议确认、最后方式保护；F0证据待核 |
| identity.challenge.limits | W02 | verification policy version | new_challenge | 上下限、风控及F0未核；不将候选数值作默认 |
| identity.provider.availability | W02 | auth_provider_versions | new_authentication | 真实供应商验收及保留可信方式 |
| profile.onboarding.flow | W03 | template_versions | new_onboarding | 可跳过、未知目标不伪造 |
| profile.preference.defaults | W03 | preference_definitions / config_versions | new_default | 仅注册偏好；不覆盖个人显式值及隐私 |
| catalog.release.selection | W04 | catalog_releases | new_read | 证据及合法来源核验；个人采纳不自动变更 |
| planning.schedule.policy | W03 | planning policy config_versions | new_draft | 不改变旧计划原承诺；上限/默认未定 |
| planning.template.selection | W03 | template_versions | new_adoption | 显式采纳，模板不代替私人任务 |
| focus.mode.policy | W03 | focus_policies | new_session | 基本计时及休息保留，运行中版本锁定 |
| focus.lease.policy | W03 | focus lease config_versions | new_lease | 实际设备/并发验证，heartbeat小于lease；旧fence拒绝 |
| focus.environment.catalog | W10 | asset_collections | new_read | 仅授权素材；普通播放免费，不影响计时 |
| focus.environment.mix | W03 | preference_definitions / config_versions | new_default | 实际播放限制待核；用户主动播放，静音独立 |
| review.schedule.policy | W03 | review_policy_versions | new_cycle | 旧轮保留；可暂停，自适应未验不开放 |
| exam.mode.policy | W03 | paper_versions / domain rule | new_attempt | 不得放松严格截止、本场AI禁止及唯一交卷 |
| material.capacity.policy | W03 | entitlement_definitions / domain hard cap | new_write | 超限不删数据；实际成本及基础容量待核 |
| analytics.metric.selection | W12 | metric_versions | new_projection | 统一指标，未知非零，旧报告快照不改 |
| analytics.report.template | W03 | template_versions | new_report | 普通非AI模板免费，不虚构评估 |
| ai.provider.policy | W06 | ai_provider_versions | new_run | 真实能力及密钥引用，不接收任意URL或明文 |
| ai.route.policy | W06 | ai_route_versions | new_quote | 仅本地不得外发；升级重新报价；已接受run锁定 |
| ai.tool.policy | W06 | ai_tool_versions | new_invocation | 不得扩大权限、跳确认或新增任意工具；急停优先 |
| ai.prompt.policy | W06 | ai_prompt_versions | new_run | 提示词不能覆盖硬安全、严格考试及权限 |
| ai.runtime.budget | W06 | ai runtime policy config_versions | new_run | 具体上限实测；Owner独立成本预算 |
| ai.context.policy | W06 | ai context policy config_versions | new_grant | 全局允许仍需本人外发授权；不能使撤权失效 |
| social.room.capacity | W09 | room policy config_versions | new_join | 在线不大于成员；媒体独立；不踢现有成员 |
| social.match.policy | W09 | match policy config_versions | new_match | 本人自愿；关闭不恢复陌生私信 |
| social.media.policy | W09 | media policy config_versions | new_media_grant | 默认关闭原则；独立实际发布门，不强制监督 |
| social.presence.policy | W09 | presence policy config_versions | new_connection | 隐私中及待确认不得伪装离线；状态区域不可移除 |
| incentive.challenge.policy | W09 | challenge_versions | new_enrollment | 自愿、规则锁定、合规事实 |
| incentive.reward.policy | W09 | reward_versions | new_redemption | 星光独立，禁止兑换Token/现金 |
| habit.template.selection | W03 | template_versions | new_adoption | 打卡不伪造学习时长 |
| commerce.tier.offer | W07 | tier_versions / sku_versions | new_quote | 真实可售及已付承诺下限；不覆盖余额 |
| commerce.tier.grant | W07 | tier_grant_policies | future_eligible_cycle | 基础款仅本地；未来合法调整；追加独立grant |
| commerce.meter.policy | W07 | meter_versions | new_quote | 低高档计量，参数/舍入待核；已接受run不变 |
| commerce.payment.channel | W07 | payment_channels | new_payment | 真实支付渠道验收，退款查单不可随意停 |
| commerce.campaign.selection | W08 | campaign_versions | new_quote | 独立成本与减免预算，耗尽重新报价 |
| content.assets.selection | W10 | asset_collections | new_read | 授权素材、撤权立即门控 |
| content.editorial.selection | W10 | editorial_versions | new_read | 公告/励志来源核验，可关闭非核心励志 |
| notification.delivery.policy | W11 | notification policy config_versions | new_delivery | 尊重隐私与勿扰；安全必要通知另审 |
| operations.studio.manifest | W05 | studio_manifests | new_render | 注册组件；必达入口、校园轮播、在线状态不得删除 |
| operations.home.carousel | W05 | studio manifest component props | new_render | 用户暂停及减少动效优先；无授权图空态；不提供永久隐藏字段 |
| operations.rollout.policy | W13 | segments / release_bundles | new_release | 稳定分流、基线及依赖验收；非权限授予 |
| operations.job.retry_policy | W14 | job policy config_versions | new_job_attempt | unknown外部副作用先核对，不盲重试 |
| operations.audit.retention | W15 | retention policy config_versions | future_retention_job | 法务、删除墓碑、财务义务未核，禁止执行 |
| attachment.scan.policy | W14 | scan policy config_versions | new_upload | 扫描隔离不可关闭；mime真实检查 |
## 权益结构
| ID | 候选键 | 权威 | 保护 |
|---|---|---|---|
| E01 | ai_monthly_grant | tier_grant_policies | 基础会员月额仅本地专用；不预设金额 |
| E02 | ai_model_access | tier_entitlements | 模型真实就绪及扣费独立 |
| E03 | ai_execution_budget | tier_entitlements | 不得绕过系统硬上限 |
| E04 | theme_packs | tier_entitlements | 基础主题及无障碍免费 |
| E05 | focus_environment | tier_entitlements | 基础背景白噪音与计时保留 |
| E06 | study_templates | tier_entitlements | 基础模板及自建保留 |
| E07 | advanced_planning | tier_entitlements | 普通计划及确定性调度免费 |
| E08 | advanced_analytics | tier_entitlements | 核心统计保留 |
| E09 | report_design | tier_entitlements | 本人数据导出免费 |
| E10 | material_capacity | tier_entitlements | 到期超额只限制新增 |
| E11 | review_enhancements | tier_entitlements | 普通错题及复习免费 |
| E12 | exam_enhancements | tier_entitlements | 严格模考、录分及复刷基础保留 |
| E13 | cloze_enhancements | tier_entitlements | 手工制卡及复习免费 |
| E14 | room_enhancements | tier_entitlements | 在线状态、基础共学免费，不踢成员 |
| E15 | media_capacity | tier_entitlements | 独立媒体发布门，未验不售 |
| E16 | profile_presets | tier_entitlements | 单当前档案，历史保留 |
| E17 | support_priority | tier_entitlements | 安全恢复及数据权利不分会员优先 |
| E18 | membership_decoration | tier_entitlements | 允许隐藏会员身份 |
E01额度归tier_grant_policies，不在tier_entitlements另存一份同义发额规则。普通等级权益value按definition的schema验证；权益合并及单位/容量/重置/超限规则仍需单项核定。所有18组只是候选范围，未实现不得售卖。价格和倍率在商品/计量权威版本编辑；Owner界面同一工作流提供跳转而非第二编辑器。
## 校验及发布
draft→schema校验→领域引用存在且当前可用→差异及风险、成本、依赖评审→合成预览→批准hash/MFA及真实复核→CAS激活→监测/回滚。拒绝未知key、额外字段、错误类型、缺依赖、跨环境引用、非注册scope及越权。小数以精确字符串；正整数、比例的结构范围已候选定义，实际最大值和默认值仍待测。跨字段关系及业务条件须由域validator检查，例如heartbeat<lease、online<=member、预算及时间窗；不能只靠schema。默认不开放高危未核路径。Studio props不得携带任意JS/HTML/CSS/SQL；不可隐藏首页轮播、在线状态、必要确认及数据权利。个人主题/声音和公开素材分离。
## F2/F3缺口
config_definitions缺明确验证器引用、依赖和单位/上限/合并策略的结构定义；release_items需类型化领域依赖及哈希证明；ai工具策略权威版本不能另由配置覆盖。通用Registered.value仍未全闭合：新增注册候选不是授权通用写入。domain-specific editor及发布权限、默认值、完整组件props、模板schema、用户偏好及所有已批准功能追踪待后续补齐。
