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
