# 08 系统架构与领域数据模型

## ARC-01 候选技术方案
模块化单体为主：Vue3+TypeScript+Vite 用户端和 Owner 两独立入口（可同 monorepo）；FastAPI+Pydantic+SQLAlchemy+Alembic；PostgreSQL 作为生产事务事实源；Redis 仅缓存、限流、租约辅助、队列通知（关键事实不只存Redis）；IndexedDB 用户分库 + outbox；S3兼容对象存储或受控本地持久化；Nginx HTTPS；后台 worker 处理 outbox、支付对账、周期发放、通知、导出、备份。选型属 D08，开发前做依赖/部署验证；不要为架构展示强上 Kubernetes、Kafka、微服务、向量库、服务网格。小规模可一台服务器部署，数据库和对象存储独立持久卷与异地备份；规模到明确瓶颈才拆分。

建议仓库结构：
```
apps/user-web/          # 用户交互，按领域组织
apps/owner-web/         # 管理交互，不复用用户认证上下文
packages/ui/            # 共享设计系统、组件
packages/contracts/     # OpenAPI/JSON Schema/生成类型
server/app/domains/     # identity, learning, review, social, content, commerce, ai, operations
server/app/platform/    # auth, db, outbox, audit, config, storage, metrics
server/app/entrypoints/ # http, worker, cli
server/migrations/
tests/{unit,integration,contract,e2e,security,load,migration}/
spec/                  # 唯一基线、ADR、验收矩阵
deploy/                # 组合部署、备份、回滚、运行手册
```
每领域拥有 domain/application/infrastructure/interface，HTTP、AI工具、后台、同步命令都通过同一 application service，领域只依赖稳定接口；不在路由/组件复制业务规则。核心事务同库原子提交；跨域 side effect 用 transactional outbox + 幂等 consumer。支付或外部模型网络请求禁止持有 DB 长事务；先存 intent/lease 后执行再结算。投影可重建，不直接编辑。跨域外键及删除策略明确，不能用任意 JSON 吞掉所有约束。接口由 OpenAPI 生成前端类型，schema 变更有兼容策略。

## ARC-02 逻辑表契约（非直接执行 DDL；开发须补字段类型/FK/索引及迁移）
通用列：id（UUID/ULID候选，生成规则统一）、created_at/updated_at UTC、revision bigint、owner_id（私有域）、deleted_at/tombstone（可同步实体）；金融金额 bigint 分，额度 bigint，时间秒整数，日期 DATE，正文 Unicode TEXT。不可变事件无通用更新/删除接口。严禁跨用户关联；复合 FK 或应用事务+测试确保同 owner。唯一键是最小规范，不代表完整索引。
| 域 | 表 | 核心字段及约束 |
|---|---|---|
| identity | users, credentials, user_sessions, devices | email/phone 归一唯一；password_hash；session audience、revoked_at、refresh family；device owner |
| identity | admin_principals, roles, permissions, role_bindings | 后台独立主体；unique principal-role-scope；权限版本 |
| learning | goals, subjects, exam_nodes, learning_preferences | owner、stage、date/source、sort；(owner,id) 关联；删除科目不损历史 |
| learning | tasks, task_events, plans, plan_items | owner、subject、status、criteria、due、estimate、source_ref、revision；命令事件唯一 |
| learning | focus_sessions, focus_pauses, timer_leases | UTC有效区间、accepted seconds、trust/conflict、档案时区及归日版本、fencing token；one lease/user；日切片为投影，legacy study_date独立；暂停区间不重叠 |
| review | mistakes, mistake_attachments, review_policies, review_events | 原图引用、掌握状态、due、policy_version；unique scheduled occurrence outcome |
| review | papers, paper_items, paper_attempts, attempt_scores, cloze_cards | total/score非负且≤max，unique attempt/item；历史尝试不可覆盖 |
| incentive / habit | reward_events, reward_items, redemptions, checkins, leave_passes | 积分独立、幂等来源；不混AI/钱；unique user/date checkin |
| social | rooms, room_members, room_applications, share_consents | unique room/user member；room visibility、容量；scope/version/revocation；邀请哈希、有效期 |
| social | presence_sessions, room_messages, room_goals | per device/presence lease，expires；留言作者与房间关系；排行投影非事实 |
| content | posts, comments, resources, resource_versions, moderation_cases, favorites, likes | 作者归属、发布指针、审核状态、approved_revision；(user,resource) 唯一；评论深度 |
| content | attachments, attachment_links, schools_catalog, personal_schools, inspirations | 对象哈希、用途/ACL、状态、业务引用；私有文件不裸URL |
| ai | providers, provider_secrets, models, model_policy_versions, tool_registry, prompt_versions | encrypted secret_ref；模型能力/限额；只发布通过验证版本 |
| ai | conversations, messages, ai_runs, provider_attempts, tool_calls, run_events | user/owner principal + audience；request_hash、usage、policy version、seq；unique run/seq、run/attempt_no |
| ai | proposals, proposal_items, confirmations | actor、risk、payload_hash、expires、expected_revisions、status；unique proposal/version confirmation |
| commerce | sku_versions, entitlement_definitions, subscriptions, subscription_cycles, entitlement_grants | SKU版本、周期锚点、权益独立；unique sub/cycle_start |
| commerce | orders, payment_transactions, payment_events, refunds | quote snapshot、amount/currency；unique provider event/txn；退款累计不超已付款 |
| commerce | wallets, quota_buckets, ledger_events, reservations | principal=user；bucket scope_version/eligible_meter_keys/route_class，原子范围分配；available,reserved≥0；unique scope/idempotency；余额投影与事件可对账 |
| commerce | ai_usage_records, settlement_receipts, reconciliation_cases | 原始用量与平台额度、owner/user、exact/estimated/unknown；unique run settlement |
| operations | segments, config_schemas, config_versions, releases, campaigns, campaign_reservations | 发布状态、版本、窗口、优先级、受众、budget；引用不可变版本 |
| platform | sync_operations, change_events, device_cursors, outbox_events, consumer_receipts | unique owner/device op_id（或 owner/op_id）；commit有序游标；unique consumer/event_id |
| platform | notifications, delivery_jobs, audit_events, data_requests, backup_jobs | 任务状态/重试、actor/target/reason/before-after脱敏、trace_id；敏感访问审计 |

