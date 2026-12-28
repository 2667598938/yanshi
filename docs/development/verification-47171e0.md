# 研时交付矩阵复核

[候选 47171e0](https://github.com/2667598938/yanshi/commit/47171e0d462b5654f462f7df9039216fb0d49d4a) · [变更范围](https://github.com/2667598938/yanshi/compare/5e30cdb89324c1e55519daa477979ea64f41df56...47171e0d462b5654f462f7df9039216fb0d49d4a) · [运行结果和限制](backend-readiness.md)

逐项复核 46 条矩阵记录。23 条此前没有定向运行记录，其余为已有项目补证。编号取自[交付矩阵](../specification-baseline/management/DELIVERY-CROSSWALK.tsv)。F5 的验证限于下列行为，不推断整条候选合同通过。正式验收新增 0。

以下测试取自同一次完整 SQLite 回归。每项以模块和函数定位，参数化分支保留在原用例内。前端和浏览器覆盖另列，跨组重叠不累加。

## L1 院校与专业

CAT-D05-R05、PLAN-D03-R02

个人改动不覆盖共享示例，自建目标与内置学校并存，另一账号读取自建目标返回 404。数学目标 125 分、实得 110 分时缺口为 15 分，按选中科目确认。切校重存目标后旧计划快照失效，异账号确认和不可见院校均被拒绝。

续核完整招生年度、专业方向、跨端目标切换和正式目录采纳。

- [test_group_v1.py](../../server/app/tests/test_group_v1.py) · `test_personal_schools_unlimited_delete_no_reseed_and_images`
- [test_schools.py](../../server/app/tests/test_schools.py) · `test_custom_school_and_dream_choice_survive_backfill`
- [test_schools.py](../../server/app/tests/test_schools.py) · `test_views_reference_examples_and_only_a_personal_edit_creates_an_override`
- [test_weekly_plan.py](../../server/app/tests/test_weekly_plan.py) · `test_school_switch_missing_catalog_and_account_scope`
- [test_weekly_plan.py](../../server/app/tests/test_weekly_plan.py) · `test_week_preview_uses_evidence_and_confirm_is_atomic`

## L2 分科计划

PLAN-D03-R03、PLAN-D03-R05

按 5、25、60 分钟等预算核对 12 科已排与未排原因，区分已有任务、上限、时间不足和零预算。

续核固定日程不可满足时的选择、跨设备取消和个人调节。

- [test_weekly_plan.py](../../server/app/tests/test_weekly_plan.py) · `test_week_coverage_reconciles_every_subject_without_extending_budget`
- [test_weekly_plan.py](../../server/app/tests/test_weekly_plan.py) · `test_day_cap_and_existing_tasks_are_distinct_from_time_shortage`
- [test_weekly_plan.py](../../server/app/tests/test_weekly_plan.py) · `test_usage_reservation_exam_limit_and_zero_budget`

## L3 每日任务

PLAN-D01-R02、PLAN-D02-R01

独立任务改期保留原定日和截止，旧端改名保留排期。月末续排按同一请求回放，跨端模板逐项回查。

续核完成时点、原承诺兑现分母、离线拆分与归档。

- [test_sync_conflict.py](../../server/app/tests/test_sync_conflict.py) · `test_task_scheduling_keeps_deadline_original_day_and_revision`
- [test_task_series.py](../../server/app/tests/test_task_series.py) · `test_roll_series_retains_calendar_and_stable_members`
- [test_series_scope.py](../../server/app/tests/test_series_scope.py) · `test_template_preview_reports_current_saved_nodes_across_devices`

## L4 专注

FOCUS-D03-R01、FOCUS-D03-R04、FOCUS-D04-R03

两设备竞争只有一个有效计时。按开始时间隔离旧租约，旧端不能覆盖或释放新计时。重叠区间待核时不计秒，裁决后只保留四段各 1,500 秒，重用编号的旧请求不能结算。

续核租约代次递增、锁屏实机、时区切换及多端显式接管与镜像。

- [test_integrity_workflows.py](../../server/app/tests/test_integrity_workflows.py) · `test_two_devices_racing_for_global_timer_have_exactly_one_winner`
- [test_integrity_workflows.py](../../server/app/tests/test_integrity_workflows.py) · `test_stale_lease_timestamp_cannot_overwrite_or_release_and_sync_closes_lease`
- [test_integrity_workflows.py](../../server/app/tests/test_integrity_workflows.py) · `test_chained_overlap_can_keep_non_overlapping_records_and_drop_bridge`
- [test_integrity_workflows.py](../../server/app/tests/test_integrity_workflows.py) · `test_resolve_offline_group_is_atomic_and_fits_operation_key`
- [test_integrity_workflows.py](../../server/app/tests/test_integrity_workflows.py) · `test_stale_offline_batch_cannot_settle_a_reused_timer_id`

## L5 错题和卡片

REV-D04、REV-D04-R04、CLZ-D01、CLZ-D01-R04、REV-D05-R01、REV-D05-R02、REV-D06-R01

错题重放不重复推进，卡片接口同轮并发一成一拒。卡片的自由作答、提示和揭示独立记录。修复新卡省略轮次和已完成周期回执。

续核同一错题多次自由练习、旧端未上报辅助、跨设备离线裁决和暂停延期期间的实机提醒。

- [test_spaced_review.py](../../server/app/tests/test_spaced_review.py) · `test_review_due_cas_replay_and_account_isolation`
- [test_cloze_review.py](../../server/app/tests/test_cloze_review.py) · `test_cloze_review_formal_and_free`
- [test_cloze_review.py](../../server/app/tests/test_cloze_review.py) · `test_cloze_attempt_validation_and_old_version`
- [test_cloze_review.py](../../server/app/tests/test_cloze_review.py) · `test_whole_card_reveal_due_version_and_account`
- [test_cloze_review.py](../../server/app/tests/test_cloze_review.py) · `test_card_restart_keeps_old_receipts_and_rejects_late_aids`

## L6 严格模考

EXM-D02-R05、EXM-D05-R01、EXM-D05-R02、EXM-D05-R03、EXM-D05-R04、EXM-D05-R05

截止独立于普通计时。显式接管拒绝旧会话，同一保存命令不重复升版，重放开考读取当前状态。并发手动交卷只接受一次。迟到稿不进入封卷，切回页面按场次隔离候选。

受控时钟不能代替三小时实机。续核手动提交与自动封卷同时发生、固定逐题清单、持续前台异端开考、长期断线与逐题离线裁决。

- [test_strict_exam.py](../../server/app/tests/test_strict_exam.py) · `test_strict_deadline_isolation_and_freeze`
- [test_strict_exam.py](../../server/app/tests/test_strict_exam.py) · `test_strict_session_transfer_and_concurrent_submit`
- [test_strict_exam.py](../../server/app/tests/test_strict_exam.py) · `test_long_answer_exact_cutoff_after_relogin`

## L7 成绩

EXM-D03、EXM-D03-R01、EXM-D03-R04、EXM-D04-R03、EXM-D04-R04、STAT-D05-R02

按科目、年份和满分核复刷，缺满分不造分，保留零分差和可追溯的前次编号。封卷自评另存修订记录。异端改答案键后重放旧自评须再查最新版本。

同分制不保证试卷版本、难度或模式一致。续核外来试卷评分依据、长期离线多版本合并和跨端持续同步。

- [test_exam_scores.py](../../server/app/tests/test_exam_scores.py) · `test_competing_choice_keys_and_late_receipt`
- [test_exam_scores.py](../../server/app/tests/test_exam_scores.py) · `test_personal_scoring_basis_retains_versions_and_legacy_retry`
- [test_study_analysis.py](../../server/app/tests/test_study_analysis.py) · `test_retest_explains_missing_or_incompatible_history`
- [test_study_analysis.py](../../server/app/tests/test_study_analysis.py) · `test_retest_uses_nearest_lower_attempt_id_and_preserves_zero_delta`

## L8 薄弱点

STAT-D01-R04

按章节分页回查本人有效失分依据，排除他人记录和已删除内容，旧掌握不遮蔽后续新增失分。

续核跨报告、导出和快照的证据版本、数据水位及删除传播。

- [test_study_analysis.py](../../server/app/tests/test_study_analysis.py) · `test_weak_evidence_paginates_own_live_records_within_chapter`
- [test_study_analysis.py](../../server/app/tests/test_study_analysis.py) · `test_legacy_mastery_cannot_hide_new_evidence_from_next_week`

## 身份与恢复

AUTH-D04、AUTH-D09、AUTH-D04-R03、AUTH-D09-R01

同号新建与建号审计矛盾、原确认过期或被延长均转人工。锁内复查资格，投递途中策略轮换不可激活原工单。

续核历史缺证、重授权及真实渠道。不可从当前邮箱或角色反推历史。

- [test_email_binding.py](../../server/app/tests/test_email_binding.py) · `test_registration_requires_original_account_and_audit`
- [test_email_binding.py](../../server/app/tests/test_email_binding.py) · `test_incomplete_confirmation_cannot_authorize_recovery`
- [test_email_binding.py](../../server/app/tests/test_email_binding.py) · `test_recovery_eligibility_rechecks_owner_before_disclosure`
- [test_owner_recovery.py](../../server/app/tests/test_owner_recovery.py) · `test_policy_rotated_during_delivery_cannot_activate`

## 订单与退款

COM-D11、COM-D11-R02、COM-D11-R03、COM-D11-R04、COM-D11-R05

原失败单查单前恢复冻结，超时、金额矛盾、异常状态及残留代次不得重发。成功只冲正一次，历史部分退款申请和原交易不一致时停止试算。

进程中断为残留代次模拟。续核真实商户缺字段回执、多笔部分退款和权益对账，未知不得重发或清账。

- [test_refund_recovery.py](../../server/app/tests/test_refund_recovery.py) · `test_failed_refund_query_cannot_reopen_submission`
- [test_refund_recovery.py](../../server/app/tests/test_refund_recovery.py) · `test_interrupted_submission_allows_success_query_only`
- [test_refund_recovery.py](../../server/app/tests/test_refund_recovery.py) · `test_conflicting_channel_result_waits_for_original_receipt`
- [test_refund_recovery.py](../../server/app/tests/test_refund_recovery.py) · `test_partial_history_requires_consistent_original_evidence`

## 赠额与结算

AI-D10、AI-D10-R02、AI-D10-R03、AI-D10-R04

不接受经办账号建立前的赠额。合成模型拒绝过期或上下文变动的报价，余额不足无调用，跨桶预占、结算、释放和重放逐项核对。

仍需经办时点的授权档案和独立账单。双桶均为赠额，未覆盖购买桶、混合运行、真实计费或 Owner 全部预算。

- [test_wallet_source.py](../../server/app/tests/test_wallet_source.py) · `test_grant_retry_rejects_balanced_but_unattributed_events`
- [test_ai_isolated_wallet.py](../../server/app/tests/test_ai_isolated_wallet.py) · `test_wallet_quote_is_single_use_and_locks_policy_across_price_change`
- [test_ai_isolated_wallet.py](../../server/app/tests/test_ai_isolated_wallet.py) · `test_wallet_local_grant_cannot_fund_external_model`
- [test_ai_isolated_wallet.py](../../server/app/tests/test_ai_isolated_wallet.py) · `test_wallet_reconciles_each_run_against_each_bucket`
- [test_ai_isolated_wallet.py](../../server/app/tests/test_ai_isolated_wallet.py) · `test_wallet_quote_rejects_expiration_and_context_change_before_dispatch`
- [test_ai_isolated_wallet.py](../../server/app/tests/test_ai_isolated_wallet.py) · `test_wallet_reserve_actual_usage_release_and_idempotent_replay`
- [test_ai_isolated_wallet.py](../../server/app/tests/test_ai_isolated_wallet.py) · `test_wallet_sweeper_recovers_expired_reservation_and_bucket`

## 资料与恢复

MAT-D02、MAT-D02-R02、PREF-D06-R03、PREF-D06-R04

旧 PDF 不借用新版坐标。恢复核对数据库字节清单并剔除外部对象残留，有同源参照时按账号核对删除。

无可信参照不能推断备份后的删除。外部对象恢复、复杂阅读顺序和原件授权另验。

- [test_passage_pdf.py](../../server/app/tests/test_passage_pdf.py) · `test_pdf_layout_is_versioned_and_uses_rotated_physical_pages`
- [test_passage_pdf.py](../../server/app/tests/test_passage_pdf.py) · `test_pdf_restore_reconciles_deletion_by_owner`
- [test_privacy_restore.py](../../server/app/tests/test_privacy_restore.py) · `test_old_archive_does_not_publish_shadow_or_deleted_bytes`
- [test_privacy_restore.py](../../server/app/tests/test_privacy_restore.py) · `test_restored_copy_never_contacts_source_storage_or_jobs`
- [test_backup_restore.py](../../server/app/tests/test_backup_restore.py) · `test_restore_checks_registered_local_bytes_against_database`
