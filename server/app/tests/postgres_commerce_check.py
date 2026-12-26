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
