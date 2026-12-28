"""Run the same operations API assertions in disposable PostgreSQL schemas."""

import subprocess

import pytest
from sqlalchemy import text

from app.tests import postgres_commerce_check as isolated
from app.tests import postgres_recovery
from app.tests import test_account_ai as account
from app.tests import test_ai_task_import_lifecycle as plans
from app.tests import test_global_audit as resources
from app.tests import test_help_integrity as help_checks
from app.tests import test_notice_delivery as delivery
from app.tests import test_room_device_presence_projection as presence
from app.tests import test_study_recovery as recovery
from app.tests import test_support_transactions as tickets

# Reuse the original private-socket guard and a fresh schema per test.
postgres_client = isolated.postgres_client
history_owner = plans.history_owner


def test_notice_concurrent_delivery(postgres_client):
    delivery.test_notice_publish_once_and_keep_recipients_private(postgres_client)


def test_notice_rollback(postgres_client, monkeypatch):
    delivery.test_notice_audit_failure_rolls_back_all_recipients(postgres_client, monkeypatch)


def test_notice_last_recipient(postgres_client):
    delivery.test_notice_delivery_reaches_last_member_without_per_user_select(postgres_client)


def test_notice_segment_feed(postgres_client):
    delivery.test_segment_feed_loads_only_the_logged_in_member(postgres_client)


def test_segment_rollback(postgres_client, monkeypatch):
    delivery.test_notice_segment_audit_failure_cannot_change_recipient_rules(
        postgres_client, monkeypatch
    )


def test_help_visibility(postgres_client):
    help_checks.test_enabled_help_only(postgres_client)


def test_help_rollback(postgres_client, monkeypatch):
    help_checks.test_help_rolls_back_with_audit(postgres_client, monkeypatch)


def test_help_concurrency(postgres_client):
    help_checks.test_concurrent_help_feedback_and_edits(postgres_client)


def test_help_search(postgres_client):
    help_checks.test_help_feedback_complete_search(postgres_client)


def test_help_duplicate_creation(postgres_client):
    help_checks.test_help_duplicate_slug_race(postgres_client)


def test_help_feedback_admin_boundary(postgres_client):
    help_checks.test_feedback_admin_boundary(postgres_client)


def test_postgres_study_recovery(postgres_client, tmp_path, monkeypatch):
    recovery.test_replace_device_after_offline_study_and_restore(
        postgres_client, tmp_path, monkeypatch
    )


def test_corrupt_study_archive_cleans_only_new_database(postgres_client, monkeypatch):
    """Truncate the real dump before pg_restore and verify failure cleanup on the server."""
    run = subprocess.run

    def truncate(args, **kwargs):
        if "pg_restore" in args:
            assert kwargs["input"].startswith(b"PGDMP")
            kwargs["input"] = kwargs["input"][:5]
        return run(args, **kwargs)

    state = postgres_client.app.state
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", truncate)
        with (
            pytest.raises(subprocess.CalledProcessError) as error,
            postgres_recovery.restored_postgres_url(state.settings.database_url),
        ):
            pytest.fail("corrupted backup was accepted")
    command = error.value.cmd
    assert "pg_restore" in command
    target = command[command.index("-d") + 1]
    assert target.startswith("yanshi_restore_")
    with state.engine.connect() as db:
        assert db.scalar(text("SELECT current_database()")) == "yanshi_commerce_synthetic"
        assert db.scalar(text("SELECT count(*) FROM users")) > 0
        assert not db.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": target}
        )


def test_resource_search_uses_visible_version(postgres_client):
    resources.test_resource_search_filters_before_limit_and_uses_approved_version(postgres_client)


def test_ai_plan_completion(postgres_client, history_owner):
    plans.test_only_completed_replies_can_import(postgres_client, history_owner)


def test_ai_plan_receipt_after_deletion(postgres_client, history_owner):
    plans.test_new_plan_after_conversation_deletion_has_its_own_receipt(
        postgres_client, history_owner
    )


def test_error_type_last_slot(postgres_client):
    account.test_concurrent_custom_error_types_respect_last_slot(postgres_client)


def test_foreground_presence(postgres_client):
    presence.test_background_device_does_not_displace_foreground_room(postgres_client)


def test_live_lease_rejects_stale_sync(postgres_client):
    from app.tests import test_integrity_workflows as timers

    timers.test_stale_offline_batch_cannot_settle_a_reused_timer_id(postgres_client)


def test_error_type_stale_reference(postgres_client):
    account.test_deleted_error_type_id_cannot_change_replacement(postgres_client)


def test_room_membership_end(postgres_client):
    presence.test_membership_end_detaches_old_devices_before_rejoining(postgres_client)


def test_plan_legacy_collision(postgres_client, history_owner):
    plans.test_unrelated_sync_operation_is_not_a_legacy_plan(postgres_client, history_owner)


def test_plan_legacy_undo(postgres_client, history_owner):
    plans.test_legacy_plan_survives_deleted_chat_and_replays_undo(postgres_client, history_owner)


def test_notice_stream_window(postgres_client, monkeypatch):
    from app.tests import test_events as events

    events.test_stream_refreshes_at_notice_window_boundaries(postgres_client, monkeypatch)


def test_new_mail_claim_in_slow_batch(postgres_client, monkeypatch):
    from app.tests import test_entitlements_jobs as jobs

    jobs.test_slow_mail_batch_does_not_expire_a_new_claim(postgres_client, monkeypatch)


def test_reclaim_keeps_ops_references(postgres_client):
    from app.tests import test_attachment as attachments

    attachments.test_reclaim_preserves_operational_images_and_help_history(postgres_client)


