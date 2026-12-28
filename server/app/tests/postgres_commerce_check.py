"""Opt-in checks in disposable PostgreSQL schemas using the same HTTP assertions as SQLite."""

import os
from uuid import uuid4

import conftest
import pytest
from sqlalchemy import create_engine, make_url, text

from app.tests import test_checkout_replay as replay
from app.tests import test_refund_integrity as checks
from app.tests import test_release_commerce as release


@pytest.fixture
def postgres_client(request, monkeypatch):
    url = make_url(os.environ["YANSHI_TEST_COMMERCE_URL"])
    assert url.drivername == "postgresql+psycopg" and url.database == "yanshi_commerce_synthetic"
    assert url.host is None and url.query.get("host", "").startswith(
        "/tmp/yanshi-postgres-migration."
    )
    engine = create_engine(url)
    schema = "test_commerce_" + uuid4().hex
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    original = conftest.create_app

    def create(settings):
        settings.database_url = url.update_query_dict(
            {"options": f"-csearch_path={schema} -clock_timeout=10s"}
        ).render_as_string(hide_password=False)
        return original(settings)

    monkeypatch.setattr(conftest, "create_app", create)
    try:
        client = request.getfixturevalue("client")
        assert client.app.state.engine.dialect.name == "postgresql"
        yield client
    finally:
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def test_concurrent_refunds(postgres_client):
    checks.test_refund_request_and_review_are_serialized(postgres_client)


def test_concurrent_manual_orders(postgres_client):
    checks.test_manual_fulfillment_and_refund_once(postgres_client)


def test_concurrent_approval(postgres_client, monkeypatch):
    checks.test_duplicate_refund_review_contacts_channel_once(postgres_client, monkeypatch)


@pytest.mark.parametrize("collision", ["order", "event", "trade"])
def test_simultaneous_payment_evidence(postgres_client, collision):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from sqlalchemy import func, select

    from app.errors import ApiError
    from app.models import CommerceLedger, CommercePayment, CommercePaymentEvent
    from app.modules.commerce.services.commerce import mark_paid
    from app.tests.test_payment_replay import event, orders

    first, second = orders(postgres_client)
    settings = postgres_client.app.state.settings
    factory = postgres_client.app.state.session_factory
    gate = Barrier(2)
    other = dict(event(second), event_id="event-2", provider_trade_no="trade-2")
    field = {"order": "order_no", "event": "event_id", "trade": "provider_trade_no"}[collision]
    other[field] = event(first)[field]

    def deliver(data):
        with factory() as db:
            gate.wait(timeout=10)
            try:
                assert mark_paid(db, settings, **data).fulfillment_status == "done"
                return 200
            except ApiError as exc:
                return exc.status

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(deliver, [event(first), other])) == [200, 409]
    with factory() as db:
        assert db.scalar(select(func.count(CommercePaymentEvent.id))) == 1
        assert db.scalar(select(func.count(CommercePayment.id))) == 1
        assert db.scalar(select(func.count(CommerceLedger.id))) == 2


def test_concurrent_payment_start(postgres_client, monkeypatch):
    from app.tests.test_payment_replay import test_start_payment_audit_and_concurrent_retry

    test_start_payment_audit_and_concurrent_retry(postgres_client, monkeypatch)


def test_concurrent_token_refund_sync(postgres_client, monkeypatch):
    from app.tests import test_refund_wallet

    test_refund_wallet.test_processing_prevents_double_spend_and_settles_once(
        postgres_client, monkeypatch
    )


