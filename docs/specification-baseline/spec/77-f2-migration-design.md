# F2 旧研时数据迁移与可逆切换设计
输入commit 75240dc66203b3d28b6ca7cf7924fa71deaddd81；实际获取server/app/models/account.py、admission.py、ai.py、attachment.py、community.py、content.py、group.py、learning.py、room.py、session.py、system.py、v3.py、workflow.py共13个源码文件，读取类、表名、关键列与唯一键；并枚举Alembic历史文件。未读真实生产数据库、未执行旧迁移、未核实每个历史版本字段实际分布。旧源码是证据而非新需求。无DDL/迁移脚本。
## 旧模型映射
| 来源文件/表 | 目标候选 | 规则/异常 |
|---|---|---|
| account.py users | principals/accounts/public_profiles/study_profiles/goal_candidates/preference_values | 旧整数ID按源owner映射；旧admin不自动变Owner，独立MFA初始化；邮箱虚拟/未验证不当可信渠道；未知目标/日期不兜底 |
| refresh_tokens、user_auth | auth_identities / auth_credentials | 实际验证来源与唯一归属核验；旧刷新令牌和会话不迁移，重新登录；未知密码哈希方案需重认证，不拷明文 |
| invite_codes、login_logs、user_error_types | auth_admission_grants、security_events、personal_tags | 邀请用途核对/重新签发；日志脱敏保留期待核；错因别名/重复需映射 |
| learning_records、learning_operations、learning_changes | planning/focus/review/profile typed entities；legacy_id_maps | 按真实record类型及JSON schema解析；不能照搬通用表；旧游标及幂等作用域不直接复用；未识别类型隔离 |
| session.py session_facts、timer_leases | focus_sessions/fact_versions/intervals/legacy_duration_estimates | SessionFact与learning record按(user_id,record_id)对账，不双算；真实有效区间及暂停证据不足只迁历史估计；旧租约不迁，重新获取epoch |
| v3_cloze_cards | cloze_cards/versions/blanks | 原文、多个空位解析；旧调度仅真实证据映射，缺历史不造结算 |
| v3_paper_scores | papers/versions/exam_attempts/score_versions | 年/科目/一二刷不等于卷身份；来源与满分未知独立；旧录分非在线严格模考 |
| v3_star_events/rewards/redemptions | star_accounts/ledger、reward_versions/redemptions | 对账收入、消费、历史承诺及异常；不能按新规则重新发奖，不因负差强制负余额 |
| v3_focus_reviews、leave_passes、checkins、highlights、quick_task_slots、bio_clock_checks | reflections/habit events/个人工具及计划偏好 | 逐字段实际语义待核；亮点/作息/快捷槽单独保留映射候选，不静默删除；打卡不造时长 |
| v3_admission_profiles、v3_admission_choices | admission_scenarios/transfer_watchlist | 旧5:5规则只作为自定义历史模拟；不得冒充官方状态 |
| attachments、schools、deleted_builtin_schools | objects/references、institutions/vision_boards/preferences | 真实文件hash、授权与owner；公共/私有分离，旧隐藏标记不删公共事实 |
| ai_conversations、ai_messages | ai_conversations/branches/messages | 旧消息来源/时间/文本保留，未知run不制造供应商记录或成功结算 |
| user_ai_keys、ai_usage_daily、ai_model_cache | 隔离处置；历史用量证据/成本未知 | BYOK密钥不复制到Owner配置、不进入日志；旧次数不能换算个人Token余额；模型缓存重建 |
| rooms/room_members/room_presence/room_join_applies/room_messages/room_goals | rooms/memberships/join_requests/social_messages/room_goals | 只迁证实资格与历史可读范围；旧presence/媒体/席位不迁；在线状态重新计算 |
| study_groups/study_group_members/group_invites/group_applies | 退役保留档案/异常登记 | 旧全站小组不恢复，不扩大授权，用户显式采纳新房关系 |
| time_nodes、official_events | personal_milestones/catalog_events | 官方与估计/自定义分离，来源不明标未知，旧默认日期不作官方 |
| posts/comments/inspirations | publications/versions/comments/审核 | 励志投稿和展示候选保留；待审或来源不足不自动公开；旧弹幕视觉待确认 |
| resources/resource_likes/resource_favorites | materials/content/publications/reactions/favorites | 公开版本需证明审核及授权；私人笔记不入公开 |
| system_config、transient_states、announcements | config_versions/release_bundles/editorial_versions | 旧配置映射白名单，未知key隔离；不恢复运行态；有效manifest核验 |
| feature_requests、user_feature_grants、vip_until/vip_permanent | work_items/entitlement_grants/历史承诺证据 | VIP免审不继承；永久承诺需人工核定，不能自动按月Token折算；只迁真实已购权益 |
| messages/email_jobs/audit_logs | notifications/deliveries/audit_events | 旧投递不重发，审计最小化与留存核验，未知不造送达 |
| device_presence、ai_task_imports | 不迁活跃状态；任务来源/回执证据 | 已导入任务避免重复，旧草稿不自动执行 |
## 映射与质量
旧主键不能跨表/owner重用；legacy_id_maps以source_system+source_table+source_owner_key+source_pk+target_kind+target_subkey唯一；同源拆多个同kind目标使用固定规则生成稳定子键，单一映射用明确固定值；多个源合并同一事实须保留各自映射及独立证据。子键生成算法和真实数据验证待核，禁止不确定重复。保留来源hash、映射版本、源快照水位、源行数与结果；迁移版本改变不自动生成新ID。发现不同owner同ID、空邮箱、重复第三方、损坏JSON、缺附件、时间不明、负星光差、未知永久权益、旧公共授权缺证据，写migration_exceptions，未解决P0不切换。旧密码、密钥、token不出受限快照；目标用最小字段。
## 迁移阶段和回滚
M0盘点：生产只读快照、schema revision、对象清单、字符集、UTC/本地时间证据、数据权利墓碑；明确历史会员承诺。M1映射设计：字段转换规则与拒绝原因、ID稳定映射、授权策略、未知标签。M2隔离dry-run A：创建影子环境（实际执行需后续授权），依赖顺序identity→profile/catalog→planning/focus/review/exam/material→social/content/incentive→AI/商业历史证据→operations/投影；循环FK采用分阶段引用补齐；所有真实支付/通知/AI关闭。M3对账：源目标按owner/类型、时间、金额/星光/次数、附件hash、公开授权、孤儿记录、唯一键及异常；报告不能以总数相等掩盖错owner。M4 dry-run B：同快照同映射重复运行，比较ID/哈希/聚合/异常差异；应无非预期变化，新增/删除事件单独核对。M5停写窗口与增量：明确最终水位、旧端写权关闭、同步/租约失效，完成增量对账；真实用户认证重建。M6切换：只在P0清零及Owner批准后变更读写路由；初始生产观察与事件对账。M7回滚：未有新写可退路由；已有新写/支付则先停止相关新增、保存新事实、反向迁移/合并并核对，不直接恢复旧库覆盖新事实。保留不可变源备份及受控销毁期限待核。
## 验收门
生产数据量/真实schema、实际身份/支付供应商、历史承诺/附件授权、旧端IndexedDB未同步数据、旧时间规则与备份保留均未验证。旧本地待同步只经本人导入预览，不能自动变可信在线/竞争事实。无真实快照不提供迁移成功率、工期或容量数值。
