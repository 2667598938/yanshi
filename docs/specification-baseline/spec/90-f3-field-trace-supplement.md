# F3 第二轮字段来源及53项差距处置
从F2六卷读取295实体并校验新投影字段存在；以下仅为新增操作映射，旧212操作的完整字段级DTO溯源仍未完成。请求中与同名DB列一致不意味着允许直接写列；CAS、路径关联、actor、规范化、derived及权限依赖业务命令。列表结果所有字段按当前授权投影。

| operation | 位置 | DTO字段 | F2字段或来源 | 守卫 |
|---|---|---|---|---|
| identity.legal.list | response | id | legal_documents.id | 授权投影；不等于原始ORM序列化 |
| identity.legal.list | response | document_key | legal_documents.document_key | 授权投影；不等于原始ORM序列化 |
| identity.legal.list | response | version | legal_documents.version | 授权投影；不等于原始ORM序列化 |
| identity.legal.list | response | content_ref | legal_documents.content_ref | 授权投影；不等于原始ORM序列化 |
| identity.legal.list | response | published_at | legal_documents.published_at | 授权投影；不等于原始ORM序列化 |
| identity.owner.admission.list | response | id | auth_admission_grants.id | 授权投影；不等于原始ORM序列化 |
| identity.owner.admission.list | response | kind | auth_admission_grants.kind | 授权投影；不等于原始ORM序列化 |
| identity.owner.admission.list | response | max_uses | auth_admission_grants.max_uses | 授权投影；不等于原始ORM序列化 |
| identity.owner.admission.list | response | used_count | auth_admission_grants.used_count | 授权投影；不等于原始ORM序列化 |
| identity.owner.admission.list | response | expires_at | auth_admission_grants.expires_at | 授权投影；不等于原始ORM序列化 |
| identity.owner.admission.list | response | status | auth_admission_grants.status | 授权投影；不等于原始ORM序列化 |
| identity.owner.roles.list | response | id | roles.id | 授权投影；不等于原始ORM序列化 |
| identity.owner.roles.list | response | role_key | roles.role_key | 授权投影；不等于原始ORM序列化 |
| identity.owner.roles.list | response | audience | roles.audience | 授权投影；不等于原始ORM序列化 |
| identity.owner.roles.list | response | status | roles.status | 授权投影；不等于原始ORM序列化 |
| identity.owner.permissions.list | response | id | permissions.id | 授权投影；不等于原始ORM序列化 |
| identity.owner.permissions.list | response | permission_key | permissions.permission_key | 授权投影；不等于原始ORM序列化 |
| identity.owner.permissions.list | response | resource_type | permissions.resource_type | 授权投影；不等于原始ORM序列化 |
| identity.owner.permissions.list | response | action_key | permissions.action_key | 授权投影；不等于原始ORM序列化 |
| identity.owner.permissions.list | response | risk_level | permissions.risk_level | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_permissions.list | response | id | role_permissions.id | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_permissions.list | response | role_id | role_permissions.role_id | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_permissions.list | response | permission_id | role_permissions.permission_id | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_permissions.list | path | role_id | 关联资源ID；需按role_permissions的FK或聚合归属验证 | 非独立授权凭证 |
| identity.owner.role_grants.list | response | id | role_grants.id | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_grants.list | response | principal_id | role_grants.principal_id | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_grants.list | response | role_id | role_grants.role_id | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_grants.list | response | valid_from | role_grants.valid_from | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_grants.list | response | expires_at | role_grants.expires_at | 授权投影；不等于原始ORM序列化 |
| identity.owner.role_grants.list | response | revoked_at | role_grants.revoked_at | 授权投影；不等于原始ORM序列化 |
| profile.tags.list | response | id | personal_tags.id | 授权投影；不等于原始ORM序列化 |
| profile.tags.list | response | profile_id | personal_tags.profile_id | 授权投影；不等于原始ORM序列化 |
| profile.tags.list | response | kind | personal_tags.kind | 授权投影；不等于原始ORM序列化 |
| profile.tags.list | response | name | personal_tags.name | 授权投影；不等于原始ORM序列化 |
| profile.tags.list | response | status | personal_tags.status | 授权投影；不等于原始ORM序列化 |
| profile.tags.list | response | revision | personal_tags.revision | 授权投影；不等于原始ORM序列化 |
| profile.tag.create | response | id | personal_tags.id | 授权投影；不等于原始ORM序列化 |
| profile.tag.create | response | revision | personal_tags.revision | 授权投影；不等于原始ORM序列化 |
| profile.tag.create | response | status | personal_tags.status | 授权投影；不等于原始ORM序列化 |
| profile.tag.create | request | profile_id | personal_tags.profile_id | 服务端当前主体及版本核验 |
| profile.tag.create | request | kind | personal_tags.kind | 服务端当前主体及版本核验 |
| profile.tag.create | request | name | personal_tags.name | 服务端当前主体及版本核验 |
| catalog.sources.list | response | id | sources.id | 授权投影；不等于原始ORM序列化 |
| catalog.sources.list | response | source_key | sources.source_key | 授权投影；不等于原始ORM序列化 |
| catalog.sources.list | response | uri | sources.uri | 授权投影；不等于原始ORM序列化 |
| catalog.sources.list | response | publisher | sources.publisher | 授权投影；不等于原始ORM序列化 |
| catalog.sources.list | response | license_state | sources.license_state | 授权投影；不等于原始ORM序列化 |
| catalog.sources.list | response | status | sources.status | 授权投影；不等于原始ORM序列化 |
| review.books.list | response | id | mistake_books.id | 授权投影；不等于原始ORM序列化 |
| review.books.list | response | profile_id | mistake_books.profile_id | 授权投影；不等于原始ORM序列化 |
| review.books.list | response | title | mistake_books.title | 授权投影；不等于原始ORM序列化 |
| review.books.list | response | state | mistake_books.state | 授权投影；不等于原始ORM序列化 |
| review.books.list | response | revision | mistake_books.revision | 授权投影；不等于原始ORM序列化 |
| review.book.create | response | id | mistake_books.id | 授权投影；不等于原始ORM序列化 |
| review.book.create | response | revision | mistake_books.revision | 授权投影；不等于原始ORM序列化 |
| review.book.create | response | state | mistake_books.state | 授权投影；不等于原始ORM序列化 |
| review.book.create | request | profile_id | mistake_books.profile_id | 服务端当前主体及版本核验 |
| review.book.create | request | title | mistake_books.title | 服务端当前主体及版本核验 |
| review.book.item.add | response | id | mistake_book_items.id | 授权投影；不等于原始ORM序列化 |
| review.book.item.add | response | book_id | mistake_book_items.book_id | 授权投影；不等于原始ORM序列化 |
| review.book.item.add | response | entry_id | mistake_book_items.entry_id | 授权投影；不等于原始ORM序列化 |
| review.book.item.add | request | entry_id | mistake_book_items.entry_id | 服务端当前主体及版本核验 |
| review.book.item.add | path | book_id | 关联资源ID；需按mistake_book_items的FK或聚合归属验证 | 非独立授权凭证 |
| review.policies.list | response | id | review_policy_versions.id | 授权投影；不等于原始ORM序列化 |
| review.policies.list | response | policy_key | review_policy_versions.policy_key | 授权投影；不等于原始ORM序列化 |
| review.policies.list | response | version | review_policy_versions.version | 授权投影；不等于原始ORM序列化 |
| review.policies.list | response | algorithm | review_policy_versions.algorithm | 授权投影；不等于原始ORM序列化 |
| review.policies.list | response | status | review_policy_versions.status | 授权投影；不等于原始ORM序列化 |
| exam.paper.sections | response | id | paper_sections.id | 授权投影；不等于原始ORM序列化 |
| exam.paper.sections | response | title | paper_sections.title | 授权投影；不等于原始ORM序列化 |
| exam.paper.sections | response | ordinal | paper_sections.ordinal | 授权投影；不等于原始ORM序列化 |
| exam.paper.sections | path | version_id | 关联资源ID；需按paper_sections的FK或聚合归属验证 | 非独立授权凭证 |
| exam.combination.create | response | id | exam_combinations.id | 授权投影；不等于原始ORM序列化 |
| exam.combination.create | response | revision | exam_combinations.revision | 授权投影；不等于原始ORM序列化 |
| exam.combination.create | response | state | exam_combinations.state | 授权投影；不等于原始ORM序列化 |
| exam.combination.create | request | profile_id | exam_combinations.profile_id | 服务端当前主体及版本核验 |
| exam.combination.create | request | title | exam_combinations.title | 服务端当前主体及版本核验 |
| exam.combination.item.add | response | id | exam_combination_items.id | 授权投影；不等于原始ORM序列化 |
| exam.combination.item.add | response | combination_id | exam_combination_items.combination_id | 授权投影；不等于原始ORM序列化 |
| exam.combination.item.add | response | attempt_id | exam_combination_items.attempt_id | 授权投影；不等于原始ORM序列化 |
| exam.combination.item.add | request | attempt_id | exam_combination_items.attempt_id | 服务端当前主体及版本核验 |
| exam.combination.item.add | path | combination_id | 关联资源ID；需按exam_combination_items的FK或聚合归属验证 | 非独立授权凭证 |
| material.reading_position.set | response | id | reading_positions.id | 授权投影；不等于原始ORM序列化 |
| material.reading_position.set | response | revision | reading_positions.revision | 授权投影；不等于原始ORM序列化 |
| material.reading_position.set | response | updated_at | reading_positions.updated_at | 授权投影；不等于原始ORM序列化 |
| material.reading_position.set | request | version_id | reading_positions.version_id | 服务端当前主体及版本核验 |
| material.reading_position.set | request | page | 命令守卫/关联目标 | 服务端当前主体及版本核验 |
| material.reading_position.set | request | expected_revision | reading_positions.revision 或聚合CAS | 服务端当前主体及版本核验 |
| material.reading_position.set | path | material_id | 关联资源ID；需按reading_positions的FK或聚合归属验证 | 非独立授权凭证 |
| material.favorite.add | response | id | material_favorites.id | 授权投影；不等于原始ORM序列化 |
| material.favorite.add | response | material_id | material_favorites.material_id | 授权投影；不等于原始ORM序列化 |
| material.favorite.add | path | material_id | 关联资源ID；需按material_favorites的FK或聚合归属验证 | 非独立授权凭证 |
| material.decks.list | response | id | card_decks.id | 授权投影；不等于原始ORM序列化 |
| material.decks.list | response | title | card_decks.title | 授权投影；不等于原始ORM序列化 |
| material.decks.list | response | state | card_decks.state | 授权投影；不等于原始ORM序列化 |
| material.decks.list | response | revision | card_decks.revision | 授权投影；不等于原始ORM序列化 |
| material.deck.create | response | id | card_decks.id | 授权投影；不等于原始ORM序列化 |
| material.deck.create | response | revision | card_decks.revision | 授权投影；不等于原始ORM序列化 |
| material.deck.create | response | state | card_decks.state | 授权投影；不等于原始ORM序列化 |
| material.deck.create | request | title | card_decks.title | 服务端当前主体及版本核验 |
| material.deck.item.add | response | id | card_deck_items.id | 授权投影；不等于原始ORM序列化 |
| material.deck.item.add | response | deck_id | card_deck_items.deck_id | 授权投影；不等于原始ORM序列化 |
| material.deck.item.add | response | card_id | card_deck_items.card_id | 授权投影；不等于原始ORM序列化 |
| material.deck.item.add | request | card_id | card_deck_items.card_id | 服务端当前主体及版本核验 |
| material.deck.item.add | path | deck_id | 关联资源ID；需按card_deck_items的FK或聚合归属验证 | 非独立授权凭证 |
| analytics.diagnostic.dismiss | response | id | diagnostic_observations.id | 授权投影；不等于原始ORM序列化 |
| analytics.diagnostic.dismiss | response | dismissed_at | diagnostic_observations.dismissed_at | 授权投影；不等于原始ORM序列化 |
| analytics.diagnostic.dismiss | response | revision | diagnostic_observations.revision | 授权投影；不等于原始ORM序列化 |
| analytics.diagnostic.dismiss | request | expected_revision | diagnostic_observations.revision 或聚合CAS | 服务端当前主体及版本核验 |
| analytics.diagnostic.dismiss | path | diagnostic_id | 关联资源ID；需按diagnostic_observations的FK或聚合归属验证 | 非独立授权凭证 |
| social.match.get | response | id | match_preferences.id | 授权投影；不等于原始ORM序列化 |
| social.match.get | response | enabled | match_preferences.enabled | 授权投影；不等于原始ORM序列化 |
| social.match.get | response | revision | match_preferences.revision | 授权投影；不等于原始ORM序列化 |
| social.match.disable | response | id | match_preferences.id | 授权投影；不等于原始ORM序列化 |
| social.match.disable | response | enabled | match_preferences.enabled | 授权投影；不等于原始ORM序列化 |
| social.match.disable | response | revision | match_preferences.revision | 授权投影；不等于原始ORM序列化 |
| social.match.disable | request | expected_revision | match_preferences.revision 或聚合CAS | 服务端当前主体及版本核验 |
| social.room.transfer.request | response | id | room_transfer_requests.id | 授权投影；不等于原始ORM序列化 |
| social.room.transfer.request | response | state | room_transfer_requests.state | 授权投影；不等于原始ORM序列化 |
| social.room.transfer.request | request | to_account | room_transfer_requests.to_account | 服务端当前主体及版本核验 |
| social.room.transfer.request | request | expected_revision | room_transfer_requests.revision 或聚合CAS | 服务端当前主体及版本核验 |
| social.room.transfer.request | path | room_id | 关联资源ID；需按room_transfer_requests的FK或聚合归属验证 | 非独立授权凭证 |
| social.room.transfer.accept | response | id | room_transfer_requests.id | 授权投影；不等于原始ORM序列化 |
| social.room.transfer.accept | response | state | room_transfer_requests.state | 授权投影；不等于原始ORM序列化 |
| social.room.transfer.accept | response | accepted_at | room_transfer_requests.accepted_at | 授权投影；不等于原始ORM序列化 |
| social.room.transfer.accept | request | expected_revision | room_transfer_requests.revision 或聚合CAS | 服务端当前主体及版本核验 |
| social.room.transfer.accept | path | request_id | 关联资源ID；需按room_transfer_requests的FK或聚合归属验证 | 非独立授权凭证 |
| social.message.read | response | id | message_reads.id | 授权投影；不等于原始ORM序列化 |
| social.message.read | response | last_read_seq | message_reads.last_read_seq | 授权投影；不等于原始ORM序列化 |
| social.message.read | request | last_read_seq | message_reads.last_read_seq | 服务端当前主体及版本核验 |
| social.message.read | path | thread_id | 关联资源ID；需按message_reads的FK或聚合归属验证 | 非独立授权凭证 |
| social.room.goal.create | response | id | room_goals.id | 授权投影；不等于原始ORM序列化 |
| social.room.goal.create | response | state | room_goals.state | 授权投影；不等于原始ORM序列化 |
| social.room.goal.create | response | revision | room_goals.revision | 授权投影；不等于原始ORM序列化 |
| social.room.goal.create | request | title | room_goals.title | 服务端当前主体及版本核验 |
| social.room.goal.create | request | target_seconds | room_goals.target_seconds | 服务端当前主体及版本核验 |
| social.room.goal.create | path | room_id | 关联资源ID；需按room_goals的FK或聚合归属验证 | 非独立授权凭证 |
| content.assets.list | response | id | asset_catalog.id | 授权投影；不等于原始ORM序列化 |
| content.assets.list | response | asset_kind | asset_catalog.asset_kind | 授权投影；不等于原始ORM序列化 |
| content.assets.list | response | title | asset_catalog.title | 授权投影；不等于原始ORM序列化 |
| content.assets.list | response | alt_text | asset_catalog.alt_text | 授权投影；不等于原始ORM序列化 |
| content.assets.list | request | asset_kind | asset_catalog.asset_kind | 服务端当前主体及版本核验 |
| content.asset_collections.list | response | id | asset_collections.id | 授权投影；不等于原始ORM序列化 |
| content.asset_collections.list | response | collection_key | asset_collections.collection_key | 授权投影；不等于原始ORM序列化 |
| content.asset_collections.list | response | version | asset_collections.version | 授权投影；不等于原始ORM序列化 |
| content.asset_collections.list | response | kind | asset_collections.kind | 授权投影；不等于原始ORM序列化 |
| content.asset_collections.list | request | kind | asset_collections.kind | 服务端当前主体及版本核验 |
| content.asset_collection.items | response | id | asset_collection_items.id | 授权投影；不等于原始ORM序列化 |
| content.asset_collection.items | response | asset_id | asset_collection_items.asset_id | 授权投影；不等于原始ORM序列化 |
| content.asset_collection.items | response | ordinal | asset_collection_items.ordinal | 授权投影；不等于原始ORM序列化 |
| content.asset_collection.items | path | collection_id | 关联资源ID；需按asset_collection_items的FK或聚合归属验证 | 非独立授权凭证 |
| content.editorial.list | response | id | editorial_versions.id | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | response | content_key | editorial_versions.content_key | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | response | version | editorial_versions.version | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | response | kind | editorial_versions.kind | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | response | title | editorial_versions.title | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | response | body | editorial_versions.body | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | response | author_label | editorial_versions.author_label | 授权投影；不等于原始ORM序列化 |
| content.editorial.list | request | kind | editorial_versions.kind | 服务端当前主体及版本核验 |
| habit.list | response | id | habits.id | 授权投影；不等于原始ORM序列化 |
| habit.list | response | title | habits.title | 授权投影；不等于原始ORM序列化 |
| habit.list | response | state | habits.state | 授权投影；不等于原始ORM序列化 |
| habit.list | response | current_version | habits.current_version | 授权投影；不等于原始ORM序列化 |
| habit.list | response | revision | habits.revision | 授权投影；不等于原始ORM序列化 |
| habit.list | request | profile_id | habits.profile_id | 服务端当前主体及版本核验 |
| habit.versions.list | response | id | habit_versions.id | 授权投影；不等于原始ORM序列化 |
| habit.versions.list | response | version | habit_versions.version | 授权投影；不等于原始ORM序列化 |
| habit.versions.list | response | timezone | habit_versions.timezone | 授权投影；不等于原始ORM序列化 |
| habit.versions.list | path | habit_id | 关联资源ID；需按habit_versions的FK或聚合归属验证 | 非独立授权凭证 |
| incentive.personal_rewards.list | response | id | personal_rewards.id | 授权投影；不等于原始ORM序列化 |
| incentive.personal_rewards.list | response | title | personal_rewards.title | 授权投影；不等于原始ORM序列化 |
| incentive.personal_rewards.list | response | self_goal | personal_rewards.self_goal | 授权投影；不等于原始ORM序列化 |
| incentive.personal_rewards.list | response | state | personal_rewards.state | 授权投影；不等于原始ORM序列化 |
| incentive.personal_rewards.list | response | revision | personal_rewards.revision | 授权投影；不等于原始ORM序列化 |
| incentive.personal_reward.create | response | id | personal_rewards.id | 授权投影；不等于原始ORM序列化 |
| incentive.personal_reward.create | response | state | personal_rewards.state | 授权投影；不等于原始ORM序列化 |
| incentive.personal_reward.create | response | revision | personal_rewards.revision | 授权投影；不等于原始ORM序列化 |
| incentive.personal_reward.create | request | title | personal_rewards.title | 服务端当前主体及版本核验 |
| incentive.personal_reward.create | request | self_goal | personal_rewards.self_goal | 服务端当前主体及版本核验 |
| commerce.owner.tiers.list | response | id | membership_tiers.id | 授权投影；不等于原始ORM序列化 |
| commerce.owner.tiers.list | response | tier_key | membership_tiers.tier_key | 授权投影；不等于原始ORM序列化 |
| commerce.owner.tiers.list | response | state | membership_tiers.state | 授权投影；不等于原始ORM序列化 |
| commerce.owner.grant_policies.list | response | id | tier_grant_policies.id | 授权投影；不等于原始ORM序列化 |
| commerce.owner.grant_policies.list | response | grant_slot_key | tier_grant_policies.grant_slot_key | 授权投影；不等于原始ORM序列化 |
| commerce.owner.grant_policies.list | response | scope_version_id | tier_grant_policies.scope_version_id | 授权投影；不等于原始ORM序列化 |
| commerce.owner.grant_policies.list | response | amount | tier_grant_policies.amount | 授权投影；不等于原始ORM序列化 |
| commerce.owner.grant_policies.list | path | version_id | 关联资源ID；需按tier_grant_policies的FK或聚合归属验证 | 非独立授权凭证 |
| commerce.owner.statements.list | response | id | channel_statement_rows.id | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | response | channel_id | channel_statement_rows.channel_id | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | response | statement_day | channel_statement_rows.statement_day | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | response | amount_minor | channel_statement_rows.amount_minor | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | response | currency | channel_statement_rows.currency | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | response | fee_minor | channel_statement_rows.fee_minor | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | response | match_state | channel_statement_rows.match_state | 授权投影；不等于原始ORM序列化 |
| commerce.owner.statements.list | request | statement_day | channel_statement_rows.statement_day | 服务端当前主体及版本核验 |
| operations.segments.list | response | id | segments.id | 授权投影；不等于原始ORM序列化 |
| operations.segments.list | response | segment_key | segments.segment_key | 授权投影；不等于原始ORM序列化 |
| operations.segments.list | response | version | segments.version | 授权投影；不等于原始ORM序列化 |
| operations.segments.list | response | state | segments.state | 授权投影；不等于原始ORM序列化 |
| operations.templates.list | response | id | template_versions.id | 授权投影；不等于原始ORM序列化 |
| operations.templates.list | response | template_key | template_versions.template_key | 授权投影；不等于原始ORM序列化 |
| operations.templates.list | response | version | template_versions.version | 授权投影；不等于原始ORM序列化 |
| operations.templates.list | response | kind | template_versions.kind | 授权投影；不等于原始ORM序列化 |
| operations.templates.list | response | state | template_versions.state | 授权投影；不等于原始ORM序列化 |
| operations.templates.list | request | kind | template_versions.kind | 服务端当前主体及版本核验 |
| operations.incidents.list | response | id | incident_records.id | 授权投影；不等于原始ORM序列化 |
| operations.incidents.list | response | incident_key | incident_records.incident_key | 授权投影；不等于原始ORM序列化 |
| operations.incidents.list | response | severity | incident_records.severity | 授权投影；不等于原始ORM序列化 |
| operations.incidents.list | response | state | incident_records.state | 授权投影；不等于原始ORM序列化 |
| operations.incidents.list | response | started_at | incident_records.started_at | 授权投影；不等于原始ORM序列化 |
| operations.incidents.list | response | mitigated_at | incident_records.mitigated_at | 授权投影；不等于原始ORM序列化 |
| operations.incidents.list | response | resolved_at | incident_records.resolved_at | 授权投影；不等于原始ORM序列化 |
| notification.reminders.list | response | id | reminder_jobs.id | 授权投影；不等于原始ORM序列化 |
| notification.reminders.list | response | source_kind | reminder_jobs.source_kind | 授权投影；不等于原始ORM序列化 |
| notification.reminders.list | response | source_ref | reminder_jobs.source_ref | 授权投影；不等于原始ORM序列化 |
| notification.reminders.list | response | scheduled_at | reminder_jobs.scheduled_at | 授权投影；不等于原始ORM序列化 |
| notification.reminders.list | response | timezone | reminder_jobs.timezone | 授权投影；不等于原始ORM序列化 |
| notification.reminders.list | response | state | reminder_jobs.state | 授权投影；不等于原始ORM序列化 |
| operations.migration.runs | response | id | migration_runs.id | 授权投影；不等于原始ORM序列化 |
| operations.migration.runs | response | snapshot_key | migration_runs.snapshot_key | 授权投影；不等于原始ORM序列化 |
| operations.migration.runs | response | mapping_version | migration_runs.mapping_version | 授权投影；不等于原始ORM序列化 |
| operations.migration.runs | response | state | migration_runs.state | 授权投影；不等于原始ORM序列化 |
| operations.migration.runs | response | started_at | migration_runs.started_at | 授权投影；不等于原始ORM序列化 |
| operations.migration.runs | response | completed_at | migration_runs.completed_at | 授权投影；不等于原始ORM序列化 |
| operations.migration.exceptions | response | id | migration_exceptions.id | 授权投影；不等于原始ORM序列化 |
| operations.migration.exceptions | response | issue_code | migration_exceptions.issue_code | 授权投影；不等于原始ORM序列化 |
| operations.migration.exceptions | response | state | migration_exceptions.state | 授权投影；不等于原始ORM序列化 |
| operations.migration.exceptions | path | run_id | 关联资源ID；需按migration_exceptions的FK或聚合归属验证 | 非独立授权凭证 |