def test_contact_qr_attachment_scope(postgres_client):
    from app.tests import test_contact_windows as contacts

    contacts.test_contact_qr_requires_live_ops_attachment(postgres_client)


def test_support_audited_lifecycle(postgres_client):
    tickets.test_support_audited_lifecycle(postgres_client)


@pytest.mark.parametrize(
    "check",
    [
        tickets.test_support_create_and_clock_rollback,
        tickets.test_support_reply_rollback,
        tickets.test_support_follow_up_is_private_and_atomic,
    ],
    ids=lambda check: check.__name__,
)
def test_support_rollback(postgres_client, monkeypatch, check):
    check(postgres_client, monkeypatch)


def test_support_concurrent_shifts(postgres_client):
    tickets.test_support_concurrent_shifts(postgres_client)


@pytest.mark.parametrize(
    "name",
    [
        "test_grant_scope_time_revision_and_revocation",
        "test_deleted_offline_history_does_not_leak_identifier",
        "test_mistake_revision_and_separate_image_access",
        "test_explicit_bounded_history_excludes_unknown_and_offline_old_records",
        "test_rejoin_and_transfer_dont_inherit_another_members_grant",
    ],
)
def test_room_consent(postgres_client, name):
    from app.tests import test_room_grants

    getattr(test_room_grants, name)(postgres_client)


def test_room_consent_concurrency(postgres_client, monkeypatch):
    from app.tests import test_room_grants

    test_room_grants.test_same_revision_race_and_audit_rollback(postgres_client, monkeypatch)


def test_revoke_during_projection(postgres_client, monkeypatch):
    from app.tests.test_room_grants import test_revoke_during_page_projection

    test_revoke_during_page_projection(postgres_client, monkeypatch)


def test_admin_renew_retry(postgres_client):
    from app.tests.test_vip_retry import test_admin_renew_retry

    test_admin_renew_retry(postgres_client)


def test_concurrent_renew(postgres_client):
    from app.tests.test_vip_retry import test_concurrent_renew

    test_concurrent_renew(postgres_client)


def test_renew_rollback(postgres_client, monkeypatch):
    from app.tests.test_vip_retry import test_renew_rollback

    test_renew_rollback(postgres_client, monkeypatch)


@pytest.mark.parametrize(
    "name",
    [
        "test_legacy_retry_cannot_extend_again",
        "test_adjustment_lookup",
        "test_renew_stale_tab_and_lost_response",
    ],
)
def test_renew_receipt_contract(postgres_client, name):
    from app.tests import test_vip_retry

    getattr(test_vip_retry, name)(postgres_client)


def test_room_presence_scope(postgres_client):
    presence.test_scoped_members_do_not_project_another_room(postgres_client)


def test_mail_retry_preserves_worker_lease(postgres_client, monkeypatch):
    from app.tests.test_entitlements_jobs import test_manual_retry_cannot_steal_worker_lease

    test_manual_retry_cannot_steal_worker_lease(postgres_client, monkeypatch)


@pytest.mark.parametrize(
    "name",
    [
        "test_branch_links_exact_prefix_and_deletion_removes_shared_context",
        "test_wallet_branch_context_follows_source_deletion",
    ],
)
def test_ai_branch_contract(postgres_client, history_owner, name):
    from app.tests import test_ai_history_branches

    getattr(test_ai_history_branches, name)(postgres_client, history_owner)


def test_mail_claim_rechecks_recipient(postgres_client, monkeypatch):
    from app.tests import test_entitlements_jobs as jobs

    jobs.test_mail_claim_rechecks_recipient_and_active_account(postgres_client, monkeypatch)


@pytest.mark.parametrize(
    "fault",
    [
        "new_account",
        "reused_id",
        "provisioned_again",
        "wrong_terms",
        "missing_audit",
        "prior_proof",
    ],
)
def test_registration_evidence(postgres_client, monkeypatch, fault):
    from app.tests import test_email_binding

    test_email_binding.test_registration_requires_original_account_and_audit(
        postgres_client, monkeypatch, fault
    )


def test_revoked_eligibility(postgres_client, monkeypatch):
    from app.tests import test_email_binding

    test_email_binding.test_recovery_eligibility_rechecks_owner_before_disclosure(
        postgres_client, monkeypatch
    )


@pytest.mark.parametrize(
    "fault", ["actor", "future_actor", "early_expire", "refund", "wrong_owner"]
)
def test_historical_grant_sources(postgres_client, fault):
    from app.tests import test_wallet_source

    test_wallet_source.test_grant_retry_rejects_balanced_but_unattributed_events(
        postgres_client, fault
    )


def test_saved_template_nodes(postgres_client):
    from app.tests import test_series_scope

    test_series_scope.test_template_preview_reports_current_saved_nodes_across_devices(
        postgres_client
    )


def test_card_restart_boundary(postgres_client, monkeypatch):
    from app.tests import test_cloze_review

    test_cloze_review.test_card_restart_keeps_old_receipts_and_rejects_late_aids(
        postgres_client, monkeypatch
    )


def test_sealed_exam_basis(postgres_client):
    from app.tests import test_exam_scores

    test_exam_scores.test_personal_scoring_basis_retains_versions_and_legacy_retry(postgres_client)


def test_sealed_exam_basis_limit(postgres_client):
    from app.tests import test_exam_scores

    test_exam_scores.test_personal_scoring_basis_size_per_version(postgres_client)


def test_pdf_selection_layout(postgres_client):
    from app.tests import test_passage_pdf

    test_passage_pdf.test_pdf_layout_is_versioned_and_uses_rotated_physical_pages(postgres_client)


def test_competing_choice_keys_and_late_receipt(postgres_client):
    from app.tests import test_exam_scores

    test_exam_scores.test_competing_choice_keys_and_late_receipt(postgres_client)
