# F3 v2.7.7 优先接口闭环候选
源研时 main 68a8279803bf0ec964a56b7ce3ed35bf020d2706，已批准555原子方向、31行整改队列；本卷展开为32固定操作（pause/resume各自固定路径），不是批准部署。与258现有operationId及规范化method/path逐项对照无重叠（远程检查）；本地OpenAPI是独立增量，尚未并入正式七卷。实际权威字段参照70–75；F2仍295候选表，不创建实际表。所有权限名、路径、枚举、hash格式、参数上限及未决实现均候选。

## 共同合同
Actor从真实会话注入；U与O独立audience，Owner委派不自动授私有数据。GET及material.selection.get是确定性只读，普通业务免费；带Idempotency-Key的写命令同键同规范业务载荷返回安全回执，异载荷409；先重验当前授权。所有写都以对象状态及revision确定CAS，外部网络不进入数据库长事务；Outbox同事实提交；202仅受理（本批没有伪称外部已完成）。请求/响应逐字段见[机器合同](../contracts/openapi-f3-priority.candidate.json)与[根字段追踪](104-f3-priority-field-trace.tsv)；嵌套子字段还需逐Schema域验证。唯一主键/字段同名不构成授权。实际运行、标准OAS元Schema全量验证未执行。

| 操作 | 路径 | 受众 | 父决策 | 状态机 | 事务 | 事件条件 | 余项/阻断 |
|---|---|---|---|---|---|---|---|
| ai.owner.conversation.create | POST /owner/ai/conversations | O | OWN-D10 | SM21/SM23 related | local+TX17 | AiConversationCreated | Owner session MFA and delegated permissions remain F0; validate active_branch composite lineage. |
| ai.owner.messages.list | GET /owner/ai/branches/{branch_id}/messages | O | OWN-D10 | SM21 related | read snapshot | none | Complete Owner block-kind projection and redaction policy still missing. |
| ai.owner.context.authorize | POST /owner/ai/context-grants | O | AI-D06,OWN-D10 | SM21 related | authorization linearization+TX17 | AiContextGranted | Owner context reference registry, purpose/provider binding and dedicated egress consent lifecycle need approval. |
| ai.conversations.list | GET /ai/conversations | U | AI-D07 | SM21 related | read snapshot | none | 业务/权限及真实测试待验 |
| ai.memory.save | POST /ai/memory | U | AI-D07 | memory lifecycle candidate | authorization+TX17 | AiMemorySaved | Consent version evidence link, expiry and permitted memory categories need dedicated registry. |
| planning.task.start | POST /tasks/{task_id}/start | U | PLAN-D02 | SM10 | TX03 | TaskStarted | 业务/权限及真实测试待验 |
| planning.task.pause | POST /tasks/{task_id}/pause | U | PLAN-D02 | SM10 | TX03 | TaskPaused | 业务/权限及真实测试待验 |
| planning.task.archive | POST /tasks/{task_id}/archive | U | PLAN-D02 | SM10 | TX03 | TaskArchived | Archive allowed source-state choice is candidate; active-task archive semantics need decision. |
| planning.task.split.preview | POST /tasks/{task_id}/split-previews | U | PLAN-D04 | SM10 + draft candidate | TX03 preview only | none (private draft) | obligation_parts lacks allocation weight/criterion and split lineage contract; no frozen formula for original obligation fulfillment; preview+apply blocked. |
| planning.task.split.apply | POST /planning/split-previews/{draft_id}/apply | U | PLAN-D04 | SM10 + draft consumption | TX03 | TaskSplitApplied | Same allocation/lineage model gap as preview; no implementation until accounting and partial fulfillment rule verified. |
| planning.series.create | POST /planning/series | U | PLAN-D05 | SM11 | TX03 | SeriesCreated | Task template construction, local time/DST behavior, skipped dates, horizon and max recurrence remain candidate; no arbitrary RRULE execution. |
| focus.fact.revise | POST /focus/sessions/{session_id}/revise | U | FOCUS-D05 | SM14 | TX04 | FocusFactRevised only on actual accepted revision; candidate not authority | Candidate source/version binding and old fact retention/eligibility policy must be fixed before enabling. |
| focus.fact.delete | POST /focus/sessions/{session_id}/delete | U | FOCUS-D05 | SM14 | TX16+TX04 (lock graph pending) | FocusFactRevised(change_kind=voided) after actual commit | Legal retention/authorization ordering and confirmation proof not frozen. |
| review.cycle.pause | POST /review/cycles/{cycle_id}/pause | U | REV-D04 | SM15 | TX05 | ReviewCyclePaused | 业务/权限及真实测试待验 |
| review.cycle.resume | POST /review/cycles/{cycle_id}/resume | U | REV-D04 | SM15 | TX05 | ReviewCycleResumed | 业务/权限及真实测试待验 |
| review.history.list | GET /review/targets/{target_id}/history | U | REV-D05 | SM16 | read snapshot | none | 业务/权限及真实测试待验 |
| review.plan.preview | POST /review/plan-previews | U | REV-D07 | SM15/SM16 | TX03 preview / review read | none (private preview) | Review target-to-profile join/filter and estimate source, stable adoption/uniqueness and draft schema need detail. |
| exam.writer.takeover | POST /exam-attempts/{attempt_id}/writer-takeover | U | EXM-D05 | SM17 | TX06 | ExamWriterTakenOver | F0/confirmation mechanism and deadline/takeover race still untested. |
| exam.answer.candidate.submit | POST /exam-attempts/{attempt_id}/answer-candidates | U | EXM-D05 | SM17 | TX06 separate candidate | ExamAnswerCandidateRecorded | Independent exam_answer_candidates model not in 295-table F2 baseline; candidate retention and strict scoring rule not approved. |
| exam.answer.candidate.resolve | POST /exam-answer-candidates/{candidate_id}/resolve | U | EXM-D05 | SM17 | TX06 candidate only | ExamAnswerCandidateResolved | New candidate entity and policy not approved; do not accept a promote-to-strict action. |
| exam.score.suggest | POST /exam-attempts/{attempt_id}/score-suggestions | U | EXM-D03 | SM17/SM23 | TX09 draft only | none (score proposal only) | Run purpose/attempt binding, scoring rubric schema and proposal-specific target fields still require approval. |
| material.selection.get | POST /material-versions/{version_id}/selection | U | MAT-D02 | SM18 related | read snapshot | none | Locator offset unit/codepoint normalization, page count/bounds and extractor version need approval; no URL-fetch shortcut. |
| material.bookmark.create | POST /material-versions/{version_id}/bookmarks | U | MAT-D02 | SM18 related | local+TX17 | MaterialBookmarkCreated | Cross-owner shared material annotation reference must be explicitly permitted with ABAC, not naive same-account FK. |
| sync.snapshot.get | GET /sync/snapshots/{snapshot_id} | U | PREF-D03 | SM41 | TX16/TX17 read/authorization | none | F2 lacks persistent snapshot-watermark/device/stream binding and separate authorization endpoint; keep closed. |
| social.friend.remove | POST /friends/{friendship_id}/remove | U | SOC-D01 | SM25 adjacent friendship lifecycle | TX13 | FriendshipRemoved | Dependency provenance for relationship-derived grants not explicit in share_grants; precise revocation scope needs F2. |
| social.room.dissolve | POST /rooms/{room_id}/dissolve | U | SOC-D02 | SM26/SM27/SM28 | TX13 | RoomDissolved | Large-room cleanup strategy, shared authority epoch/confirmation proof and room terminal enum need validation. |
| incentive.challenge.withdraw | POST /challenges/{version_id}/withdraw | U | SOC-D09 | SM30 participant lifecycle | TX14+authorization | ChallengeParticipationWithdrawn | Boundary of earned vs unearned rewards on withdrawal and privacy suppression must be approved. |
| commerce.subscription.renew_quote | POST /subscriptions/{subscription_id}/renew-quote | U | COM-D03,COM-D10 | SM33/SM34 | TX11 read/quote binding | none (quote intent only) | order_quotes lacks purpose,target_subscription_id, source term revisions, proposed boundaries, compatibility policy; no real sale until added/validated. |
| commerce.subscription.cancel_renewal | POST /subscriptions/{subscription_id}/cancel-renewal | U | COM-D10 | SM33 renewal independent | TX11 plus external mandate intent (future) | none in manual mode; future actual cancellation event after evidence | Auto-renew mandate entity/provider proof and consent not approved; operation remains closed for auto mode. |
| operations.release.diff | GET /owner/releases/{release_id}/diff | O | OWN-D06 | SM38 | TX15 consistent read | none | Typed domain dependency references and safe value/impact diff missing; only metadata candidate. |
| operations.work_items.list | GET /owner/work-items | O | OWN-D08 | SM39 | read snapshot | none | 业务/权限及真实测试待验 |
| profile.preference.reset | POST /me/preferences/reset | U | PREF-D02 | SM08 related | TX03 candidate + auth | PreferenceChanged per actual changed definition (ordinal/id unique) | Explicit reset marker/version, absent row CAS and default/inheritance semantics must prevent stale offline resurrection. |

