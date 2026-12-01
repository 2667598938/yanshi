# F3 第二轮接口补齐（v2.7.1候选）
输入7f52820ac13a44ecea616f4fbc1c144cd254ccc6。本卷补充原212个HTTP操作，不替代旧合同。全部未实现、未冻结；F0及未决商业参数保留。不是每表CRUD。列表DTO为明确投影、当前授权及游标；写命令幂等，所有派生值服务端生成。

| operationId | 路径 | audience | F2实体 | 约束 |
|---|---|---|---|---|
| identity.legal.list | GET /auth/legal-documents | P | legal_documents | 当前已发布协议；content_ref需经授权解析而非裸存储路径 |
| identity.owner.admission.list | GET /owner/auth/admission-grants | O | auth_admission_grants | 仅脱敏准入资格，不输出code_digest |
| identity.owner.roles.list | GET /owner/roles | O | roles | 独立后台权限 |
| identity.owner.permissions.list | GET /owner/permissions | O | permissions | 注册权限不等于已授权 |
| identity.owner.role_permissions.list | GET /owner/roles/{role_id}/permissions | O | role_permissions | 仅受权角色范围 |
| identity.owner.role_grants.list | GET /owner/role-grants | O | role_grants | 委派治理，高风险写未核关闭 |
| profile.tags.list | GET /me/tags | U | personal_tags | 仅本人 |
| profile.tag.create | POST /me/tags | U | personal_tags | 规范化名称服务端生成；不改公共目录 |
| catalog.sources.list | GET /owner/catalog/sources | O | sources | 来源和授权分离，禁止secret URI |
| review.books.list | GET /mistake-books | U | mistake_books | 本人 |
| review.book.create | POST /mistake-books | U | mistake_books | 同档案 |
| review.book.item.add | POST /mistake-books/{book_id}/items | U | mistake_book_items | 关系唯一，不复制错题 |
| review.policies.list | GET /review/policies | U | review_policy_versions | 仅可用政策，实际间隔配置待核 |
| exam.paper.sections | GET /paper-versions/{version_id}/sections | U | paper_sections | 固定版本题组；选做规则另注册，不返回参考答案 |
| exam.combination.create | POST /exam-combinations | U | exam_combinations | 同档案 |
| exam.combination.item.add | POST /exam-combinations/{combination_id}/items | U | exam_combination_items | 同尝试不重复，成绩可比性独立 |
| material.reading_position.set | POST /materials/{material_id}/reading-position | U | reading_positions | 仅PDF页定位子集，其他locator另核；不计时长 |
| material.favorite.add | POST /materials/{material_id}/favorite | U | material_favorites | 本人材料收藏不扩大授权 |
| material.decks.list | GET /card-decks | U | card_decks | 本人 |
| material.deck.create | POST /card-decks | U | card_decks | 本人 |
| material.deck.item.add | POST /card-decks/{deck_id}/items | U | card_deck_items | 卡组引用，不复制调度 |
| analytics.diagnostic.dismiss | POST /diagnostics/{diagnostic_id}/dismiss | U | diagnostic_observations | 关闭提示不修改指标 |
| social.match.get | GET /match-preferences | U | match_preferences | 自愿；字段及匹配规则未核不启用 |
| social.match.disable | POST /match-preferences/disable | U | match_preferences | 撤销匹配许可 |
| social.room.transfer.request | POST /rooms/{room_id}/transfer | U | room_transfer_requests | 房主发起，仍保留旧房主 |
| social.room.transfer.accept | POST /room-transfers/{request_id}/accept | U | room_transfer_requests | 受邀方确认，原子切换房主 |
| social.message.read | POST /message-threads/{thread_id}/read | U | message_reads | 单调游标，已读可关闭 |
| social.room.goal.create | POST /rooms/{room_id}/goals | U | room_goals | 本人共学目标，不造时长 |
| content.assets.list | GET /content/assets | P | asset_catalog | 只已核授权的可见素材；下载权限独立 |
| content.asset_collections.list | GET /content/asset-collections | P | asset_collections | 首页校园风景与声音可配置 |
| content.asset_collection.items | GET /content/asset-collections/{collection_id}/items | P | asset_collection_items | 过滤撤权素材 |
| content.editorial.list | GET /content/editorial | P | editorial_versions | 仅发布授权内容，来源未知不乱署名 |
| habit.list | GET /habits | U | habits | 本人 |
| habit.versions.list | GET /habits/{habit_id}/versions | U | habit_versions | 规则schema未冻结；只读元数据 |
| incentive.personal_rewards.list | GET /personal-rewards | U | personal_rewards | 私人自定义激励 |
| incentive.personal_reward.create | POST /personal-rewards | U | personal_rewards | 不承诺平台奖品 |
| commerce.owner.tiers.list | GET /owner/commerce/tiers | O | membership_tiers | 已付承诺独立 |
| commerce.owner.grant_policies.list | GET /owner/commerce/tier-versions/{version_id}/grant-policies | O | tier_grant_policies | 稳定slot；金额/期限待核，不执行发额 |
| commerce.owner.statements.list | GET /owner/commerce/statements | O | channel_statement_rows | 财务最小权限，不代替实时查单 |
| operations.segments.list | GET /owner/segments | O | segments | 不输出敏感分群明细 |
| operations.templates.list | GET /templates | U | template_versions | 只已发布，模板载荷待注册 |
| operations.incidents.list | GET /owner/incidents | O | incident_records | 未知非健康 |
| notification.reminders.list | GET /me/reminders | U | reminder_jobs | 本人，渠道送达另查 |
| operations.migration.runs | GET /owner/migration-runs | O | migration_runs | 只读演练记录；禁止直接执行迁移 |
| operations.migration.exceptions | GET /owner/migration-runs/{run_id}/exceptions | O | migration_exceptions | 不返回旧用户主键或证据正文 |