@pytest.mark.parametrize(
    "case",
    [
        release.test_reclaim_keeps_manual_receipt_and_contact_snapshot,
        release.test_sandbox_respects_product_audience_and_shared_limit,
        release.test_publish_uses_final_target_and_hides_recipients,
        release.test_invalid_patch_does_not_publish_or_notify,
        release.test_review_uses_original_reward_and_records_audit,
        release.test_last_campaign_slot_is_atomic,
        release.test_targeted_campaign_does_not_publish_ids_or_accept_unrelated_events,
        release.test_manual_reward_approval_is_single_and_does_not_credit_other_rewards,
        release.test_campaign_rejects_bad_time_or_reward_before_publication,
        release.test_support_history_cannot_link_a_reused_attachment_id,
        release.test_same_product_slot_is_serialized_across_order_modes,
        release.test_coupon_cannot_be_redeemed_twice_in_parallel,
        release.test_duplicate_click_is_idempotent_in_parallel,
        release.test_expired_order_cannot_start_or_simulate_payment,
        release.test_late_payment_keeps_evidence_without_using_new_orders_coupon,
        release.test_old_manual_order_cannot_consume_reassigned_discount,
    ],
    ids=lambda case: case.__name__,
)
def test_release_invariants(postgres_client, case):
    case(postgres_client)


@pytest.mark.parametrize(
    "case",
    [
        release.test_mode_create_and_cancel_require_audit,
        release.test_campaign_audit_failure_rolls_back_messages_and_grants,
        release.test_coupon_audit_failure_preserves_active_coupon,
    ],
    ids=lambda case: case.__name__,
)
def test_release_rollback(postgres_client, case, monkeypatch):
    case(postgres_client, monkeypatch)


def test_claim_retry_after_pause(postgres_client):
    replay.test_claim_retry_after_pause(postgres_client)


@pytest.mark.parametrize("mode", ["manual", "sandbox"])
def test_order_retry_binds_discount(postgres_client, mode):
    replay.test_order_retry_binds_discount(postgres_client, mode)


def test_consent_confirmation(postgres_client):
    from app.tests.test_identity_consent import test_registration_confirmed_once

    test_registration_confirmed_once(postgres_client)


def test_controlled_recovery(postgres_client, capsys):
    from app.tests.test_owner_recovery import test_independent_mfa_and_recovery

    test_independent_mfa_and_recovery(postgres_client, capsys)


def test_legacy_renew_snapshot(postgres_client):
    from app.tests.test_vip_retry import test_different_key_missing_snapshot

    test_different_key_missing_snapshot(postgres_client)


@pytest.mark.parametrize("provider", ["phone", "wechat", "qq", "github"])
def test_first_channel_register(postgres_client, monkeypatch, provider):
    from app.tests.test_channel_consent import test_channel_consent

    test_channel_consent(postgres_client, monkeypatch, provider)


def test_admin_workspace_access(postgres_client):
    from app.tests.test_workspace_security import test_workspace_requires_independent_mfa

    test_workspace_requires_independent_mfa(postgres_client)


def test_recovery_compensation(postgres_client, monkeypatch):
    from app.tests.test_workspace_security import test_recovery_status_after_interruption

    test_recovery_status_after_interruption(postgres_client, monkeypatch)


def test_replaced_order_term(postgres_client):
    from app.tests.test_refund_period import test_online_refund_does_not_debit_replaced_period

    test_online_refund_does_not_debit_replaced_period(postgres_client)


def test_pending_refund_query(postgres_client, monkeypatch):
    from app.tests.test_refund_period import test_unknown_refund_queries_without_resubmission

    test_unknown_refund_queries_without_resubmission(postgres_client, monkeypatch)


def test_consecutive_membership_terms(postgres_client):
    from app.tests.test_refund_period import test_refund_order_chain_rolls_back_only_latest_period

    test_refund_order_chain_rolls_back_only_latest_period(postgres_client)


def test_reschedule_replay(postgres_client, monkeypatch):
    from app.tests.test_review_schedule import test_review_schedule_history_is_scoped_and_cas

    test_review_schedule_history_is_scoped_and_cas(postgres_client, monkeypatch)


def test_series_materialization(postgres_client):
    from app.tests.test_task_series import test_confirm_repeat_concurrently_and_reschedule_one

    test_confirm_repeat_concurrently_and_reschedule_one(postgres_client)


