# F3-E 配置注册、依赖和18组权益解析
基线92及47/55，44配置定义、18组权益。此处候选解析原则，不批准具体配额、价格、首发增强功能或默认参数。

## 注册与发布
配置键属于唯一权威域。值有schema版本、validator标识、单位、作用域、可用性、风险、依赖集合及版本、授权操作、effective_mode、保护边界；空默认表示未决，不得运行时默认为0或开启。注册值以{schema_key,schema_version,value}包装，按路径definition_id、真实注册键及版本进行一致匹配；value通过实际schema和域验证器，拒绝未知键及额外字段。配置版本不可引用未发布、跨环境或撤权对象。release_items 当前仅有config_version_id，建议保留控制面引用并在config版本结构内明确 typed_ref (domain,resource_kind,version_id,digest)；若需要独立依赖表须F2评审，不虚构已通过FK。依赖DAG无环，激活事务重新核对基线、manifest、授权及ready证据；失败全部不激活。已接受run、考试、复习、计时保留锁定规则；新请求按有效版本；急停与撤权优先但不伪造已交付结果。

| 配置键族（44项逐键归类） | 验证器及依赖 | 生效/回滚保护 |
|---|---|---|
| identity.registration.policy; identity.challenge.limits; identity.provider.availability | 协议/准入/F0/渠道实际证据；正值且重发、TTL和尝试关系待核 | 新意图/挑战/认证；最后登录方式及恢复不能被关闭 |
| profile.onboarding.flow; profile.preference.defaults | 已发布模板、偏好定义、允许scope、保护槽位 | 仅新引导/缺省，显式偏好保留 |
| catalog.release.selection | 目录来源证据及版本完整 | 新查询；私人采纳不覆盖 |
| planning.schedule.policy; planning.template.selection | 预算、缓冲比率、模板版本、无环；最大值实测 | 新草稿；原计划承诺不改 |
| focus.mode.policy; focus.lease.policy; focus.environment.catalog; focus.environment.mix | 模式与policy一致、heartbeat<lease、授权素材、音量范围 | 新会话/租约/播放；后台计时及停止音频独立 |
| review.schedule.policy; exam.mode.policy | 复习版本、合法间隔；固定卷与严格截止/禁AI不可配置 | 新周期/尝试；不改旧轮及截止 |
| material.capacity.policy | 基础容量/硬上限/对象扫描；单文件<=总容量候选关系 | 新增或扩大受限；保留读取删除导出 |
| analytics.metric.selection; analytics.report.template | 指标/模板版本及单位、投影质量；无虚构分数 | 新generation/报告，旧快照不改 |
| ai.provider.policy; ai.route.policy; ai.tool.policy; ai.prompt.policy; ai.runtime.budget; ai.context.policy | 供应商及能力证据、模型/费率、工具schema和权限、循环预算、外发授权 | 新run/报价/工具调用；撤权同步，已接受报价锁定 |
| social.room.capacity; social.match.policy; social.media.policy; social.presence.policy | 成员/在线/媒体分别计数；在线<=成员候选；媒体真实独立门；stale>=heartbeat候选 | 新准入/连接；不踢已有成员，在线状态区域必显 |
| incentive.challenge.policy; incentive.reward.policy | 已发布版本、唯一资格、库存/非现金非Token | 新参与/兑换；旧资格保留或合规冲正 |
| habit.template.selection | 模板及复发实例键 | 新采用；不造学习时长 |
| commerce.tier.offer; commerce.tier.grant; commerce.meter.policy; commerce.payment.channel; commerce.campaign.selection | 商品版本、已售承诺下限、稳定slot和scope、费率精确计量、支付证据、活动预算 | 新销售/报价/合法未来发额；追加独立grant；退款查单不受一般停用阻断 |
| content.assets.selection; content.editorial.selection | 授权素材及来源；撤权实时门 | 新读取，已撤权内容禁止继续展示 |
| notification.delivery.policy | 类别/渠道/设备/勿扰及必要通知政策 | 新投递，unknown查证 |
| operations.studio.manifest; operations.home.carousel; operations.rollout.policy | 注册组件、必达AI/在线状态/校园轮播，合成预览；稳定分流 | 新渲染；不打断会话，用户暂停/减少动效优先 |
| operations.job.retry_policy; operations.audit.retention; attachment.scan.policy | 重试副作用核验；法务/财务及墓碑保留；安全扫描不可关闭 | 新任务/上传；真实数据保留期限未核不执行 |

## 18组权益的候选合并、到期和恢复规则
有效授予按本人、时间区间[start,end)、来源与状态过滤；已售承诺及历史永久权益证据独立保留。会员层级不代表Owner权限，购买Token不代表模型资格。先解析基础与有效权益，再检查当前对象权限、能力就绪、硬安全限制、实际使用及独立钱包范围。布尔仅在同义键并集；集合按当前合法版本并集；数额默认不叠加，取max只是候选且须核定单位及范围；明示可叠加才相加；同slot月额不通过权益合并重复发。购买包不随会员到期失效。当前使用值未知不能当0，也不能出售未验证容量。

| ID | 合并候选 | 重置/到期、超额及恢复 |
|---|---|---|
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

候选有效值响应需含definition/key/version、effective_value、sources、validity、readiness、current_usage、reason、as_of；其中未知/null、不可用与超额区分。业务域最终门控，不靠前端隐藏。费率折扣（E02）属于commerce计量/报价权威，不在模型资格重复存费率。参数、权益能力可售性、跨等级策略、退款、预算、法律义务继续待核。所有验证器未实现，所有测试not_run。