## 逐操作守卫及失败
### ai.owner.conversation.create
Owner principal/audience from validated session; create root branch and conversation atomically; no wallet and no model call. Conversation creation alone is ordinary UI operation.

- 数据范围：ai_conversations, ai_branches, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Owner session MFA and delegated permissions remain F0; validate active_branch composite lineage.

### ai.owner.messages.list
Current Owner principal must own branch and conversation audience owner; redact secret-bearing blocks; no user chat lookup; stable sequence order and cursor scope; system/tool private internals not returned.

- 数据范围：ai_branches, ai_messages, ai_conversations, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Complete Owner block-kind projection and redaction policy still missing.

### ai.owner.context.authorize
Allow registered operations metadata only; purpose and current delegation verified; never grants user private content, raw secrets or privilege escalation; external flag alone does not authorize egress; recheck every tool read and external transfer.

- 数据范围：ai_context_grants, ai_conversations, principals, role_grants。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Owner context reference registry, purpose/provider binding and dedicated egress consent lifecycle need approval.

### ai.conversations.list
Current user principal only; cursor scoped to stable creation ordering plus id; no Owner conversations; only metadata; branch id must belong to same conversation.

- 数据范围：ai_conversations, ai_branches, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### ai.memory.save
Explicit user action, current consent version and policy, no automatic sensitive-memory capture; memory item kind set by server; no external transmission by save; delete/revoke blocks future context.

