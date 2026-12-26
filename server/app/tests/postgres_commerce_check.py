"""Opt-in checks in disposable PostgreSQL schemas using the same HTTP assertions as SQLite."""

import os
from uuid import uuid4

import conftest
import pytest
from sqlalchemy import create_engine, make_url, text

from app.tests import test_refund_integrity as checks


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