def test_recovery_business_data(postgres_client):
    from app.tests.test_identity_boundaries import (
        test_recovery_preserves_study_order_binding_and_balance,
    )

    test_recovery_preserves_study_order_binding_and_balance(postgres_client)


def test_two_rooms_context(postgres_client):
    from app.tests.test_identity_boundaries import (
        test_shared_task_never_becomes_personal_context_or_export,
    )

    test_shared_task_never_becomes_personal_context_or_export(postgres_client)


@pytest.mark.parametrize("manual", [False, True])
@pytest.mark.parametrize("issue", ["collision", "ledger", "clean"])
def test_order_credit_origin(postgres_client, manual, issue):
    from app.tests.test_wallet_source import test_payment_reconciles_only_own_bucket

    test_payment_reconciles_only_own_bucket(postgres_client, manual, issue)


def test_protected_grant_key(postgres_client):
    from app.tests.test_wallet_source import test_admin_grant_cannot_claim_order_or_campaign_key

    test_admin_grant_cannot_claim_order_or_campaign_key(postgres_client)


def test_confirmed_refund_difference(postgres_client, monkeypatch):
    from app.tests.test_refund_period import test_confirmed_refund_waits_for_original_term

    test_confirmed_refund_waits_for_original_term(postgres_client, monkeypatch)


def test_legacy_exchange(postgres_client, monkeypatch):
    from app.tests.test_channel_consent import test_legacy_exchange_rechecks_link

    test_legacy_exchange_rechecks_link(postgres_client, monkeypatch)


def test_operator_rotation(postgres_client):
    from app.tests.test_workspace_security import test_named_operators_and_rotation

    test_named_operators_and_rotation(postgres_client)


def test_recovery_notice(postgres_client):
    from app.tests.test_workspace_security import test_replacement_notifies_revocation_once

    test_replacement_notifies_revocation_once(postgres_client)


def test_waiting_refund(postgres_client):
    from app.tests.test_refund_period import test_filter_unconfirmed_refunds_by_wait

    test_filter_unconfirmed_refunds_by_wait(postgres_client)


@pytest.mark.parametrize(
    "case",
    [
        "test_edit_scoped_future_and_all",
        "test_range_rechecks_new_facts_and_lease",
        "test_template_version_pins_old_plan",
        "test_template_preview_binds_owner_date_and_content",
    ],
)
def test_series_scope(postgres_client, monkeypatch, case):
    from app.tests import test_series_scope as cases

    if case.startswith("test_template_"):
        getattr(cases, case)(postgres_client, monkeypatch)
    else:
        getattr(cases, case)(postgres_client)


def test_review_policy_cycles_pg(postgres_client, monkeypatch):
    from app.tests.test_review_schedule import test_review_policy_cycles

    test_review_policy_cycles(postgres_client, monkeypatch)


def test_deleted_command_receipt(postgres_client):
    from app.tests.test_private_deletion import test_deleted_receipt_does_not_resurrect_body

    test_deleted_receipt_does_not_resurrect_body(postgres_client)


def test_strict_exam_deadline(postgres_client, monkeypatch):
    from app.tests.test_strict_exam import test_strict_deadline_isolation_and_freeze

    test_strict_deadline_isolation_and_freeze(postgres_client, monkeypatch)


def test_strict_exam_transfer(postgres_client):
    from app.tests.test_strict_exam import test_strict_session_transfer_and_concurrent_submit

    test_strict_session_transfer_and_concurrent_submit(postgres_client)


def test_passage_versions(postgres_client):
    from app.tests.test_study_sources import test_versioned_passage_marks

    test_versioned_passage_marks(postgres_client)


def test_blank_versions(postgres_client):
    from app.tests.test_study_sources import test_cloze_blanks_and_legacy_versions

    test_cloze_blanks_and_legacy_versions(postgres_client)