## 内部及阻断合同（不暴露HTTP）
| command | F2表 | 守卫 |
|---|---|---|
| catalog.import.validate | institution_identifiers,departments,offerings | 核验稳定身份、前导0及发布证据；与catalog_import_jobs同域 |
| profile.milestone.template.apply | milestone_template_adoptions | 预览后唯一实例键 |
| planning.task.split | obligation_parts | 原承诺分母不丢；拆分预览及CAS，HTTP细化待补 |
| exam.paper.render | paper_item_images | 固定卷授权过滤，不返回物理对象路径 |
| review.cloze.settle | cloze_attempt_parts | 整卡唯一结算与分空证据同事务 |
| ai.tool.register_release | ai_tool_versions,ai_prompt_versions | 注册schema、版本发布；未核不开放工具 |
| ai.tool.invoke | ai_tool_invocations | 工具参数终态校验，最小授权和幂等 |
| ai.usage.observe | ai_usage_observations | 可靠观察值，不直接扣费 |
| ai.quality.evaluate | ai_quality_cases | 真实fixture及结果，不用私密原文 |
| social.media.authorize | media_grants | 媒体独立发布门默认关闭 |
| habit.materialize | habit_versions,habits | 规则版本及唯一occurrence；不造时长 |
| commerce.referral.qualify | referral_attributions | 单层归因与真实资格；规则待核 |

## 新事件候选
- PersonalTagCreated：profile.tag.create → personal_tags；核心引用及版本，业务专门载荷待冻结。
- MistakeBookCreated：review.book.create → mistake_books；核心引用及版本，业务专门载荷待冻结。
- MistakeBookItemAdded：review.book.item.add → mistake_book_items；核心引用及版本，业务专门载荷待冻结。
- ExamCombinationCreated：exam.combination.create → exam_combinations；核心引用及版本，业务专门载荷待冻结。
- ExamCombinationItemAdded：exam.combination.item.add → exam_combination_items；核心引用及版本，业务专门载荷待冻结。
- ReadingPositionUpdated：material.reading_position.set → reading_positions；核心引用及版本，业务专门载荷待冻结。
- MaterialFavorited：material.favorite.add → material_favorites；核心引用及版本，业务专门载荷待冻结。
- CardDeckCreated：material.deck.create → card_decks；核心引用及版本，业务专门载荷待冻结。
- CardDeckItemAdded：material.deck.item.add → card_deck_items；核心引用及版本，业务专门载荷待冻结。
- DiagnosticDismissed：analytics.diagnostic.dismiss → diagnostic_observations；核心引用及版本，业务专门载荷待冻结。
- MatchPreferenceDisabled：social.match.disable → match_preferences；核心引用及版本，业务专门载荷待冻结。
- RoomTransferRequested：social.room.transfer.request → room_transfer_requests；核心引用及版本，业务专门载荷待冻结。
- RoomTransferAccepted：social.room.transfer.accept → room_transfer_requests；核心引用及版本，业务专门载荷待冻结。
- MessageReadCursorAdvanced：social.message.read → message_reads；核心引用及版本，业务专门载荷待冻结。
- RoomGoalCreated：social.room.goal.create → room_goals；核心引用及版本，业务专门载荷待冻结。
- PersonalRewardCreated：incentive.personal_reward.create → personal_rewards；核心引用及版本，业务专门载荷待冻结。

[补充OpenAPI](../contracts/openapi-f3-supplement.json) · [事件Schema](../contracts/supplement-events.schema.json)

## 统一事件信封勘误
补充事件采用84同一信封（aggregate_kind、correlation/causation、owner_scope_ref等），事件名改为已发生事实；统一收录于domain-events.schema.json；补充分卷仅为同一集合子集。新Owner实时票据POST /owner/realtime/tickets，独立audience与role_grants；F0/票据阻断保持。
