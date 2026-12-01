# F3 操作注册与命令映射
M=变更，G=GET，R=只读POST，S=SSE；P公开、C用途预认证、U用户、O Owner。具体请求/响应及错误见OpenAPI分卷；表关联仅聚合级，不能当逐字段映射。
| operationId | 方法路径 | 受众 | F2实体 | 守卫 |
|---|---|---|---|---|
| public.experience.get | GET /experience/manifest | P | studio_manifests,active_release_pointers,page_registry | 公开受众、安全布局，禁止私有缓存混用 |
| catalog.institutions.list | GET /catalog/institutions | P | institutions,catalog_releases | 仅已发布 |
| catalog.offering.get | GET /catalog/offering-versions/{version_id} | P | offering_versions,offering_exam_units,exam_unit_versions,catalog_claims | 官方未知保持null |
| catalog.compare | POST /catalog/compare | P | offering_versions,catalog_claims | 确定性免费只读 |
| catalog.classifications.list | GET /catalog/unit-versions/{version_id}/classifications | P | classification_nodes,exam_unit_versions | 仅大纲索引 |
| identity.providers.list | GET /auth/providers | P | auth_providers,auth_provider_versions | 真实就绪 |
| identity.challenge.issue | POST /auth/challenges | C | verification_challenges,verification_deliveries | 防枚举，参数未核 |
| identity.challenge.verify | POST /auth/challenges/{challenge_id}/verify | C | verification_challenges | 绑定purpose，核验非注册，秘密不回放 |
| identity.registration.intent | POST /auth/registration-intents | C | registration_intents,verification_challenges | 用途凭证 |
| identity.registration.confirm | POST /auth/registration-intents/{intent_id}/confirm | C | registration_intents,principals,accounts,auth_identities,legal_acceptances,admission_redemptions | 明确确认，原子建号；回执不含令牌 |
| identity.login | POST /auth/login | C | auth_sessions,auth_credentials,refresh_credentials | 按方式互斥，未注册不自动建号 |
| identity.session.refresh | POST /auth/refresh | C | refresh_credentials,auth_sessions | 轮换、重放撤销 |
| identity.recovery.initiate | POST /auth/recovery | C | recovery_requests,recovery_grants,verification_deliveries | 高危无渠道关闭 |
| identity.recovery.complete | POST /auth/recovery/{request_id}/complete | C | recovery_requests,recovery_grants,auth_credentials,auth_sessions | 本人设密，一次消费，独审门 |
| identity.sessions.list | GET /me/sessions | U | auth_sessions,devices | 本人脱敏 |
| identity.session.revoke | POST /me/sessions/{session_id}/revoke | U | auth_sessions,principals,refresh_credentials | 当前授权 |
| identity.bindings.list | GET /me/identities | U | auth_identities,auth_credentials | 不返回摘要 |
| identity.binding.add | POST /me/identities | U | auth_identities,auth_credentials,verification_challenges | 双证明及唯一归属 |
| identity.binding.replace | POST /me/identities/{identity_id}/replace | U | auth_identities,auth_credentials,auth_sessions | 原子换绑 |
| identity.binding.unlink | POST /me/identities/{identity_id}/unlink | U | auth_identities,auth_credentials,auth_sessions | 最后方式保护 |
| profile.home.get | GET /workspace/today | U | study_profiles,tasks,metric_snapshots,focus_sessions,review_occurrences | 统一投影，未知非零 |
| profile.experience.get | GET /me/experience/manifest | U | studio_manifests,rollout_assignments,active_release_pointers | 保护轮播及必达入口 |
| profile.onboarding.get | GET /me/onboarding | U | onboarding_sessions | 可跳过恢复 |
| profile.onboarding.apply | POST /me/onboarding/apply | U | onboarding_sessions,study_profiles,goal_candidates,study_subjects | 明确确认，未知目标不强填 |
| profile.profiles.list | GET /me/study-profiles | U | study_profiles,time_rule_versions | 本人 |
| profile.profile.create | POST /me/study-profiles | U | study_profiles,time_rule_versions | 不伪造日期 |
| profile.profile.activate | POST /me/study-profiles/{profile_id}/activate | U | study_profiles | 单当前档案 |
| profile.target.adopt | POST /me/study-profiles/{profile_id}/goals/adopt | U | goal_candidates,study_profiles,offering_versions | 自定义或官方版本恰一 |
| profile.subjects.list | GET /me/study-profiles/{profile_id}/subjects | U | study_subjects,exam_units | 本人 |
| profile.subject.create | POST /me/study-profiles/{profile_id}/subjects | U | study_subjects | 同档案 |
| profile.preferences.get | GET /me/preferences | U | preference_definitions,preference_values | 有效值来源 |
| profile.preference.update | POST /me/preferences/{definition_id}/set | U | preference_values,preference_definitions | 注册schema未闭合关闭 |
| profile.me.get | GET /me | U | accounts,public_profiles | 本人，不返回凭据 |
| profile.public.get | GET /profiles/{account_id} | U | public_profiles,blocks,share_grants | viewer过滤 |
| profile.public.update | POST /me/public-profile | U | public_profiles,objects | 单独授权 |
| profile.vision.list | GET /me/vision-boards | U | vision_boards,vision_images | 私人 |
| profile.vision.save | POST /me/vision-boards/save | U | vision_boards,vision_images,objects | 本人附件 |
| profile.milestones.list | GET /me/time-nodes | U | personal_milestones,catalog_events | 来源和精度 |
| profile.milestone.save | POST /me/time-nodes/save | U | personal_milestones | 日期与瞬时互斥 |
| profile.goals.daily.set | POST /me/daily-goals/set | U | goal_daily_versions | 原目标归profile |
| operations.receipt.get | GET /me/receipts/{receipt_id} | U | command_receipts | 当前权限重验 |
| identity.deletion.request | POST /me/account-deletion | U | accounts,principals,data_requests,deletion_tombstones | 先撤权，留存待核 |
| operations.data.requests | GET /me/data-requests | U | data_requests,data_request_items | 本人逐域回执 |
| operations.data.export | POST /me/data-exports | U | data_requests,data_request_items,export_artifacts | 数据权利免费 |
| operations.data.import_preview | POST /me/data-imports/preview | U | import_previews,data_requests,objects | dry-run不写事实 |
| operations.data.import_confirm | POST /me/data-imports/{request_id}/confirm | U | import_previews,data_requests,data_request_items,legacy_id_maps | 禁止恢复钱包或授权 |
| operations.data.delete | POST /me/data-deletions | U | data_requests,data_request_items,deletion_tombstones,principals | 逐域删除 |
| attachment.upload.create | POST /attachments/uploads | U | objects,upload_intents | 隔离 |
| attachment.upload.complete | POST /attachments/uploads/{upload_id}/complete | U | upload_intents,objects,background_jobs | 仅受理待扫描 |
| attachment.download.authorize | POST /attachments/{object_id}/download-authorizations | U | download_grants,object_references,objects | 当前业务权限 |
| notification.list | GET /me/notifications | U | notifications | 本人 |
| notification.read | POST /me/notifications/{notification_id}/read | U | notifications | 阅读非送达 |
| sync.batch.push | POST /sync/push | U | sync_devices,sync_changes,sync_stream_heads,command_receipts | 仅白名单，具体schema待核 |
| sync.changes.pull | GET /sync/changes | U | sync_changes,sync_stream_heads,sync_devices | 提交可见顺序及权限 |
| sync.snapshot.create | POST /sync/snapshots | U | sync_stream_heads,data_requests,export_artifacts | 一致快照，不能恢复旧授权 |
| sync.ack | POST /sync/ack | U | sync_devices,sync_stream_heads | 连续持久应用后ACK |
| realtime.ticket.create | POST /realtime/tickets | U | auth_sessions,devices,room_memberships,share_grants | 单次票据存储待核 |
| planning.plans.list | GET /plans | U | plans,plan_milestones | 本人 |
| planning.plan.create | POST /plans | U | plans | 同档案无环 |
| planning.baseline.lock | POST /plans/{plan_id}/baseline | U | plan_baselines,plan_obligations,tasks | 原承诺不变 |
| planning.tasks.list | GET /tasks | U | tasks,task_events | 本人 |
| planning.task.create | POST /tasks | U | tasks,task_events | 标题最小，未知估时 |
| planning.task.edit | POST /tasks/{task_id}/edit | U | tasks,task_events | 明确字段 |
| planning.task.reschedule | POST /tasks/{task_id}/reschedule | U | tasks,task_events,plan_obligations | 不改原定日 |
| planning.task.complete | POST /tasks/{task_id}/complete | U | tasks,task_events | 不制造时长 |
| planning.task.reopen | POST /tasks/{task_id}/reopen | U | tasks,task_events | 历史保留 |
| planning.task.cancel | POST /tasks/{task_id}/cancel | U | tasks,task_events | 原承诺分母保留 |
| planning.schedule.preview | POST /planning/schedule-previews | U | planning_drafts,schedule_blocks,availability_rules,tasks | 确定性免费 |
| planning.schedule.apply | POST /planning/schedule-previews/{draft_id}/apply | U | planning_drafts,tasks,schedule_blocks,task_events | 原子确认 |
| planning.series.apply | POST /planning/series/{series_id}/apply | U | recurring_series,series_versions,series_occurrences,tasks | 稳定实例，历史不重写 |
| focus.session.prepare | POST /focus/sessions | U | focus_sessions,focus_policies,time_rule_versions | 不自动计时 |
| focus.lease.acquire | POST /focus/sessions/{session_id}/lease | U | focus_epochs,focus_leases,focus_sessions | 单主，接管确认 |
| focus.session.start | POST /focus/sessions/{session_id}/start | U | focus_sessions,focus_segments,focus_leases | 主设备 |
| focus.lease.heartbeat | POST /focus/sessions/{session_id}/heartbeat | U | focus_leases,focus_epochs | 旧fence拒绝 |
| focus.session.pause | POST /focus/sessions/{session_id}/pause | U | focus_sessions,focus_segments | 考试截止不延长 |
| focus.session.resume | POST /focus/sessions/{session_id}/resume | U | focus_sessions,focus_segments | 原会话 |
| focus.session.finish | POST /focus/sessions/{session_id}/finish | U | focus_sessions,focus_leases,focus_fact_versions,focus_accepted_intervals | 不自动交卷 |
| focus.current.get | GET /focus/current | U | focus_sessions,focus_leases | 镜像无写权 |
| focus.history.list | GET /focus/history | U | focus_sessions,focus_fact_versions,focus_day_slices,legacy_duration_estimates | 来源分层 |
| focus.candidate.submit | POST /focus/candidates | U | focus_candidates,focus_conflicts,legacy_duration_estimates | 自报不升级在线 |
| focus.conflict.resolve | POST /focus/conflicts/{conflict_id}/resolve | U | focus_conflicts,focus_candidates,focus_fact_versions,focus_accepted_intervals | 裁决及CAS |
| review.mistakes.list | GET /mistakes | U | mistake_entries,problems,problem_versions,mistake_tags | 私人 |
| review.entry.capture | POST /mistakes | U | problems,problem_versions,problem_images,answer_versions,mistake_entries | 纯图/文字/来源至少一 |
| review.queue.get | GET /review/queue | U | review_targets,review_cycles,review_occurrences | 隐藏答案 |
| review.cycle.enroll | POST /review/cycles | U | review_targets,review_cycles,review_occurrences | 恰一目标 |
| review.occurrence.defer | POST /review/occurrences/{occurrence_id}/defer | U | review_occurrences,review_schedule_events | 原due不变 |
| review.occurrence.settle | POST /review/occurrences/{occurrence_id}/settle | U | review_attempts,review_occurrences,review_settlements,review_cycles | 唯一正式轮 |
| review.attempt.free | POST /review/free-attempts | U | review_attempts,review_targets | 不推进 |
| exam.papers.list | GET /papers | U | papers,paper_versions,paper_publication_approvals | 本人及授权公共卷 |
| exam.paper.create | POST /papers | U | papers,paper_versions | 私人卷 |
| exam.paper.get | GET /paper-versions/{version_id} | U | papers,paper_versions,paper_items,paper_publication_approvals | 不返回答案及rubric |
| exam.attempt.start | POST /exam-attempts | U | exam_attempts,paper_versions | 固定版本 |
| exam.attempt.get | GET /exam-attempts/{attempt_id} | U | exam_attempts,exam_submissions,exam_score_versions | 本人 |
| exam.answer.save | POST /exam-attempts/{attempt_id}/answers/{item_id} | U | exam_answer_versions,exam_attempts,paper_items | 同卷及deadline |
| exam.attempt.submit | POST /exam-attempts/{attempt_id}/submit | U | exam_submissions,submission_answers,exam_attempts | 封存唯一 |
| exam.score.revise | POST /exam-attempts/{attempt_id}/scores | U | exam_score_versions,exam_item_scores,exam_attempts | 不改答卷 |
| exam.admission.simulate | POST /admission-scenarios | U | admission_scenarios,admission_rule_versions | 不宣称录取 |
| exam.transfer.watch | POST /transfer-watchlist | U | transfer_watchlist | 私人辅助 |
| material.library.list | GET /materials | U | materials,material_versions,material_folders | 本人 |
| material.create | POST /materials | U | materials,material_versions,objects | 类型互斥 |
| material.annotation.create | POST /material-versions/{version_id}/annotations | U | material_annotations,material_versions | 版本定位 |
| material.card.publish | POST /cloze-cards | U | cloze_cards,cloze_versions,cloze_blanks | 多空稳定键 |
| material.cards.list | GET /cloze-cards | U | cloze_cards,cloze_versions | 练习隐藏答案 |
| analytics.metrics.list | GET /analytics/metrics | U | metric_versions | 统一指标 |
| analytics.query | POST /analytics/query | U | metric_snapshots,metric_versions,projection_generations,projection_cursors | 确定性免费 |
| analytics.drilldown | GET /analytics/snapshots/{snapshot_id}/facts | U | metric_fact_links,metric_snapshots | 当前授权 |
| analytics.report.create | POST /reports | U | report_snapshots,report_metrics,metric_snapshots | 私人快照 |
| analytics.reflection.create | POST /reflections | U | reflections | 手写独立 |
| habit.occurrence.check | POST /habits/occurrences/{occurrence_id}/check | U | habit_occurrences,habit_events | 自报不造时长 |
| ai.models.list | GET /ai/models | U | ai_models,ai_model_versions,meter_versions | 真实就绪 |
| ai.conversation.create | POST /ai/conversations | U | ai_conversations,ai_branches | 独立主体 |
| ai.messages.list | GET /ai/branches/{branch_id}/messages | U | ai_branches,ai_messages | 分支授权 |
| ai.branch.create | POST /ai/conversations/{conversation_id}/branches | U | ai_branches,ai_messages | 历史引用 |
| ai.context.authorize | POST /ai/context-grants | U | ai_context_grants,principals | 最小外发 |
| ai.context.revoke | POST /ai/context-grants/{grant_id}/revoke | U | ai_context_grants,principals | 立即撤权 |
| ai.quote.create | POST /ai/quotes | U | ai_quotes,ai_quote_budgets,ai_route_versions,ai_model_versions,meter_versions | 不隐藏收费调用 |
| ai.run.start | POST /ai/runs | U | ai_runs,ai_quotes,quota_reservations,reservation_allocations,campaign_reservations | 原子预占后dispatch |
| ai.run.get | GET /ai/runs/{run_id} | U | ai_runs,ai_messages,usage_settlements | 运行与结算独立 |
| ai.run.events | GET /ai/runs/{run_id}/events | U | ai_run_events,ai_runs | 重放不新run |
| ai.run.cancel | POST /ai/runs/{run_id}/cancel | U | ai_runs,ai_run_attempts | 取消非终态 |
| ai.run.budget.extend | POST /ai/runs/{run_id}/budget-authorizations | U | reservation_authorizations,reservation_allocations,ai_quotes | 追加授权 |
| ai.run.receipt | GET /ai/runs/{run_id}/receipt | U | usage_settlements,meter_events,settlement_allocations | 未知非0 |
| ai.proposal.get | GET /ai/proposals/{proposal_id} | U | ai_proposals,ai_proposal_versions,ai_proposal_items | 最终选择 |
| ai.proposal.revise | POST /ai/proposals/{proposal_id}/revise | U | ai_proposal_versions,ai_proposal_items,ai_proposals | 旧hash失效 |
| ai.proposal.confirm | POST /ai/proposals/{proposal_id}/confirm | U | ai_confirmations,ai_proposals,ai_proposal_versions | 确认不再次计费 |
| ai.proposal.receipts | GET /ai/proposals/{proposal_id}/receipts | U | ai_execution_receipts,command_receipts | 逐组 |
| ai.memory.list | GET /ai/memory | U | ai_memory_items | 用户可控 |
| ai.memory.delete | POST /ai/memory/{memory_id}/delete | U | ai_memory_items,deletion_tombstones | 删除传播 |
| commerce.wallet.get | GET /wallet | U | wallet_accounts,wallet_buckets,quota_scope_versions,quota_scope_meters | 按范围 |
| commerce.wallet.buckets | GET /wallet/buckets | U | wallet_buckets,quota_scope_versions | 期限来源 |
| commerce.wallet.ledger | GET /wallet/ledger | U | wallet_ledger,wallet_buckets | 脱敏 |
| commerce.offers.list | GET /commerce/offers | U | products,sku_versions,tier_versions,tier_entitlements | 只售验收权益 |
| commerce.entitlements.get | GET /entitlements/me | U | entitlement_grants,entitlement_definitions | 有效值来源 |
| commerce.subscription.get | GET /subscriptions/me | U | subscriptions,subscription_terms | 已付期限 |
| commerce.subscription.cycles | GET /subscriptions/{subscription_id}/cycles | U | cycle_grants,wallet_buckets | 真实发放 |
| commerce.order.quote | POST /commerce/quotes | U | order_quotes,sku_versions,campaign_versions | 锁承诺 |
| commerce.order.create | POST /orders | U | purchase_orders,order_quotes | 一报价一订单 |
| commerce.order.get | GET /orders/{order_id} | U | purchase_orders,payment_transactions,order_fulfillments | 付款与履约独立 |
| commerce.payment.start | POST /orders/{order_id}/payment-attempts | U | payment_attempts,payment_channels,purchase_orders | 真实渠道未核关闭 |
| commerce.payment.check | POST /orders/{order_id}/check-payment | U | payment_attempts,payment_transactions,purchase_orders | 服务端查单 |
| commerce.refund.quote | POST /refunds/quote | U | refund_requests,payment_transactions,wallet_buckets | 试算持久化待核 |
| commerce.refund.confirm | POST /refunds/confirm | U | refund_requests,refund_freezes,refund_attempts,payment_transactions | 原交易，真实退款 |
| commerce.refund.get | GET /refunds/{refund_id} | U | refund_requests,refund_attempts | 本人 |
| commerce.code.redeem | POST /commerce/redemptions | U | commercial_codes,commercial_redemptions,campaign_claims | 用途独立 |
| social.friend.request | POST /friend-requests | U | friend_requests,blocks | 陌生私信关闭 |
| social.friend.accept | POST /friend-requests/{request_id}/accept | U | friend_requests,friendships,blocks | 接收人 |
| social.block.create | POST /blocks | U | blocks,friendships,share_grants,principals | 撤权优先 |
| social.rooms.list | GET /rooms | U | rooms,room_memberships | 按可见性 |
| social.room.create | POST /rooms | U | rooms,room_memberships | 容量策略 |
| social.room.join | POST /rooms/{room_id}/join | U | room_memberships,room_join_requests,room_invites,room_invite_redemptions | 成员容量 |
| social.room.join_review | POST /rooms/{room_id}/join-requests/{request_id}/review | U | room_join_requests,room_memberships | 房主协管 |
| social.room.leave | POST /rooms/{room_id}/leave | U | room_memberships,room_positions,room_seat_leases | 不结束计时 |
| social.position.enter | POST /rooms/{room_id}/position/enter | U | position_epochs,room_positions,room_seat_leases | 单位置 |
| social.position.exit | POST /rooms/{room_id}/position/exit | U | room_positions,room_seat_leases | 不退成员 |
| social.room.members.list | GET /rooms/{room_id}/members | U | room_memberships,presence_devices,room_positions,share_grants | 状态必显，隐藏不假离线 |
| social.share.create | POST /share-grants | U | share_grants,principals | 受众恰一、字段授权 |
| social.share.revoke | POST /share-grants/{grant_id}/revoke | U | share_grants,principals | 立即阻断 |
| social.messages.list | GET /message-threads/{thread_id}/messages | U | social_messages,message_threads,blocks,room_memberships | 逐条授权 |
| social.message.send | POST /message-threads/{thread_id}/messages | U | social_messages,message_threads,blocks | 线程幂等 |
| content.feed.list | GET /community/posts | U | publications,publication_versions,blocks | 当前授权 |
| content.publication.create | POST /community/publications | U | publications,publication_versions,publication_assets | 草稿非公开 |
| content.publication.submit | POST /community/publications/{publication_id}/submit | U | publications,publication_versions,moderation_decisions | 审核 |
| content.publication.withdraw | POST /community/publications/{publication_id}/withdraw | U | publications,publication_versions,share_grants | 撤权 |
| content.comment.create | POST /community/publications/{publication_id}/comments | U | comments,publications | 合法跨作者 |
| content.reaction.set | POST /community/publications/{publication_id}/reaction | U | content_reactions,publications | 幂等 |
| content.favorite.set | POST /community/publications/{publication_id}/favorite | U | content_favorites,publications | 收藏不等权限 |
| content.report.create | POST /reports/content | U | reports | 最小证据 |
| content.appeal.create | POST /moderation-actions/{action_id}/appeals | U | appeals,moderation_actions | 本人 |
| incentive.challenges.list | GET /challenges | U | challenge_versions,challenge_participants | 自愿 |
| incentive.challenge.join | POST /challenges/{version_id}/join | U | challenge_participants,challenge_versions | 锁规则 |
| incentive.leaderboard.get | GET /leaderboards/{board_key} | U | leaderboard_generations,leaderboard_entries,share_grants | viewer过滤 |
| incentive.stars.get | GET /stars | U | star_accounts | 非钱非Token |
| incentive.reward.redeem | POST /rewards/{version_id}/redeem | U | reward_redemptions,star_accounts,star_ledger,reward_versions | 虚拟奖励及库存 |
| identity.owner.login | POST /owner/auth/login | C | owner_accounts,principals,auth_credentials,auth_sessions | 独立MFA |
| operations.overview.get | GET /owner/overview | O | service_observations,work_items,projection_generations,active_release_pointers,reconciliation_cases | 行动优先 |
| operations.capabilities.list | GET /owner/capabilities | O | capability_registry,config_definitions | 真实就绪 |
| operations.users.list | GET /owner/users | O | accounts,public_profiles,security_events | 最小字段 |
| operations.support.access | POST /owner/work-items/{work_item_id}/access-grants | O | support_access_grants,work_items,principals | 目的期限 |
| operations.work_item.resolve | POST /owner/work-items/{work_item_id}/resolve | O | work_items,command_receipts | 真实域回执 |
| identity.owner.recovery_assist | POST /owner/recovery-requests/{request_id}/assist | O | recovery_requests,recovery_reviews,work_items | 不代设密码，独审未核关闭 |
| catalog.import.create | POST /owner/catalog/import-jobs | O | catalog_import_jobs,source_documents,objects | 暂存 |
| catalog.release.publish | POST /owner/catalog/releases/{release_id}/publish | O | catalog_releases,catalog_claims,offering_versions | 证据人工核验 |
| content.publication.review | POST /owner/content/versions/{version_id}/review | O | moderation_decisions,publication_versions,publications | 不改作者正文 |
| content.paper.approve | POST /owner/paper-versions/{version_id}/approve | O | paper_publication_approvals,paper_versions,source_documents | 公共卷授权 |
| operations.config.list | GET /owner/config | O | config_definitions,config_versions | 不泄密 |
| operations.config.draft | POST /owner/config/{definition_id}/versions | O | config_definitions,config_versions | 注册schema未闭合关闭 |
| operations.release.create | POST /owner/releases | O | release_bundles,release_items | 版本集合 |
| operations.release.validate | POST /owner/releases/{release_id}/validate | O | release_bundles,release_readiness | 真实依赖 |
| operations.release.approve | POST /owner/releases/{release_id}/approve | O | release_approvals,release_bundles | 高危独审 |
| operations.release.publish | POST /owner/releases/{release_id}/publish | O | release_bundles,release_approvals,release_readiness,active_release_pointers | 重验基线 |
| operations.release.rollback | POST /owner/releases/{release_id}/rollback | O | release_bundles,active_release_pointers | 新版本 |
| operations.studio.pages | GET /owner/studio/pages | O | page_registry,component_registry | 轮播与状态保护 |
| operations.studio.draft | POST /owner/studio/pages/{page_id}/drafts | O | studio_manifests,studio_component_instances,component_registry | 注册schema未闭合 |
| operations.studio.preview | POST /owner/studio/manifests/{manifest_id}/previews | O | studio_preview_sessions,studio_manifests | 合成隔离 |
| operations.ai.provider_draft | POST /owner/ai/providers/{provider_id}/versions | O | ai_provider_versions,ai_providers | 密钥引用/SSRF |
| operations.ai.model_verify | POST /owner/ai/model-versions/{version_id}/verify | O | ai_model_versions,ai_quality_results,background_jobs | 真实能力验收 |
| ai.owner.quote.create | POST /owner/ai/quotes | O | ai_quotes,ai_quote_budgets,ai_route_versions | 只记量 |
| ai.owner.run.start | POST /owner/ai/runs | O | ai_runs,ai_quotes,campaign_reservations | 无用户钱包 |
| ai.owner.run.get | GET /owner/ai/runs/{run_id} | O | ai_runs,usage_settlements | 独立主体 |
| ai.owner.run.events | GET /owner/ai/runs/{run_id}/events | O | ai_run_events,ai_runs | 独立audience |
| ai.owner.run.cancel | POST /owner/ai/runs/{run_id}/cancel | O | ai_runs,ai_run_attempts | 取消非终态 |
| ai.owner.proposal.confirm | POST /owner/ai/proposals/{proposal_id}/confirm | O | ai_confirmations,ai_proposal_versions,ai_proposals | 高危专门确认 |
| commerce.owner.orders.list | GET /owner/commerce/orders | O | purchase_orders,payment_transactions,order_fulfillments | 财务专权 |
| commerce.owner.refund.review | POST /owner/commerce/refunds/{refund_id}/review | O | refund_requests,refund_freezes,payment_transactions | 真实退款另核 |
| commerce.owner.campaign.activate | POST /owner/commerce/campaigns/{version_id}/activate | O | campaign_versions,campaign_budgets,active_release_pointers | 依赖及预算 |
| operations.analytics.summary | GET /owner/analytics/summary | O | metric_versions,metric_snapshots,projection_generations,cost_observations | 脱敏聚合 |
| operations.jobs.list | GET /owner/jobs | O | background_jobs,job_attempts | 真实状态 |
| operations.job.retry | POST /owner/jobs/{job_id}/retry | O | background_jobs,job_attempts,reconciliation_cases | unknown先核对 |
| operations.emergency.stop | POST /owner/capabilities/{capability_id}/emergency-stop | O | emergency_switches,capability_registry | 阻断新动作，保留退款/数据权利 |
| operations.audit.list | GET /owner/audit | O | audit_events | 脱敏 |
| operations.restore.drill | POST /owner/backups/{backup_id}/restore-drills | O | restore_drills,backup_manifests | 隔离演练 |
| commerce.callback.receive | POST /callbacks/payments/{channel_key} | channel | payment_inbox,payment_channels,payment_transactions | 真渠道合同未核关闭 |
## 56项F1命令对应
| 命令 | F1事件 | HTTP或内部 |
|---|---|---|
| identity.registration.confirm | AccountCreated | identity.registration.confirm |
| identity.binding.replace | IdentityBindingChanged | identity.binding.replace |
| identity.session.revoke | SessionRevoked | identity.session.revoke |
| identity.recovery.complete | AccountRecovered | identity.recovery.complete |
| identity.deletion.request | AccountDeletionRequested | identity.deletion.request |
| profile.onboarding.apply | OnboardingApplied | profile.onboarding.apply |
| profile.target.adopt | GoalVersionAdopted | profile.target.adopt |
| profile.preference.update | PreferenceChanged | profile.preference.update |
| catalog.release.publish | CatalogReleasePublished | catalog.release.publish |
| planning.task.create | TaskCreated | planning.task.create |
| planning.task.reschedule | TaskRescheduled | planning.task.reschedule |
| planning.task.complete | TaskCompleted | planning.task.complete |
| planning.task.reopen | TaskReopened | planning.task.reopen |
| planning.series.apply | SeriesVersionApplied | planning.series.apply |
| focus.lease.acquire | FocusLeaseGranted | focus.lease.acquire |
| focus.session.pause_resume | FocusSegmentChanged | focus.session.pause、focus.session.resume |
| focus.session.finish | FocusClosed | focus.session.finish |
| focus.conflict.resolve | FocusFactRevised | focus.conflict.resolve |
| review.entry.capture | MistakeCaptured | review.entry.capture |
| review.occurrence.settle | ReviewSettled | review.occurrence.settle |
| exam.attempt.start | ExamStarted | exam.attempt.start |
| exam.answer.save | ExamAnswerSaved | exam.answer.save |
| exam.attempt.submit | ExamSubmitted | exam.attempt.submit |
| exam.score.revise | ExamScoreRevised | exam.score.revise |
| material.attachment.complete | AttachmentReady | internal:material.attachment.complete |
| material.card.publish | CardVersionCreated | material.card.publish |
| analytics.projection.activate | ProjectionActivated | internal:analytics.projection.activate |
| ai.run.start | AiRunReserved | ai.run.start、ai.owner.run.start |
| ai.run.cancel | AiCancellationRequested | ai.run.cancel、ai.owner.run.cancel |
| ai.proposal.confirm | AiProposalConfirmed | ai.proposal.confirm、ai.owner.proposal.confirm |
| ai.proposal.execute | AiProposalApplied | internal:ai.proposal.execute |
| commerce.usage.reserve | QuotaReserved | internal:commerce.usage.reserve |
| commerce.usage.settle | AiRunSettled | internal:commerce.usage.settle |
| social.friend.accept | FriendshipCreated | social.friend.accept |
| social.room.join | RoomMemberJoined | social.room.join |
| social.position.enter | RoomPositionChanged | social.position.enter |
| social.share.revoke | ShareRevoked | social.share.revoke |
| content.publication.review | ContentReviewDecided | content.publication.review |
| incentive.award.grant | StarsGranted | internal:incentive.award.grant |
| incentive.award.reverse | StarsReversed | internal:incentive.award.reverse |
| habit.occurrence.check | HabitChecked | habit.occurrence.check |
| commerce.order.create | OrderCreated | commerce.order.create |
| commerce.payment.verify | PaymentVerified | internal:commerce.payment.verify |
| commerce.order.fulfill | OrderFulfilled | internal:commerce.order.fulfill |
| commerce.subscription.grant_cycle | CycleQuotaGranted | internal:commerce.subscription.grant_cycle |
| commerce.refund.confirm | RefundSubmitted | commerce.refund.confirm |
| commerce.refund.reconcile | RefundResolved | internal:commerce.refund.reconcile |
| commerce.campaign.activate | CampaignActivated | commerce.owner.campaign.activate |
| operations.release.publish | ReleaseActivated | operations.release.publish |
| operations.release.rollback | ReleaseRolledBack | operations.release.rollback |
| operations.work_item.resolve | WorkItemResolved | operations.work_item.resolve |
| operations.job.retry | JobRetryScheduled | operations.job.retry |
| operations.data.export | DataExportRequested | operations.data.export |
| operations.data.import_confirm | DataImportResolved | operations.data.import_confirm |
| operations.data.delete | DataDeletionRequested | operations.data.delete |
| notification.deliver | NotificationDeliveryChanged | internal:notification.deliver |
## 内部合同（非HTTP）
| 命令 | 事件 | 领域 | F2实体 | 守卫 |
|---|---|---|---|---|
| material.attachment.complete | AttachmentReady | attachment | objects,upload_intents,object_references | 扫描通过才ready |
| analytics.projection.activate | ProjectionActivated | analytics | projection_generations,projection_cursors,metric_snapshots | 完整校验后单指针 |
| ai.proposal.execute | AiProposalApplied | ai | ai_confirmations,ai_execution_receipts,command_receipts | 确认后领域编排 |
| commerce.usage.reserve | QuotaReserved | commerce | wallet_accounts,wallet_buckets,quota_reservations,reservation_allocations | 同事务，不开放HTTP |
| commerce.usage.settle | AiRunSettled | commerce | usage_settlements,settlement_allocations,wallet_ledger,meter_events | 真实交付唯一结算 |
| incentive.award.grant | StarsGranted | incentive | award_eligibilities,star_accounts,star_ledger | 唯一资格 |
| incentive.award.reverse | StarsReversed | incentive | award_eligibilities,star_accounts,star_ledger | 不负余额 |
| commerce.payment.verify | PaymentVerified | commerce | payment_inbox,payment_transactions,purchase_orders | 验签查单 |
| commerce.order.fulfill | OrderFulfilled | commerce | order_fulfillments,entitlement_grants,wallet_buckets,wallet_ledger | 真实核验 |
| commerce.subscription.grant_cycle | CycleQuotaGranted | commerce | subscription_terms,cycle_grants,wallet_buckets | 稳定slot |
| commerce.refund.reconcile | RefundResolved | commerce | refund_attempts,refund_requests,refund_freezes,wallet_ledger | 真实退款 |
| notification.deliver | NotificationDeliveryChanged | notification | notification_deliveries,notifications | 未知先核 |
| exam.attempt.submit.deadline | ExamSubmitted | exam | exam_attempts,exam_submissions,submission_answers | 截止服务复用正式提交 |
| ai.attempt.dispatch | AiAttemptDispatched | ai | ai_run_attempts,ai_runs,quota_reservations | 持久意图及epoch |
| operations.data.erase_item | DataItemErased | operations | data_request_items,deletion_tombstones | 逐域删除 |
| operations.outbox.consume | EventConsumed | operations | domain_outbox,consumer_inbox | 效果与inbox同事务 |
上传complete只待扫描，AttachmentReady由实际扫描worker产生。pause/resume拆入口同领域服务。Owner run不产生用户预占，事件AiOwnerRunAccepted而非AiRunReserved。新增HTTP尚待完整专门状态/事件及字段级映射。