def test_indexed_receipt_cleanup(postgres_client, monkeypatch):
    from app.tests import test_private_deletion as deletion

    deletion.test_receipt_cleanup_only_decodes_relevant_commands(postgres_client, monkeypatch)
    deletion.test_single_escaped_legacy_receipt_is_removed_before_recreation(postgres_client)


def test_phone_without_proven_binding(postgres_client):
    from app.tests.test_channel_consent import test_profile_phone_is_not_a_login_binding

    test_profile_phone_is_not_a_login_binding(postgres_client)


def test_recovery_delivery_deadline(postgres_client, monkeypatch):
    from app.tests.test_owner_recovery import test_delayed_delivery_cannot_activate_expired_queue

    test_delayed_delivery_cannot_activate_expired_queue(postgres_client, monkeypatch)


def test_recovery_rotated_during_delivery(postgres_client, monkeypatch):
    from app.tests.test_owner_recovery import test_delivery_after_identity_rotation_is_revoked

    test_delivery_after_identity_rotation_is_revoked(postgres_client, monkeypatch)


def test_privileged_policy_revision(postgres_client):
    from app.tests.test_workspace_security import test_privileged_rotation_across_app_instances

    test_privileged_rotation_across_app_instances(postgres_client)


def test_card_review_concurrent_settlement(postgres_client, monkeypatch):
    from app.tests.test_cloze_review import test_cloze_review_formal_and_free

    test_cloze_review_formal_and_free(postgres_client, monkeypatch)


def test_card_review_versions(postgres_client):
    from app.tests.test_cloze_review import test_cloze_attempt_validation_and_old_version

    test_cloze_attempt_validation_and_old_version(postgres_client)


def test_policy_rotated_during_delivery(postgres_client, monkeypatch):
    from app.tests import test_owner_recovery as recovery

    recovery.test_policy_rotated_during_delivery_cannot_activate(postgres_client, monkeypatch)


def test_registration_proof_required_at_consumption(postgres_client):
    from app.tests import test_owner_recovery as recovery

    recovery.test_recovery_consumption_requires_current_registration_proof(postgres_client)


def test_late_refund_reply(postgres_client, monkeypatch):
    from app.tests import test_refund_period as checks

    checks.test_late_reply_cannot_reopen_confirmed_refund(postgres_client, monkeypatch)


def test_unconfirmed_finance(postgres_client):
    from app.tests import test_refund_period as checks

    checks.test_long_wait_and_unattributed_period_are_separate(postgres_client)


def test_misbound_refund(postgres_client):
    from app.tests import test_refund_period as checks

    checks.test_order_detail_hides_misbound_refund(postgres_client)


def test_rolling_series(postgres_client):
    from app.tests.test_task_series import test_roll_series_retains_calendar_and_stable_members

    test_roll_series_retains_calendar_and_stable_members(postgres_client)


def test_mixed_due_queue(postgres_client, monkeypatch):
    from app.tests.test_due_queue import test_mixed_due_queue_is_scoped_current_and_stable

    test_mixed_due_queue_is_scoped_current_and_stable(postgres_client, monkeypatch)


def test_sealed_history(postgres_client, monkeypatch):
    from app.tests.test_strict_exam import test_sealed_history_cannot_bypass_current_attempt

    test_sealed_history_cannot_bypass_current_attempt(postgres_client, monkeypatch)


def test_copy_mark(postgres_client):
    from app.tests.test_study_sources import test_copy_verified_mark_to_latest_only

    test_copy_verified_mark_to_latest_only(postgres_client)


def test_rotation_in_another_process(postgres_client, monkeypatch):
    from app.tests import test_workspace_security as security

    security.test_rotation_in_another_process_blocks_inflight_config(postgres_client, monkeypatch)