## 原53个未关联实体
| 实体 | 处置 | 状态 |
|---|---|---|
| legal_documents | identity.legal.list | 已定位候选合同；未验收 |
| auth_admission_grants | identity.owner.admission.list | 已定位候选合同；未验收 |
| roles | identity.owner.roles.list | 已定位候选合同；未验收 |
| permissions | identity.owner.permissions.list | 已定位候选合同；未验收 |
| role_permissions | identity.owner.role_permissions.list | 已定位候选合同；未验收 |
| role_grants | identity.owner.role_grants.list | 已定位候选合同；未验收 |
| personal_tags | profile.tags.list、profile.tag.create | 已定位候选合同；未验收 |
| milestone_template_adoptions | profile.milestone.template.apply | 已定位候选合同；未验收 |
| sources | catalog.sources.list | 已定位候选合同；未验收 |
| institution_identifiers | catalog.import.validate | 已定位候选合同；未验收 |
| departments | catalog.import.validate | 已定位候选合同；未验收 |
| offerings | catalog.import.validate | 已定位候选合同；未验收 |
| obligation_parts | planning.task.split | 已定位候选合同；未验收 |
| mistake_books | review.books.list、review.book.create | 已定位候选合同；未验收 |
| mistake_book_items | review.book.item.add | 已定位候选合同；未验收 |
| review_policy_versions | review.policies.list | 已定位候选合同；未验收 |
| paper_sections | exam.paper.sections | 已定位候选合同；未验收 |
| paper_item_images | exam.paper.render | 已定位候选合同；未验收 |
| exam_combinations | exam.combination.create | 已定位候选合同；未验收 |
| exam_combination_items | exam.combination.item.add | 已定位候选合同；未验收 |
| reading_positions | material.reading_position.set | 已定位候选合同；未验收 |
| material_favorites | material.favorite.add | 已定位候选合同；未验收 |
| card_decks | material.decks.list、material.deck.create | 已定位候选合同；未验收 |
| card_deck_items | material.deck.item.add | 已定位候选合同；未验收 |
| cloze_attempt_parts | review.cloze.settle | 已定位候选合同；未验收 |
| ai_tool_versions | ai.tool.register_release | 已定位候选合同；未验收 |
| ai_prompt_versions | ai.tool.register_release | 已定位候选合同；未验收 |
| ai_tool_invocations | ai.tool.invoke | 已定位候选合同；未验收 |
| ai_usage_observations | ai.usage.observe | 已定位候选合同；未验收 |
| ai_quality_cases | ai.quality.evaluate | 已定位候选合同；未验收 |
| diagnostic_observations | analytics.diagnostic.dismiss | 已定位候选合同；未验收 |
| match_preferences | social.match.get、social.match.disable | 已定位候选合同；未验收 |
| room_transfer_requests | social.room.transfer.request、social.room.transfer.accept | 已定位候选合同；未验收 |
| media_grants | social.media.authorize | 已定位候选合同；未验收 |
| message_reads | social.message.read | 已定位候选合同；未验收 |
| room_goals | social.room.goal.create | 已定位候选合同；未验收 |
| asset_catalog | content.assets.list | 已定位候选合同；未验收 |
| asset_collections | content.asset_collections.list | 已定位候选合同；未验收 |
| asset_collection_items | content.asset_collection.items | 已定位候选合同；未验收 |
| editorial_versions | content.editorial.list | 已定位候选合同；未验收 |
| habits | habit.list、habit.materialize | 已定位候选合同；未验收 |
| habit_versions | habit.versions.list、habit.materialize | 已定位候选合同；未验收 |
| personal_rewards | incentive.personal_rewards.list、incentive.personal_reward.create | 已定位候选合同；未验收 |
| membership_tiers | commerce.owner.tiers.list | 已定位候选合同；未验收 |
| tier_grant_policies | commerce.owner.grant_policies.list | 已定位候选合同；未验收 |
| channel_statement_rows | commerce.owner.statements.list | 已定位候选合同；未验收 |
| referral_attributions | commerce.referral.qualify | 已定位候选合同；未验收 |
| segments | operations.segments.list | 已定位候选合同；未验收 |
| template_versions | operations.templates.list | 已定位候选合同；未验收 |
| incident_records | operations.incidents.list | 已定位候选合同；未验收 |
| reminder_jobs | notification.reminders.list | 已定位候选合同；未验收 |
| migration_runs | operations.migration.runs | 已定位候选合同；未验收 |
| migration_exceptions | operations.migration.exceptions | 已定位候选合同；未验收 |

53/53原差距完成候选定位，不代表所有生命周期或逐字段全覆盖。内部命令仅设计，详细输入/回执/专门事件仍需冻结。