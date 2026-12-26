"""Run the same operations API assertions in disposable PostgreSQL schemas."""

from app.tests import postgres_commerce_check as isolated
from app.tests import test_help_integrity as help_checks
from app.tests import test_notice_delivery as delivery

# Reuse the original private-socket guard and a fresh schema per test.
postgres_client = isolated.postgres_client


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
