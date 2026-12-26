"""Run the same operations API assertions in disposable PostgreSQL schemas."""

from app.tests import postgres_commerce_check as isolated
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