- 数据范围：ai_memory_items, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Consent version evidence link, expiry and permitted memory categories need dedicated registry.

### planning.task.start
Own task and current profile scope; only todo; no implicit timer start/pause/stop, no due/original date change; archive uses archived_at separate from state; same-key replay only; running focus not silently altered.

- 数据范围：tasks, task_events, plan_obligations。
- 失败：STATE_CONFLICT；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### planning.task.pause
Own task and current profile scope; only in_progress; no implicit timer start/pause/stop, no due/original date change; archive uses archived_at separate from state; same-key replay only; running focus not silently altered.

- 数据范围：tasks, task_events, plan_obligations。
- 失败：STATE_CONFLICT；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### planning.task.archive
Own task and current profile scope; only terminal done/canceled (candidate restriction; active tasks require explicit resolution); no implicit timer start/pause/stop, no due/original date change; archive uses archived_at separate from state; same-key replay only; running focus not silently altered.

- 数据范围：tasks, task_events, plan_obligations。
- 失败：STATE_CONFLICT；统一82错误规则。
- 缺口：Archive allowed source-state choice is candidate; active-task archive semantics need decision.

### planning.task.split.preview
Original task remains history; preview checks unique client_part_key, own task, actual remaining work and existing facts; parts never duplicate completed work; no formal task write. Estimate null remains unknown, not zero.

- 数据范围：tasks, plan_obligations, obligation_parts, planning_drafts。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：obligation_parts lacks allocation weight/criterion and split lineage contract; no frozen formula for original obligation fulfillment; preview+apply blocked.

### planning.task.split.apply
Recheck draft expiry/hash, draft revision and source task revisions; atomic creation of children and original obligation mapping; preserve historical task and time evidence; no duplicate denominator; no auto redistribution of completed evidence.

- 数据范围：planning_drafts, tasks, task_events, plan_obligations, obligation_parts。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Same allocation/lineage model gap as preview; no implementation until accounting and partial fulfillment rule verified.

### planning.series.create
Validate profile, timezone IANA, recurrence intervals and exclusive end/count, missing monthly day and DST candidate policy; atomic root + version; worker finite materialization by stable occurrence key, not synchronous unbounded generation.

- 数据范围：recurring_series, series_versions, series_occurrences, study_profiles。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Task template construction, local time/DST behavior, skipped dates, horizon and max recurrence remain candidate; no arbitrary RRULE execution.

### focus.fact.revise
Only own closed fact; server checks positive half-open intervals, time rule, overlap with all current effective intervals and original source. Candidate evidence cannot become server_observed because it was edited; accepted old fact remains effective until explicit atomic replacement. Awards reconsidered independently.

- 数据范围：focus_sessions, focus_fact_versions, focus_accepted_intervals, focus_candidates, focus_conflicts, award_eligibilities。
- 失败：INTERVAL_CONFLICT, LEASE_LOST；统一82错误规则。
- 缺口：Candidate source/version binding and old fact retention/eligibility policy must be fixed before enabling.