def test_future_rows_in_review_queue(postgres_client, monkeypatch):
    from app.tests import test_due_queue

    test_due_queue.test_queue_excludes_future_numeric_rows_before_decoding(
        postgres_client, monkeypatch
    )


def test_missing_proof_never_sends_login_or_reset(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_missing_proof_never_sends_login_or_reset(postgres_client, monkeypatch)


def test_codes_do_not_follow_replaced_binding(postgres_client):
    from app.tests import test_email_binding as cases

    cases.test_codes_do_not_follow_replaced_binding(postgres_client)


def test_owner_logout_before_send_cancels_queued_ticket(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_owner_logout_before_send_cancels_queued_ticket(postgres_client, monkeypatch)


def test_provider_only_cannot_receive_owner_ticket(postgres_client):
    from app.tests import test_email_binding as cases

    cases.test_provider_only_cannot_receive_owner_ticket(postgres_client)


def test_stale_operator_cannot_dispatch(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_stale_operator_cannot_dispatch(postgres_client, monkeypatch)


def test_accepted_receipt_survives_operator_rotation(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_accepted_receipt_survives_operator_rotation(postgres_client, monkeypatch)


def test_missing_cash_blocks_refund(postgres_client):
    from app.tests import test_refund_authority as cases

    cases.test_missing_cash_blocks_refund(postgres_client)


def test_mismatched_manual_grant_cannot_be_debited(postgres_client):
    from app.tests import test_refund_authority as cases

    cases.test_mismatched_manual_grant_cannot_be_debited(postgres_client)


def test_success_with_duplicate_credit_waits_for_reconciliation(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_success_with_duplicate_credit_waits_for_reconciliation(postgres_client, monkeypatch)


def test_stale_operator_cannot_query(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_stale_operator_cannot_query(postgres_client, monkeypatch)


def test_stale_operator_cannot_change_payment_mode(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_stale_operator_cannot_change_payment_mode(postgres_client, monkeypatch)


def test_query_inflight_cannot_reenter_or_retry(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_query_inflight_cannot_reenter_or_retry(postgres_client, monkeypatch)


def test_subject_mismatch_does_not_reduce_reservation(postgres_client, monkeypatch):
    from app.tests import test_weekly_plan as cases

    cases.test_subject_mismatch_does_not_reduce_reservation(postgres_client, monkeypatch)


def test_replaced_confirmation_during_delivery_revokes_ticket(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_replaced_confirmation_during_delivery_revokes_ticket(postgres_client, monkeypatch)


def test_replaced_confirmation_after_delivery_rejects_ticket(postgres_client):
    from app.tests import test_email_binding as cases

    cases.test_replaced_confirmation_after_delivery_rejects_ticket(postgres_client)


def test_owner_policy_rotation_cannot_revoke_live_ticket(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_owner_policy_rotation_cannot_revoke_live_ticket(postgres_client, monkeypatch)


@pytest.mark.parametrize(
    "path", ["segments", "appearance", "help/categories", "support/shifts/clock-in", "marketing"]
)
def test_admin_rotation_rolls_back(postgres_client, monkeypatch, path):
    from app.tests import test_inflight_admin as cases

    cases.test_admin_rotation_rolls_back(postgres_client, monkeypatch, path)


def test_historical_settlement_blocks_repeat_refund(postgres_client):
    from app.tests import test_refund_authority as cases

    cases.test_historical_settlement_blocks_repeat_refund(postgres_client)


def test_unverified_payment_is_not_refundable(postgres_client):
    from app.tests import test_refund_authority as cases

    cases.test_unverified_payment_is_not_refundable(postgres_client)


def test_pending_refund_pins_original_payment(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_pending_refund_pins_original_payment(postgres_client, monkeypatch)


def test_receipt_during_payment_replacement_retains_original(postgres_client, monkeypatch):
    from app.tests import test_refund_authority as cases

    cases.test_receipt_during_payment_replacement_retains_original(postgres_client, monkeypatch)


def test_other_actor_cannot_balance_wallet_history(postgres_client, monkeypatch):
    from app.tests import test_refund_wallet as cases

    cases.test_other_actor_cannot_balance_wallet_history(postgres_client, monkeypatch)


def test_offline_weekly_duplicate_is_held_without_overwriting(postgres_client, monkeypatch):
    from app.tests import test_weekly_plan as cases

    cases.test_offline_weekly_duplicate_is_held_without_overwriting(postgres_client, monkeypatch)


def test_offline_weekly_conflict_in_one_batch(postgres_client, monkeypatch):
    from app.tests import test_weekly_plan as cases

    cases.test_offline_weekly_conflict_in_one_batch(postgres_client, monkeypatch)


def test_offline_weekly_moved_to_occupied_day(postgres_client, monkeypatch):
    from app.tests import test_weekly_plan as cases

    cases.test_offline_weekly_moved_to_occupied_day(postgres_client, monkeypatch)


def test_offline_weekly_all_occupied_slots_are_reported(postgres_client, monkeypatch):
    from app.tests import test_weekly_plan as cases

    cases.test_offline_weekly_all_occupied_slots_are_reported(postgres_client, monkeypatch)


def test_due_aid_survives_refresh_and_free_practice(postgres_client, monkeypatch):
    from app.tests import test_cloze_review as cases

    cases.test_due_aid_survives_refresh_and_free_practice(postgres_client, monkeypatch)


def test_due_aid_is_scoped_monotone_and_idempotent(postgres_client, monkeypatch):
    from app.tests import test_cloze_review as cases

    cases.test_due_aid_is_scoped_monotone_and_idempotent(postgres_client, monkeypatch)


def test_offline_edit_cannot_rewrite_history_or_settle_future(postgres_client, monkeypatch):
    from app.tests import test_review_schedule as cases

    cases.test_offline_edit_cannot_rewrite_history_or_settle_future(postgres_client, monkeypatch)


def test_whole_card_reveal_due_version_and_account(postgres_client, monkeypatch):
    from app.tests import test_cloze_review as cases

    cases.test_whole_card_reveal_due_version_and_account(postgres_client, monkeypatch)


def test_self_score_bound_to_sealed_exam(postgres_client):
    from app.tests import test_exam_scores as cases

    cases.test_self_score_bound_to_sealed_exam(postgres_client)


def test_self_score_rejects_ambiguous_or_empty_sections(postgres_client):
    from app.tests import test_exam_scores as cases

    cases.test_self_score_rejects_ambiguous_or_empty_sections(postgres_client)


def test_ambiguous_copy_requires_explicit_current_selection(postgres_client):
    from app.tests import test_study_sources as cases

    cases.test_ambiguous_copy_requires_explicit_current_selection(postgres_client)


@pytest.mark.parametrize("path", ["wallet/grants", "free-ai/policies/platform/default", "routing"])
def test_ai_rotation_rolls_back(postgres_client, monkeypatch, path):
    from app.tests import test_inflight_admin as cases

    cases.test_ai_rotation_rolls_back(postgres_client, monkeypatch, path)


@pytest.mark.parametrize("fault", ["missing", "duplicate", "reserved", "snapshot"])
def test_grant_retry_requires_consistent_original_entry(postgres_client, fault):
    from app.tests import test_wallet_source as cases

    cases.test_grant_retry_requires_consistent_original_entry(postgres_client, fault)


def test_single_choice_requires_sealed_answer_and_explicit_key(postgres_client):
    from app.tests import test_exam_scores as cases

    cases.test_single_choice_requires_sealed_answer_and_explicit_key(postgres_client)


@pytest.mark.parametrize("when", ["before", "during"])
def test_ai_probe_rotation_keeps_only_actual_receipt(postgres_client, monkeypatch, when):
    from app.tests import test_inflight_admin as cases

    cases.test_ai_probe_rotation_keeps_only_actual_receipt(postgres_client, monkeypatch, when)


def test_card_policy_selection_keeps_one_versioned_cycle(postgres_client, monkeypatch):
    from app.tests import test_cloze_review as cases

    cases.test_card_policy_selection_keeps_one_versioned_cycle(postgres_client, monkeypatch)


def test_long_answer_exact_cutoff_after_relogin(postgres_client, monkeypatch):
    from app.tests import test_strict_exam as cases

    cases.test_long_answer_exact_cutoff_after_relogin(postgres_client, monkeypatch)


@pytest.mark.parametrize("field", ["legal_version", "intent_hash", "expires_at", "extended"])
def test_incomplete_confirmation_cannot_authorize_recovery(postgres_client, monkeypatch, field):
    from app.tests import test_email_binding as cases

    cases.test_incomplete_confirmation_cannot_authorize_recovery(
        postgres_client, monkeypatch, field
    )


def test_bound_codes_reject_changed_legal_record(postgres_client):
    from app.tests import test_email_binding as cases

    cases.test_bound_codes_reject_changed_legal_record(postgres_client)


def test_pdf_pages_marks_and_versions(postgres_client):
    from app.tests import test_passage_pdf as cases

    cases.test_pdf_pages_marks_and_versions(postgres_client)


def test_pdf_import_rechecks_current_login_after_extraction(postgres_client, monkeypatch):
    from app.tests import test_passage_pdf as cases

    cases.test_pdf_import_rechecks_current_login_after_extraction(postgres_client, monkeypatch)


@pytest.mark.parametrize("scene", ["register", "login", "reset"])
def test_failed_delivery_never_activates_code(postgres_client, monkeypatch, scene):
    from app.tests import test_email_binding as cases

    cases.test_failed_delivery_never_activates_code(postgres_client, monkeypatch, scene)


def test_binding_revoked_in_flight_cannot_reactivate(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_binding_revoked_in_flight_cannot_reactivate(postgres_client, monkeypatch)


def test_late_delivery_cannot_replace_newer_login_code(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_late_delivery_cannot_replace_newer_login_code(postgres_client, monkeypatch)


def test_login_code_only_usable_after_delivery_returns(postgres_client, monkeypatch):
    from app.tests import test_email_binding as cases

    cases.test_login_code_only_usable_after_delivery_returns(postgres_client, monkeypatch)


@pytest.mark.parametrize("fault", ["total", "owner", "duplicate", "incomplete"])
def test_inconsistent_partial_history_blocks_request(postgres_client, fault):
    from app.tests import test_refund_quote as cases

    cases.test_inconsistent_partial_history_blocks_request(postgres_client, fault)


def test_partial_quote_rechecks_remaining_amount_and_pending(postgres_client):
    from app.tests import test_refund_quote as cases

    cases.test_partial_quote_rechecks_remaining_amount_and_pending(postgres_client)


def test_card_pause_resume_defer_keeps_occurrence_and_aids(postgres_client, monkeypatch):
    from app.tests import test_cloze_review as cases

    cases.test_card_pause_resume_defer_keeps_occurrence_and_aids(postgres_client, monkeypatch)


def test_template_replay_returns_counts_not_deleted_data(postgres_client):
    from app.tests import test_series_scope as cases

    cases.test_template_replay_returns_counts_not_deleted_data(postgres_client)


def test_score_history_pages_stay_bound_to_sealed_exam(postgres_client):
    from app.tests import test_exam_scores as cases

    cases.test_score_history_pages_stay_bound_to_sealed_exam(postgres_client)


def test_card_adjustments_cannot_forget_aids_after_original_due(postgres_client, monkeypatch):
    from app.tests import test_cloze_review as cases

    cases.test_card_adjustments_cannot_forget_aids_after_original_due(postgres_client, monkeypatch)


@pytest.mark.parametrize("evidence", ["completed", "receipt"])
def test_rejected_refund_with_success_evidence_requires_review(postgres_client, evidence):
    from app.tests import test_refund_quote as cases

    cases.test_rejected_refund_with_success_evidence_requires_review(postgres_client, evidence)


def test_failed_query_cannot_reopen_inflight_submission(postgres_client, monkeypatch):
    from app.tests import test_refund_authority

    test_refund_authority.test_failed_query_cannot_reopen_inflight_submission(
        postgres_client, monkeypatch
    )


def test_failed_submission_cannot_discard_inflight_success(postgres_client, monkeypatch):
    from app.tests import test_refund_authority

    test_refund_authority.test_failed_submission_cannot_discard_inflight_success(
        postgres_client, monkeypatch
    )


def test_completed_refund_cannot_be_retried_or_overwritten(postgres_client, monkeypatch):
    from app.tests import test_refund_authority

    test_refund_authority.test_completed_refund_cannot_be_retried_or_overwritten(
        postgres_client, monkeypatch
    )


@pytest.mark.parametrize("drift", ["missing", "pair", "other", "zero", "string"])
def test_refund_checks_original_run_allocation(postgres_client, monkeypatch, drift):
    from app.tests import test_refund_wallet

    test_refund_wallet.test_refund_checks_original_run_allocation(
        postgres_client, monkeypatch, drift
    )


def test_request_pins_trade_before_first_approval(postgres_client, monkeypatch):
    from app.tests import test_refund_authority

    test_refund_authority.test_request_pins_trade_before_first_approval(
        postgres_client, monkeypatch
    )


def test_existing_refund_does_not_invent_request_event(postgres_client):
    from app.tests import test_refund_authority

    test_refund_authority.test_existing_refund_does_not_invent_request_event(postgres_client)


def test_expired_transient_leases_cannot_discard_success(postgres_client, monkeypatch):
    from app.tests import test_refund_authority

    test_refund_authority.test_expired_transient_leases_cannot_discard_success(
        postgres_client, monkeypatch
    )


@pytest.mark.parametrize("conflict,code", [("timeout", 503), ("mismatch", 502)])
def test_failed_refund_query_cannot_reopen_submission(postgres_client, monkeypatch, conflict, code):
    from app.tests import test_refund_recovery as cases

    cases.test_failed_refund_query_cannot_reopen_submission(
        postgres_client, monkeypatch, conflict, code
    )


def test_interrupted_submission_allows_success_query_only(postgres_client, monkeypatch):
    from app.tests import test_refund_recovery as cases

    cases.test_interrupted_submission_allows_success_query_only(postgres_client, monkeypatch)


@pytest.mark.parametrize("fault", ["missing", "changed_trade", "changed_receipt"])
def test_partial_history_requires_consistent_original_evidence(postgres_client, fault):
    from app.tests import test_refund_recovery as cases

    cases.test_partial_history_requires_consistent_original_evidence(postgres_client, fault)


def test_calendar_renewal(postgres_client, monkeypatch):
    from app.tests import test_integrated_entitlements as terms

    terms.test_calendar_renewal_crosses_manual_and_online_and_reverses(postgres_client, monkeypatch)


@pytest.mark.parametrize("manual", [False, True])
def test_permanent_membership(postgres_client, manual):
    from app.tests import test_integrated_entitlements as terms

    terms.test_permanent_is_not_converted_to_calendar_or_sold_again(postgres_client, manual)


def test_grant_lifetimes(postgres_client, monkeypatch):
    from app.tests import test_integrated_entitlements as terms

    terms.test_purchase_outlives_gift_and_legacy_deadline(postgres_client, monkeypatch)


@pytest.mark.parametrize("swept", [False, True])
def test_unheld_late_success(postgres_client, monkeypatch, swept):
    from app.tests import test_refund_wallet

    test_refund_wallet.test_late_success_without_active_hold_cannot_debit_expired_credit(
        postgres_client, monkeypatch, swept
    )
