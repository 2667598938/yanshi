# F3 F2逐实体核对及准入
从六卷F2字典逐表解析295个实体；242个具聚合级操作关联，53个未直接关联（可能是内部事实或尚缺操作，必须审核，不等于已覆盖）。56/56 F1命令已映射。非2867字段逐项DTO完整映射、非154产品原子需求覆盖。F2仍保留原候选。
| 表 | 域 | 字段数 | F3关联 | 状态 |
|---|---|---:|---|---|
| principals | identity | 8 | identity.registration.confirm、identity.session.revoke、identity.deletion.request、operations.data.delete、ai.context.authorize、ai.context.revoke、social.block.create、social.share.create、social.share.revoke、identity.owner.login、operations.support.access | mapped-aggregate-level |
| accounts | identity | 8 | identity.registration.confirm、profile.me.get、identity.deletion.request、operations.users.list | mapped-aggregate-level |
| owner_accounts | identity | 7 | identity.owner.login | mapped-aggregate-level |
| auth_identities | identity | 12 | identity.registration.confirm、identity.bindings.list、identity.binding.add、identity.binding.replace、identity.binding.unlink | mapped-aggregate-level |
| auth_credentials | identity | 13 | identity.login、identity.recovery.complete、identity.bindings.list、identity.binding.add、identity.binding.replace、identity.binding.unlink、identity.owner.login | mapped-aggregate-level |
| devices | identity | 9 | identity.sessions.list、realtime.ticket.create | mapped-aggregate-level |
| auth_sessions | identity | 14 | identity.login、identity.session.refresh、identity.recovery.complete、identity.sessions.list、identity.session.revoke、identity.binding.replace、identity.binding.unlink、realtime.ticket.create、identity.owner.login | mapped-aggregate-level |
| refresh_credentials | identity | 12 | identity.login、identity.session.refresh、identity.session.revoke | mapped-aggregate-level |
| auth_providers | identity | 8 | identity.providers.list | mapped-aggregate-level |
| auth_provider_versions | identity | 9 | identity.providers.list | mapped-aggregate-level |
| verification_challenges | identity | 15 | identity.challenge.issue、identity.challenge.verify、identity.registration.intent、identity.binding.add | mapped-aggregate-level |
| verification_deliveries | identity | 12 | identity.challenge.issue、identity.recovery.initiate | mapped-aggregate-level |
| legal_documents | identity | 9 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| registration_intents | identity | 13 | identity.registration.intent、identity.registration.confirm | mapped-aggregate-level |
| legal_acceptances | identity | 8 | identity.registration.confirm | mapped-aggregate-level |
| auth_admission_grants | identity | 11 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| admission_redemptions | identity | 7 | identity.registration.confirm | mapped-aggregate-level |
| recovery_requests | identity | 13 | identity.recovery.initiate、identity.recovery.complete、identity.owner.recovery_assist | mapped-aggregate-level |
| recovery_grants | identity | 11 | identity.recovery.initiate、identity.recovery.complete | mapped-aggregate-level |
| recovery_reviews | identity | 10 | identity.owner.recovery_assist | mapped-aggregate-level |
| security_events | identity | 11 | operations.users.list | mapped-aggregate-level |
| roles | identity | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| permissions | identity | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| role_permissions | identity | 5 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| role_grants | identity | 10 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| public_profiles | profile | 9 | profile.me.get、profile.public.get、profile.public.update、operations.users.list | mapped-aggregate-level |
| study_profiles | profile | 10 | profile.home.get、profile.onboarding.apply、profile.profiles.list、profile.profile.create、profile.profile.activate、profile.target.adopt | mapped-aggregate-level |
| time_rule_versions | profile | 10 | profile.profiles.list、profile.profile.create、focus.session.prepare | mapped-aggregate-level |
| goal_candidates | profile | 12 | profile.onboarding.apply、profile.target.adopt | mapped-aggregate-level |
| study_subjects | profile | 10 | profile.onboarding.apply、profile.subjects.list、profile.subject.create | mapped-aggregate-level |
| personal_tags | profile | 9 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| onboarding_sessions | profile | 10 | profile.onboarding.get、profile.onboarding.apply | mapped-aggregate-level |
| preference_definitions | profile | 9 | profile.preferences.get、profile.preference.update | mapped-aggregate-level |
| preference_values | profile | 9 | profile.preferences.get、profile.preference.update | mapped-aggregate-level |
| vision_boards | profile | 9 | profile.vision.list、profile.vision.save | mapped-aggregate-level |
| vision_images | profile | 8 | profile.vision.list、profile.vision.save | mapped-aggregate-level |
| personal_milestones | profile | 16 | profile.milestones.list、profile.milestone.save | mapped-aggregate-level |
| milestone_template_adoptions | profile | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| sources | catalog | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| source_documents | catalog | 10 | catalog.import.create、content.paper.approve | mapped-aggregate-level |
| institutions | catalog | 7 | catalog.institutions.list | mapped-aggregate-level |
| institution_identifiers | catalog | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| departments | catalog | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| offerings | catalog | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| catalog_releases | catalog | 9 | catalog.institutions.list、catalog.release.publish | mapped-aggregate-level |
| offering_versions | catalog | 14 | catalog.offering.get、catalog.compare、profile.target.adopt、catalog.release.publish | mapped-aggregate-level |
| exam_units | catalog | 9 | profile.subjects.list | mapped-aggregate-level |
| exam_unit_versions | catalog | 10 | catalog.offering.get、catalog.classifications.list | mapped-aggregate-level |
| offering_exam_units | catalog | 8 | catalog.offering.get | mapped-aggregate-level |
| classification_nodes | catalog | 8 | catalog.classifications.list | mapped-aggregate-level |
| catalog_events | catalog | 13 | profile.milestones.list | mapped-aggregate-level |
| admission_rule_versions | catalog | 10 | exam.admission.simulate | mapped-aggregate-level |
| catalog_claims | catalog | 12 | catalog.offering.get、catalog.compare、catalog.release.publish | mapped-aggregate-level |
| catalog_import_jobs | catalog | 9 | catalog.import.create | mapped-aggregate-level |
| goal_daily_versions | profile | 10 | profile.goals.daily.set | mapped-aggregate-level |
| plans | planning | 12 | planning.plans.list、planning.plan.create | mapped-aggregate-level |
| plan_milestones | planning | 9 | planning.plans.list | mapped-aggregate-level |
| plan_baselines | planning | 10 | planning.baseline.lock | mapped-aggregate-level |
| tasks | planning | 20 | profile.home.get、planning.baseline.lock、planning.tasks.list、planning.task.create、planning.task.edit、planning.task.reschedule、planning.task.complete、planning.task.reopen、planning.task.cancel、planning.schedule.preview、planning.schedule.apply、planning.series.apply | mapped-aggregate-level |
| plan_obligations | planning | 11 | planning.baseline.lock、planning.task.reschedule | mapped-aggregate-level |
| obligation_parts | planning | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| task_events | planning | 15 | planning.tasks.list、planning.task.create、planning.task.edit、planning.task.reschedule、planning.task.complete、planning.task.reopen、planning.task.cancel、planning.schedule.apply | mapped-aggregate-level |
| schedule_blocks | planning | 11 | planning.schedule.preview、planning.schedule.apply | mapped-aggregate-level |
| availability_rules | planning | 10 | planning.schedule.preview | mapped-aggregate-level |
| recurring_series | planning | 9 | planning.series.apply | mapped-aggregate-level |
| series_versions | planning | 9 | planning.series.apply | mapped-aggregate-level |
| series_occurrences | planning | 10 | planning.series.apply | mapped-aggregate-level |
| planning_drafts | planning | 11 | planning.schedule.preview、planning.schedule.apply | mapped-aggregate-level |
| focus_policies | focus | 7 | focus.session.prepare | mapped-aggregate-level |
| focus_sessions | focus | 20 | profile.home.get、focus.session.prepare、focus.lease.acquire、focus.session.start、focus.session.pause、focus.session.resume、focus.session.finish、focus.current.get、focus.history.list | mapped-aggregate-level |
| focus_epochs | focus | 5 | focus.lease.acquire、focus.lease.heartbeat | mapped-aggregate-level |
| focus_leases | focus | 11 | focus.lease.acquire、focus.session.start、focus.lease.heartbeat、focus.session.finish、focus.current.get | mapped-aggregate-level |
| focus_segments | focus | 11 | focus.session.start、focus.session.pause、focus.session.resume | mapped-aggregate-level |
| focus_fact_versions | focus | 12 | focus.session.finish、focus.history.list、focus.conflict.resolve | mapped-aggregate-level |
| focus_accepted_intervals | focus | 9 | focus.session.finish、focus.conflict.resolve | mapped-aggregate-level |
| focus_candidates | focus | 11 | focus.candidate.submit、focus.conflict.resolve | mapped-aggregate-level |
| focus_conflicts | focus | 10 | focus.candidate.submit、focus.conflict.resolve | mapped-aggregate-level |
| focus_day_slices | focus | 9 | focus.history.list | mapped-aggregate-level |
| legacy_duration_estimates | focus | 9 | focus.history.list、focus.candidate.submit | mapped-aggregate-level |
| problems | review | 8 | review.mistakes.list、review.entry.capture | mapped-aggregate-level |
| problem_versions | review | 9 | review.mistakes.list、review.entry.capture | mapped-aggregate-level |
| problem_images | review | 7 | review.entry.capture | mapped-aggregate-level |
| answer_versions | review | 10 | review.entry.capture | mapped-aggregate-level |
| mistake_entries | review | 13 | review.mistakes.list、review.entry.capture | mapped-aggregate-level |
| mistake_tags | review | 6 | review.mistakes.list | mapped-aggregate-level |
| mistake_books | review | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| mistake_book_items | review | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| review_policy_versions | review | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| review_targets | review | 6 | review.queue.get、review.cycle.enroll、review.attempt.free | mapped-aggregate-level |
| review_cycles | review | 10 | review.queue.get、review.cycle.enroll、review.occurrence.settle | mapped-aggregate-level |
| review_occurrences | review | 9 | profile.home.get、review.queue.get、review.cycle.enroll、review.occurrence.defer、review.occurrence.settle | mapped-aggregate-level |
| review_attempts | review | 16 | review.occurrence.settle、review.attempt.free | mapped-aggregate-level |
| review_settlements | review | 9 | review.occurrence.settle | mapped-aggregate-level |
| review_schedule_events | review | 11 | review.occurrence.defer | mapped-aggregate-level |
| papers | exam | 13 | exam.papers.list、exam.paper.create、exam.paper.get | mapped-aggregate-level |
| paper_versions | exam | 10 | exam.papers.list、exam.paper.create、exam.paper.get、exam.attempt.start、content.paper.approve | mapped-aggregate-level |
| paper_sections | exam | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| paper_items | exam | 12 | exam.paper.get、exam.answer.save | mapped-aggregate-level |
| paper_item_images | exam | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| exam_attempts | exam | 16 | exam.attempt.start、exam.attempt.get、exam.answer.save、exam.attempt.submit、exam.score.revise、internal:exam.attempt.submit.deadline | mapped-aggregate-level |
| exam_answer_versions | exam | 11 | exam.answer.save | mapped-aggregate-level |
| exam_submissions | exam | 9 | exam.attempt.get、exam.attempt.submit、internal:exam.attempt.submit.deadline | mapped-aggregate-level |
| submission_answers | exam | 7 | exam.attempt.submit、internal:exam.attempt.submit.deadline | mapped-aggregate-level |
| exam_score_versions | exam | 13 | exam.attempt.get、exam.score.revise | mapped-aggregate-level |
| exam_item_scores | exam | 10 | exam.score.revise | mapped-aggregate-level |
| exam_combinations | exam | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| exam_combination_items | exam | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| admission_scenarios | exam | 10 | exam.admission.simulate | mapped-aggregate-level |
| transfer_watchlist | exam | 11 | exam.transfer.watch | mapped-aggregate-level |
| material_folders | material | 7 | material.library.list | mapped-aggregate-level |
| materials | material | 11 | material.library.list、material.create | mapped-aggregate-level |
| material_versions | material | 12 | material.library.list、material.create、material.annotation.create | mapped-aggregate-level |
| material_annotations | material | 9 | material.annotation.create | mapped-aggregate-level |
| reading_positions | material | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| material_favorites | material | 5 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| cloze_cards | material | 8 | material.card.publish、material.cards.list | mapped-aggregate-level |
| cloze_versions | material | 11 | material.card.publish、material.cards.list | mapped-aggregate-level |
| cloze_blanks | material | 9 | material.card.publish | mapped-aggregate-level |
| card_decks | material | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| card_deck_items | material | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| cloze_attempt_parts | material | 9 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| ai_providers | ai | 6 | operations.ai.provider_draft | mapped-aggregate-level |
| ai_provider_versions | ai | 9 | operations.ai.provider_draft | mapped-aggregate-level |
| ai_models | ai | 7 | ai.models.list | mapped-aggregate-level |
| ai_model_versions | ai | 9 | ai.models.list、ai.quote.create、operations.ai.model_verify | mapped-aggregate-level |
| ai_tool_versions | ai | 11 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| ai_prompt_versions | ai | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| ai_route_versions | ai | 7 | ai.quote.create、ai.owner.quote.create | mapped-aggregate-level |
| ai_conversations | ai | 8 | ai.conversation.create | mapped-aggregate-level |
| ai_branches | ai | 8 | ai.conversation.create、ai.messages.list、ai.branch.create | mapped-aggregate-level |
| ai_messages | ai | 10 | ai.messages.list、ai.branch.create、ai.run.get | mapped-aggregate-level |
| ai_memory_items | ai | 10 | ai.memory.list、ai.memory.delete | mapped-aggregate-level |
| ai_context_grants | ai | 10 | ai.context.authorize、ai.context.revoke | mapped-aggregate-level |
| ai_runs | ai | 16 | ai.run.start、ai.run.get、ai.run.events、ai.run.cancel、ai.owner.run.start、ai.owner.run.get、ai.owner.run.events、ai.owner.run.cancel、internal:ai.attempt.dispatch | mapped-aggregate-level |
| ai_run_attempts | ai | 13 | ai.run.cancel、ai.owner.run.cancel、internal:ai.attempt.dispatch | mapped-aggregate-level |
| ai_run_events | ai | 10 | ai.run.events、ai.owner.run.events | mapped-aggregate-level |
| ai_tool_invocations | ai | 11 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| ai_proposals | ai | 8 | ai.proposal.get、ai.proposal.revise、ai.proposal.confirm、ai.owner.proposal.confirm | mapped-aggregate-level |
| ai_proposal_versions | ai | 9 | ai.proposal.get、ai.proposal.revise、ai.proposal.confirm、ai.owner.proposal.confirm | mapped-aggregate-level |
| ai_proposal_items | ai | 12 | ai.proposal.get、ai.proposal.revise | mapped-aggregate-level |
| ai_confirmations | ai | 10 | ai.proposal.confirm、ai.owner.proposal.confirm、internal:ai.proposal.execute | mapped-aggregate-level |
| ai_execution_receipts | ai | 8 | ai.proposal.receipts、internal:ai.proposal.execute | mapped-aggregate-level |
| ai_usage_observations | ai | 12 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| ai_quality_cases | ai | 9 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| ai_quality_results | ai | 9 | operations.ai.model_verify | mapped-aggregate-level |
| metric_versions | analytics | 11 | analytics.metrics.list、analytics.query、operations.analytics.summary | mapped-aggregate-level |
| projection_generations | analytics | 9 | analytics.query、operations.overview.get、operations.analytics.summary、internal:analytics.projection.activate | mapped-aggregate-level |
| projection_cursors | analytics | 8 | analytics.query、internal:analytics.projection.activate | mapped-aggregate-level |
| metric_snapshots | analytics | 16 | profile.home.get、analytics.query、analytics.drilldown、analytics.report.create、operations.analytics.summary、internal:analytics.projection.activate | mapped-aggregate-level |
| metric_fact_links | analytics | 9 | analytics.drilldown | mapped-aggregate-level |
| report_snapshots | analytics | 12 | analytics.report.create | mapped-aggregate-level |
| report_metrics | analytics | 6 | analytics.report.create | mapped-aggregate-level |
| reflections | analytics | 8 | analytics.reflection.create | mapped-aggregate-level |
| diagnostic_observations | analytics | 12 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| friend_requests | social | 8 | social.friend.request、social.friend.accept | mapped-aggregate-level |
| friendships | social | 8 | social.friend.accept、social.block.create | mapped-aggregate-level |
| blocks | social | 6 | profile.public.get、social.friend.request、social.friend.accept、social.block.create、social.messages.list、social.message.send、content.feed.list | mapped-aggregate-level |
| match_preferences | social | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| rooms | social | 14 | social.rooms.list、social.room.create | mapped-aggregate-level |
| room_memberships | social | 9 | realtime.ticket.create、social.rooms.list、social.room.create、social.room.join、social.room.join_review、social.room.leave、social.room.members.list、social.messages.list | mapped-aggregate-level |
| room_join_requests | social | 9 | social.room.join、social.room.join_review | mapped-aggregate-level |
| room_invites | social | 10 | social.room.join | mapped-aggregate-level |
| room_invite_redemptions | social | 6 | social.room.join | mapped-aggregate-level |
| room_transfer_requests | social | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| position_epochs | social | 5 | social.position.enter | mapped-aggregate-level |
| room_positions | social | 10 | social.room.leave、social.position.enter、social.position.exit、social.room.members.list | mapped-aggregate-level |
| presence_devices | social | 8 | social.room.members.list | mapped-aggregate-level |
| room_seat_leases | social | 8 | social.room.leave、social.position.enter、social.position.exit | mapped-aggregate-level |
| media_grants | social | 10 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| share_grants | social | 16 | profile.public.get、realtime.ticket.create、social.block.create、social.room.members.list、social.share.create、social.share.revoke、content.publication.withdraw、incentive.leaderboard.get | mapped-aggregate-level |
| message_threads | social | 9 | social.messages.list、social.message.send | mapped-aggregate-level |
| social_messages | social | 11 | social.messages.list、social.message.send | mapped-aggregate-level |
| message_reads | social | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| room_goals | social | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| publications | content | 8 | content.feed.list、content.publication.create、content.publication.submit、content.publication.withdraw、content.comment.create、content.reaction.set、content.favorite.set、content.publication.review | mapped-aggregate-level |
| publication_versions | content | 12 | content.feed.list、content.publication.create、content.publication.submit、content.publication.withdraw、content.publication.review | mapped-aggregate-level |
| publication_assets | content | 7 | content.publication.create | mapped-aggregate-level |
| moderation_decisions | content | 9 | content.publication.submit、content.publication.review | mapped-aggregate-level |
| comments | content | 8 | content.comment.create | mapped-aggregate-level |
| content_reactions | content | 6 | content.reaction.set | mapped-aggregate-level |
| content_favorites | content | 5 | content.favorite.set | mapped-aggregate-level |
| reports | content | 9 | content.report.create | mapped-aggregate-level |
| moderation_actions | content | 12 | content.appeal.create | mapped-aggregate-level |
| appeals | content | 8 | content.appeal.create | mapped-aggregate-level |
| asset_catalog | content | 10 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| asset_collections | content | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| asset_collection_items | content | 6 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| editorial_versions | content | 12 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| habits | habit | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| habit_versions | habit | 9 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| habit_occurrences | habit | 9 | habit.occurrence.check | mapped-aggregate-level |
| habit_events | habit | 10 | habit.occurrence.check | mapped-aggregate-level |
| challenge_versions | incentive | 13 | incentive.challenges.list、incentive.challenge.join | mapped-aggregate-level |
| challenge_participants | incentive | 9 | incentive.challenges.list、incentive.challenge.join | mapped-aggregate-level |
| award_eligibilities | incentive | 11 | internal:incentive.award.grant、internal:incentive.award.reverse | mapped-aggregate-level |
| star_accounts | incentive | 7 | incentive.stars.get、incentive.reward.redeem、internal:incentive.award.grant、internal:incentive.award.reverse | mapped-aggregate-level |
| star_ledger | incentive | 14 | incentive.reward.redeem、internal:incentive.award.grant、internal:incentive.award.reverse | mapped-aggregate-level |
| reward_versions | incentive | 10 | incentive.reward.redeem | mapped-aggregate-level |
| personal_rewards | incentive | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| reward_redemptions | incentive | 10 | incentive.reward.redeem | mapped-aggregate-level |
| leaderboard_generations | incentive | 11 | incentive.leaderboard.get | mapped-aggregate-level |
| leaderboard_entries | incentive | 8 | incentive.leaderboard.get | mapped-aggregate-level |
| paper_publication_approvals | content | 11 | exam.papers.list、exam.paper.get、content.paper.approve | mapped-aggregate-level |
| membership_tiers | commerce | 5 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| tier_versions | commerce | 8 | commerce.offers.list | mapped-aggregate-level |
| entitlement_definitions | commerce | 8 | commerce.entitlements.get | mapped-aggregate-level |
| tier_entitlements | commerce | 6 | commerce.offers.list | mapped-aggregate-level |
| quota_scope_versions | commerce | 7 | commerce.wallet.get、commerce.wallet.buckets | mapped-aggregate-level |
| quota_scope_meters | commerce | 5 | commerce.wallet.get | mapped-aggregate-level |
| tier_grant_policies | commerce | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| products | commerce | 6 | commerce.offers.list | mapped-aggregate-level |
| sku_versions | commerce | 14 | commerce.offers.list、commerce.order.quote | mapped-aggregate-level |
| order_quotes | commerce | 12 | commerce.order.quote、commerce.order.create | mapped-aggregate-level |
| purchase_orders | commerce | 11 | commerce.order.create、commerce.order.get、commerce.payment.start、commerce.payment.check、commerce.owner.orders.list、internal:commerce.payment.verify | mapped-aggregate-level |
| payment_channels | commerce | 7 | commerce.payment.start、commerce.callback.receive | mapped-aggregate-level |
| payment_attempts | commerce | 11 | commerce.payment.start、commerce.payment.check | mapped-aggregate-level |
| payment_inbox | commerce | 10 | internal:commerce.payment.verify、commerce.callback.receive | mapped-aggregate-level |
| payment_transactions | commerce | 12 | commerce.order.get、commerce.payment.check、commerce.refund.quote、commerce.refund.confirm、commerce.owner.orders.list、commerce.owner.refund.review、internal:commerce.payment.verify、commerce.callback.receive | mapped-aggregate-level |
| order_fulfillments | commerce | 12 | commerce.order.get、commerce.owner.orders.list、internal:commerce.order.fulfill | mapped-aggregate-level |
| subscriptions | commerce | 10 | commerce.subscription.get | mapped-aggregate-level |
| subscription_terms | commerce | 11 | commerce.subscription.get、internal:commerce.subscription.grant_cycle | mapped-aggregate-level |
| entitlement_grants | commerce | 13 | commerce.entitlements.get、internal:commerce.order.fulfill | mapped-aggregate-level |
| cycle_grants | commerce | 11 | commerce.subscription.cycles、internal:commerce.subscription.grant_cycle | mapped-aggregate-level |
| wallet_accounts | commerce | 5 | commerce.wallet.get、internal:commerce.usage.reserve | mapped-aggregate-level |
| wallet_buckets | commerce | 20 | commerce.wallet.get、commerce.wallet.buckets、commerce.wallet.ledger、commerce.subscription.cycles、commerce.refund.quote、internal:commerce.usage.reserve、internal:commerce.order.fulfill、internal:commerce.subscription.grant_cycle | mapped-aggregate-level |
| meter_versions | commerce | 12 | ai.models.list、ai.quote.create | mapped-aggregate-level |
| ai_quotes | commerce | 14 | ai.quote.create、ai.run.start、ai.run.budget.extend、ai.owner.quote.create、ai.owner.run.start | mapped-aggregate-level |
| ai_quote_budgets | commerce | 9 | ai.quote.create、ai.owner.quote.create | mapped-aggregate-level |
| quota_reservations | commerce | 10 | ai.run.start、internal:commerce.usage.reserve、internal:ai.attempt.dispatch | mapped-aggregate-level |
| reservation_authorizations | commerce | 9 | ai.run.budget.extend | mapped-aggregate-level |
| reservation_allocations | commerce | 12 | ai.run.start、ai.run.budget.extend、internal:commerce.usage.reserve | mapped-aggregate-level |
| meter_events | commerce | 12 | ai.run.receipt、internal:commerce.usage.settle | mapped-aggregate-level |
| usage_settlements | commerce | 11 | ai.run.get、ai.run.receipt、ai.owner.run.get、internal:commerce.usage.settle | mapped-aggregate-level |
| settlement_allocations | commerce | 9 | ai.run.receipt、internal:commerce.usage.settle | mapped-aggregate-level |
| wallet_ledger | commerce | 19 | commerce.wallet.ledger、internal:commerce.usage.settle、internal:commerce.order.fulfill、internal:commerce.refund.reconcile | mapped-aggregate-level |
| refund_requests | commerce | 13 | commerce.refund.quote、commerce.refund.confirm、commerce.refund.get、commerce.owner.refund.review、internal:commerce.refund.reconcile | mapped-aggregate-level |
| refund_freezes | commerce | 8 | commerce.refund.confirm、commerce.owner.refund.review、internal:commerce.refund.reconcile | mapped-aggregate-level |
| refund_attempts | commerce | 10 | commerce.refund.confirm、commerce.refund.get、internal:commerce.refund.reconcile | mapped-aggregate-level |
| reconciliation_cases | commerce | 9 | operations.overview.get、operations.job.retry | mapped-aggregate-level |
| channel_statement_rows | commerce | 11 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| cost_observations | commerce | 11 | operations.analytics.summary | mapped-aggregate-level |
| campaign_versions | commerce | 12 | commerce.order.quote、commerce.owner.campaign.activate | mapped-aggregate-level |
| campaign_budgets | commerce | 9 | commerce.owner.campaign.activate | mapped-aggregate-level |
| campaign_reservations | commerce | 12 | ai.run.start、ai.owner.run.start | mapped-aggregate-level |
| campaign_claims | commerce | 8 | commerce.code.redeem | mapped-aggregate-level |
| commercial_codes | commerce | 11 | commerce.code.redeem | mapped-aggregate-level |
| commercial_redemptions | commerce | 8 | commerce.code.redeem | mapped-aggregate-level |
| referral_attributions | commerce | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| capability_registry | operations | 9 | operations.capabilities.list、operations.emergency.stop | mapped-aggregate-level |
| config_definitions | operations | 13 | operations.capabilities.list、operations.config.list、operations.config.draft | mapped-aggregate-level |
| config_versions | operations | 9 | operations.config.list、operations.config.draft | mapped-aggregate-level |
| release_bundles | operations | 11 | operations.release.create、operations.release.validate、operations.release.approve、operations.release.publish、operations.release.rollback | mapped-aggregate-level |
| release_items | operations | 7 | operations.release.create | mapped-aggregate-level |
| release_readiness | operations | 9 | operations.release.validate、operations.release.publish | mapped-aggregate-level |
| release_approvals | operations | 9 | operations.release.approve、operations.release.publish | mapped-aggregate-level |
| active_release_pointers | operations | 7 | public.experience.get、profile.experience.get、operations.overview.get、operations.release.publish、operations.release.rollback、commerce.owner.campaign.activate | mapped-aggregate-level |
| segments | operations | 7 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| rollout_assignments | operations | 8 | profile.experience.get | mapped-aggregate-level |
| page_registry | operations | 9 | public.experience.get、operations.studio.pages | mapped-aggregate-level |
| component_registry | operations | 10 | operations.studio.pages、operations.studio.draft | mapped-aggregate-level |
| studio_manifests | operations | 9 | public.experience.get、profile.experience.get、operations.studio.draft、operations.studio.preview | mapped-aggregate-level |
| studio_component_instances | operations | 10 | operations.studio.draft | mapped-aggregate-level |
| studio_preview_sessions | operations | 9 | operations.studio.preview | mapped-aggregate-level |
| template_versions | operations | 8 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| work_items | operations | 11 | operations.overview.get、operations.support.access、operations.work_item.resolve、identity.owner.recovery_assist | mapped-aggregate-level |
| support_access_grants | operations | 10 | operations.support.access | mapped-aggregate-level |
| audit_events | operations | 15 | operations.audit.list | mapped-aggregate-level |
| background_jobs | operations | 11 | attachment.upload.complete、operations.ai.model_verify、operations.jobs.list、operations.job.retry | mapped-aggregate-level |
| job_attempts | operations | 10 | operations.jobs.list、operations.job.retry | mapped-aggregate-level |
| service_observations | operations | 8 | operations.overview.get | mapped-aggregate-level |
| incident_records | operations | 10 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| emergency_switches | operations | 10 | operations.emergency.stop | mapped-aggregate-level |
| data_requests | operations | 11 | identity.deletion.request、operations.data.requests、operations.data.export、operations.data.import_preview、operations.data.import_confirm、operations.data.delete、sync.snapshot.create | mapped-aggregate-level |
| data_request_items | operations | 10 | operations.data.requests、operations.data.export、operations.data.import_confirm、operations.data.delete、internal:operations.data.erase_item | mapped-aggregate-level |
| import_previews | operations | 11 | operations.data.import_preview、operations.data.import_confirm | mapped-aggregate-level |
| export_artifacts | operations | 9 | operations.data.export、sync.snapshot.create | mapped-aggregate-level |
| deletion_tombstones | operations | 9 | identity.deletion.request、operations.data.delete、ai.memory.delete、internal:operations.data.erase_item | mapped-aggregate-level |
| backup_manifests | operations | 10 | operations.restore.drill | mapped-aggregate-level |
| restore_drills | operations | 9 | operations.restore.drill | mapped-aggregate-level |
| objects | attachment | 12 | profile.public.update、profile.vision.save、operations.data.import_preview、attachment.upload.create、attachment.upload.complete、attachment.download.authorize、material.create、catalog.import.create、internal:material.attachment.complete | mapped-aggregate-level |
| upload_intents | attachment | 9 | attachment.upload.create、attachment.upload.complete、internal:material.attachment.complete | mapped-aggregate-level |
| object_references | attachment | 10 | attachment.download.authorize、internal:material.attachment.complete | mapped-aggregate-level |
| download_grants | attachment | 9 | attachment.download.authorize | mapped-aggregate-level |
| notifications | notification | 12 | notification.list、notification.read、internal:notification.deliver | mapped-aggregate-level |
| notification_deliveries | notification | 11 | internal:notification.deliver | mapped-aggregate-level |
| reminder_jobs | notification | 10 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| command_receipts | operations | 12 | operations.receipt.get、sync.batch.push、ai.proposal.receipts、operations.work_item.resolve、internal:ai.proposal.execute | mapped-aggregate-level |
| domain_outbox | operations | 19 | internal:operations.outbox.consume | mapped-aggregate-level |
| consumer_inbox | operations | 7 | internal:operations.outbox.consume | mapped-aggregate-level |
| sync_stream_heads | operations | 6 | sync.batch.push、sync.changes.pull、sync.snapshot.create、sync.ack | mapped-aggregate-level |
| sync_changes | operations | 12 | sync.batch.push、sync.changes.pull | mapped-aggregate-level |
| sync_devices | operations | 8 | sync.batch.push、sync.changes.pull、sync.ack | mapped-aggregate-level |
| legacy_id_maps | operations | 12 | operations.data.import_confirm | mapped-aggregate-level |
| migration_runs | operations | 9 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
| migration_exceptions | operations | 10 | 待定位内部生命周期/命令/查询/事件 | gap-review-required |
## 46项候选验收
| ID | 场景及预期 | 状态 |
|---|---|---|
| F3-T01 | operationId/路径跨分卷唯一 | not_run |
| F3-T02 | JSON $ref及path参数 | not_run |
| F3-T03 | 56 F1命令映射 | not_run |
| F3-T04 | 295实体逐项索引 | not_run |
| F3-T05 | 请求额外字段拒绝 | not_run |
| F3-T06 | BIGINT >2^53无损 | not_run |
| F3-T07 | 用户/Owner受众隔离 | not_run |
| F3-T08 | 跨账号私有404 | not_run |
| F3-T09 | 公开跨作者授权 | not_run |
| F3-T10 | 预认证一次性秘密 | not_run |
| F3-T11 | 高危独审关闭 | not_run |
| F3-T12 | 同键同hash回执/异hash409 | not_run |
| F3-T13 | 旧revision冲突 | not_run |
| F3-T14 | 202非完成 | not_run |
| F3-T15 | 范围预算全局可行 | not_run |
| F3-T16 | Owner无用户钱包 | not_run |
| F3-T17 | 草稿选择新hash | not_run |
| F3-T18 | SSE重连不扣费 | not_run |
| F3-T19 | UTF-8每字节拆分 | not_run |
| F3-T20 | EOF非终态 | not_run |
| F3-T21 | 撤权阻断流/回执 | not_run |
| F3-T22 | 运行结算独立 | not_run |
| F3-T23 | 回调验签查单 | not_run |
| F3-T24 | 真实交易唯一履约 | not_run |
| F3-T25 | 原交易退款 | not_run |
| F3-T26 | 稳定月发额 | not_run |
| F3-T27 | 离线账号隔离 | not_run |
| F3-T28 | 失败依赖阻断 | not_run |
| F3-T29 | 提交乱序游标 | not_run |
| F3-T30 | 过期快照保留队列 | not_run |
| F3-T31 | 旧fence拒权威 | not_run |
| F3-T32 | 跨午夜秒守恒 | not_run |
| F3-T33 | 严格交卷唯一 | not_run |
| F3-T34 | 复习唯一结算 | not_run |
| F3-T35 | 房间状态独立 | not_run |
| F3-T36 | 隐藏不假离线 | not_run |
| F3-T37 | WS缺口恢复 | not_run |
| F3-T38 | 半发布阻断 | not_run |
| F3-T39 | Studio合成隔离及轮播 | not_run |
| F3-T40 | 同revision多事件不丢 | not_run |
| F3-T41 | 未知schema隔离 | not_run |
| F3-T42 | 删除墓碑 | not_run |
| F3-T43 | 未验证支付关闭 | not_run |
| F3-T44 | Problem不泄密 | not_run |
| F3-T45 | 未闭合Registered拒写 | not_run |
| F3-T46 | 兼容路径共用幂等 | not_run |
F3未最终冻结：缺完整字段级读写映射、注册schema、专门状态/事件、具体参数及正式OAS验证；可继续F4非依赖原型，但未定义操作不得伪装可用。F0/F5、真实渠道、迁移及业务开发继续阻断。