### focus.fact.delete
Void effective fact and revoke relevant sharing synchronously, preserve lawful minimum audit/tombstone; no active-session hard-delete shortcut; affected dates and competition eligibility recompute, never negative balance; actual erasure separate request.

- 数据范围：focus_sessions, focus_fact_versions, focus_accepted_intervals, deletion_tombstones, award_eligibilities。
- 失败：STEP_UP_REQUIRED；统一82错误规则。
- 缺口：Legal retention/authorization ordering and confirmation proof not frozen.

### review.cycle.pause
Current cycle belongs to caller; active->paused; target→cycle lock serializes with settle and defer; preserve original_due/current due and existing official outcomes. Resume does not create duplicate occurrence or automatically mark overdue failure.

- 数据范围：review_targets, review_cycles, review_occurrences, review_schedule_events, review_settlements。
- 失败：STATE_CONFLICT；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### review.cycle.resume
Current cycle belongs to caller; paused->active; target→cycle lock serializes with settle and defer; preserve original_due/current due and existing official outcomes. Resume does not create duplicate occurrence or automatically mark overdue failure.

- 数据范围：review_targets, review_cycles, review_occurrences, review_schedule_events, review_settlements。
- 失败：STATE_CONFLICT；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### review.history.list
Only own review target; no answer body by default; attempts (including free/redo/candidate) and settlements distinct. Cursor pages attempts by received_at/id; include only settlements tied to returned attempts, not separately paginated totals.

- 数据范围：review_targets, review_cycles, review_occurrences, review_attempts, review_settlements。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### review.plan.preview
Deterministic query/preview free; only own profile targets, current policy and eligible due items; unknown time separate; no formal review result, no duplicate task, no new focus fact. Adoption separate confirmed plan command with source-key uniqueness.

- 数据范围：review_targets, review_cycles, review_occurrences, review_attempts, planning_drafts, tasks, study_profiles。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Review target-to-profile join/filter and estimate source, stable adoption/uniqueness and draft schema need detail.

### exam.writer.takeover
Active attempt only; current verified device belongs to principal; purpose-bound confirmation binds old epoch, new device and current revision; atomic monotonic epoch update; never extend deadline or erase answers; post-deadline cannot regain write authority.

- 数据范围：exam_attempts, exam_answer_versions, exam_submissions, devices, principals。
- 失败：LEASE_LOST, EXAM_DEADLINE, STEP_UP_REQUIRED；统一82错误规则。
- 缺口：F0/confirmation mechanism and deadline/takeover race still untested.

### exam.answer.candidate.submit
Own attempt fixed paper item; evidence refs authorized; client time/epoch not trusted. Unique attempt/device/client key; never touch official answer_versions, submission manifest or score. Candidate available after cutoff subject to retention; no automatic strict credit.

- 数据范围：exam_attempts, exam_answer_versions, exam_submissions, paper_items, devices。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Independent exam_answer_candidates model not in 295-table F2 baseline; candidate retention and strict scoring rule not approved.

### exam.answer.candidate.resolve
Only candidate owner, explicit choice; preserve sealed official answers and score; candidate may be retained as non-strict evidence, not promoted to strict official answer. Any score revision separate confirmed domain command.

- 数据范围：exam_attempts, exam_submissions, exam_score_versions。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：New candidate entity and policy not approved; do not accept a promote-to-strict action.

### exam.score.suggest
Only after submission and strict answer-access eligibility; confirmed_run_id must be own, approved purpose, eligible completed delivery and sources fixed to attempt; no new AI charge, no re-dispatch, no official score write; user confirms separately.

- 数据范围：exam_attempts, exam_submissions, exam_score_versions, ai_runs, ai_proposals, ai_proposal_versions, ai_proposal_items。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Run purpose/attempt binding, scoring rubric schema and proposal-specific target fields still require approval.

### material.selection.get
Read-only deterministic extraction; current version, object and field permission, exact text-layer bounds; no external AI or OCR on ordinary query; grant is additional scope not substitute for ownership; no text layer means unavailable, not hallucinated.

- 数据范围：material_versions, material_annotations, share_grants, ai_context_grants。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Locator offset unit/codepoint normalization, page count/bounds and extractor version need approval; no URL-fetch shortcut.

### material.bookmark.create
Reuse annotations kind=bookmark; caller owns bookmark (not necessarily shared source), source access rechecked; no original document mutation; fixed source version; after source revoke hide inaccessible excerpt; bookmark is not perpetual grant.