领域所有权：learning 拥有任务、专注事实；review 拥有复习、错题及正式复习结算；exam 拥有试卷、尝试、评分；material 拥有私人资料及卡组，卡复习引用review；incentive 拥有挑战及星光；habit 拥有习惯事实；commerce 拥有余额/支付/权益；ai 拥有 run/草稿而不拥有正式任务；operations 拥有发布规则而不直接写账本；content 拥有审核版本；social 拥有共享关系而非学习数据；identity 拥有主体和会话。统计与 Owner 报表以事件/事实生成可复算投影，异步滞后明确标注。

## ARC-03 事务与状态机边界
- task 命令：锁任务或 CAS expected_revision，写任务+事件+change+outbox 一事务；AI确认批量操作默认全原子，若产品明确允许部分成功则每项独立幂等并回执，不宣称全成功。
- 计时：online lease fencing 与 accepted focus fact 验证一事务；重叠冲突标记并重算投影；同步不得绕过租约与冲突规则。
- AI：authorize/reserve/run 一事务，供应商执行不持锁；usage+settle+release+receipt 原子；外部未知状态留 reconciliation，不盲重试。
- 支付：验证 callback 存 inbox 及状态迁移+outbox；履约事务发放权益/桶与 fulfillment；退款独立执行，核验真实结果才冲正。
- 配置：发布版本及 outbox 同事务；策略读取以服务器有效版本和时钟为权威，缓存不可成为第二事实。
- 共享：撤销与授权版本递增，查询与短期签名/附件权限检查共享 epoch；变更事件通知清除缓存。

## ARC-04 事件与保留
事件标准：event_id, type, schema_version, aggregate_id, aggregate_revision, principal, occurred_at, trace_id, payload（最少数据）。典型 TaskCreated, FocusCompleted, ReviewRecorded, PaymentVerified, QuotaGranted, AiRunSettled, ConfigPublished, SharingRevoked。consumer 去重，失败指数重试→dead letter→可受权重放，不能重放产生额外权益。同步游标需按提交可见顺序分配，避免仅按数据库 sequence 分配导致乱序事务漏变更；可用每owner事务串行 change_seq 或提交有序 CDC 设计。事件保留与删除请求、财务法定保留例外协调，具体期限见安全规范待确认。

AUTH-D01–08 补充：正式用户、认证身份、凭据、会话与后台主体分离；邮箱、手机及第三方身份不是主键。游客业务边界已批准，具体引导表结构见专题候选稿；不得以浏览器 guest ID 作为正式用户主体。

配置控制平面与业务数据面分离；Product Studio 的 manifest、registry、release、preview、preference 逻辑契约见17，复用已有配置版本模型，不另造第二套系统配置。账号恢复复用认证域实体，见18；字段级ERD待冻结。


Academic Hub 候选实体详见 [20](20-r0-04-academic-catalog.md)、[21](21-r0-04-knowledge.md)。既有 schools_catalog 映射到公共机构目录，personal_schools 为个人引用/收藏，不另建重复事实源；最终ERD确认。

R0-05 计划、任务、排期、事件等逻辑实体见23，不能直接作为冻结物理表。

R0-06 逻辑实体、fence、原子结算、区间及版本契约候选见26/27；暂未冻结物理ERD。

R0-07个人题目、错题、答案版本、复习occurrence/attempt及附件生命周期见30/31；媒体资源与计时事实独立见29。候选逻辑实体不代表物理表已冻结。


---

## R0-08 逻辑模型（Proposed）
现行64所有权：exam拥有试卷、考试尝试及评分；review拥有错题及正式复习轮；material拥有私人资料、卡片及笔记；content拥有公开版本；social拥有共享授权；attachment拥有对象字节；focus拥有唯一计时事实。33–34列候选实体及接口，正式ERD待核定；独立数据所有权和不可变历史快照。

## R0-09（Proposed）
analytics只读指标定义及可重建投影，不拥有事实；消费各领域事务outbox，按事件幂等、revision、防乱序；快照、水位及重建generation见36–38。

## R0-10（Proposed）
ai域拥有conversation/message/run/attempt/tool invocation/proposal/event stream/usage observation；commerce拥有钱包及receipt，业务域拥有事实和写命令；Owner控制面拥有配置版本，credential保管与适配器隔离。39–41规定租约epoch、幂等、outbox、重放及接口候选。

## v2.4 领域所有权修订
上表是早期逻辑实体示意，不是完整物理ERD。60的所有权与领域合同映射用于后续设计，补齐catalog/profile、exam、material、habit、incentive、授权及发布的版本实体。禁止用早期goals、study_date、通用bucket等简写覆盖后续已批准规则。候选模块可同库部署，边界不等于微服务。

## v2.5 F1候选合同入口
63架构ADR、64领域所有权、65状态机、66命令及事件、67不变量与P0协议。旧实体清单仅作初步逻辑示意；F2须核对全部候选ADR批准、字段/索引/外键/事务及迁移。不得据早期简表直接生成数据库。

## v2.6 F2字段合同
ENG-D01–06已批准。69–75按64领域细化字段、关系和访问模式；76定义事务与锁约束；77迁移设计；78结构复核及准入。旧简表不再作为并列数据模型。