- 数据范围：material_versions, material_annotations, share_grants。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Cross-owner shared material annotation reference must be explicitly permitted with ABAC, not naive same-account FK.

### sync.snapshot.get
Snapshot request owned and scoped to same device/stream/epoch; only ready artifact from same consistent read/watermark can be downloaded. GET must not create grant; download_id only preexisting valid grant or null; separate explicit authorize command may be required. Preserve queued local ops on expired snapshot.

- 数据范围：data_requests, export_artifacts, download_grants, sync_stream_heads, sync_devices, principals。
- 失败：SYNC_CURSOR_EXPIRED；统一82错误规则。
- 缺口：F2 lacks persistent snapshot-watermark/device/stream binding and separate authorization endpoint; keep closed.

### social.friend.remove
Caller is one of account_low/high, lock both subjects; revoke only relationship-dependent sharing grants, not unrelated public grants; pending requests cannot become accepted via old proof; no automatic block or restore on re-friend.

- 数据范围：friendships, share_grants, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Dependency provenance for relationship-derived grants not explicit in share_grants; precise revocation scope needs F2.

### social.room.dissolve
Current host only, explicit confirmation binds room revision and consequences; revoke admission, invites, roles, positions, media and room-scoped grants; authority denial atomic before async cleanup; historical personal focus and records remain; never silently terminate personal timer.

- 数据范围：rooms, room_memberships, room_positions, room_seat_leases, room_invites, room_join_requests, media_grants, share_grants, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Large-room cleanup strategy, shared authority epoch/confirmation proof and room terminal enum need validation.

### incentive.challenge.withdraw
Own enrollment by account+version; CAS participant not challenge version. Stop new competition participation and public projection; keep personal facts. Existing earned awards governed by locked policy, not automatically confiscated; reward adjudication independent.

- 数据范围：challenge_participants, award_eligibilities, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Boundary of earned vs unearned rewards on withdrawal and privacy suppression must be approved.

### commerce.subscription.renew_quote
Only own subscription, same compatible tier; active or eligible expired renewal policy separately defined; use last valid term boundary/calendar anchor, lock price and promised terms; quote is not payment, no entitlement or token grant. Accept order must honor same target subscription and term revisions, not recalc silently.

- 数据范围：subscriptions, subscription_terms, order_quotes, sku_versions, tier_versions, purchase_orders。
- 失败：QUOTE_EXPIRED, PAYMENT_UNKNOWN；统一82错误规则。
- 缺口：order_quotes lacks purpose,target_subscription_id, source term revisions, proposed boundaries, compatibility policy; no real sale until added/validated.

### commerce.subscription.cancel_renewal
First release manual only; if no auto mandate, idempotent not_enabled and preserve terms. Future auto mode must revoke actual provider mandate, unknown remains cancel_pending, never say canceled before provider evidence. No refund or term truncation.

- 数据范围：subscriptions, subscription_terms。
- 失败：UPSTREAM_UNKNOWN；统一82错误规则。
- 缺口：Auto-renew mandate entity/provider proof and consent not approved; operation remains closed for auto mode.

### operations.release.diff
Current delegated release scope and environment; compare recorded base and candidate versions, not current mutable arbitrary state. Redact secrets and sensitive segments; typed domain dependencies readiness not inferred from config refs; unknown remains unknown.

- 数据范围：release_bundles, release_items, release_readiness, config_versions, config_definitions, role_grants。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Typed domain dependency references and safe value/impact diff missing; only metadata candidate.

### operations.work_items.list
Only assigned/authorized domain work items, not all user histories; subject account and domain receipt omitted by default; separate scoped evidence query; state filter registered; stable cursor tied to scope and permission epoch.

- 数据范围：work_items, role_grants, principals。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：具体枚举、并发和负例验收未运行。

### profile.preference.reset
All targets unique by definition ID (semantic), scope identity verified, safe registered settings only. All-or-nothing CAS reset to inherit defaults; never delete business data or silently re-enable privacy/permission/fees; sensitive preference dedicated flow; emit only actually changed keys.

- 数据范围：preference_definitions, preference_values, principals, study_profiles, devices。
- 失败：STATE_CONFLICT/REVISION_CONFLICT（写操作）或RESOURCE_NOT_FOUND（查询）；统一82错误规则。
- 缺口：Explicit reset marker/version, absent row CAS and default/inheritance semantics must prevent stale offline resurrection.
