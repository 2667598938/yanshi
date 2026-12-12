import json
import os
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from conftest import login
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from test_ai_platform_gateway import ADMIN, AI, connection, data, upstream  # shared TLS fixture

from app.config import Settings
from app.database import Base
from app.main import create_app
from app.models import AIMessage, User
from app.models.ai import (
    AIFreeReservation,
    AIPlatformAudit,
    AIPlatformModel,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletQuote,
    AIWalletRun,
)
from app.schemas.ai import AIPlatformChatInput
from app.seed import seed
from app.services import ai_providers, ai_wallet
from app.services.ai_providers import Provider, ProviderError
from app.services.security import hash_password
from app.time import utcnow


@pytest.fixture
def wallet_database(tmp_path):
    pg_url = os.getenv("AI_WALLET_TEST_DATABASE_URL")
    if not pg_url:
        yield f"sqlite:///{tmp_path / 'wallet.sqlite'}"
        return
    root = create_engine(pg_url)
    schema = f"wallet_test_{uuid4().hex}"
    with root.begin() as conn:
        conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
    try:
        yield (
            make_url(pg_url)
            .update_query_dict(
                {"options": f"-csearch_path={schema} -clock_timeout=5s"},
            )
            .render_as_string(hide_password=False)
        )
    finally:
        with root.begin() as conn:
            conn.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        root.dispose()


@pytest.fixture
def wallet(wallet_database, tmp_path, upstream):
    model_id = str(uuid4())
    settings = Settings(
        environment="test",
        database_url=wallet_database,
        ai_isolated_wallet_enabled=True,
        ai_isolated_wallet_model_id=model_id,
        jwt_secret="fixture-only-signing-secret-32-bytes",
        ai_key_enc_secret="fixture-only-ai-encryption-secret-32-bytes",
        admin_email="wallet-admin@example.com",
        admin_password="Admin2028",
        mail_directory=tmp_path / "mail",
        image_directory=tmp_path / "uploads",
    )
    app = create_app(settings)
    Base.metadata.create_all(app.state.engine)
    sessions = app.state.session_factory
    with sessions() as db:
        seed(db, settings, echo=lambda *_: None)
        member = User(
            email="wallet-member@example.com",
            nickname="member",
            password_hash=hash_password("Member2028"),
        )
        other = User(
            email="wallet-other@example.com",
            nickname="other",
            password_hash=hash_password("Other2028"),
        )
        db.add_all([member, other])
        db.commit()
        uid = member.id
    with TestClient(app) as client:
        admin = {
            "Authorization": "Bearer "
            + login(client, settings.admin_email, "Admin2028")["access_token"]
        }
        member = {
            "Authorization": "Bearer "
            + login(client, "wallet-member@example.com", "Member2028")["access_token"]
        }
        other = {
            "Authorization": "Bearer "
            + login(client, "wallet-other@example.com", "Other2028")["access_token"]
        }
        cfg = connection(client, admin)
        with sessions() as db:
            db.add(
                AIPlatformModel(
                    id=model_id,
                    connection_id=cfg["id"],
                    provider_model_id="fixture-chat",
                    name="Wallet fixture",
                    capabilities=["text"],
                    verified_capabilities=["text"],
                    status="published",
                    access="restricted",
                )
            )
            db.commit()
        data(
            client.put(
                f"{ADMIN}/models/{model_id}/grants/{uid}", headers=admin, json={"allowed": True}
            )
        )
        upstream[2]["finish_reason"] = "stop"
        upstream[2]["reply_model"] = "fixture-chat"
        yield client, admin, member, other, uid, model_id, sessions
    app.state.engine.dispose()


def grant(wallet, units, key="fund-1", minutes=60, **fields):
    client, admin, _, _, uid, _, _ = wallet
    return data(
        client.post(
            ADMIN + "/wallet/grants",
            headers=admin,
            json={
                "user_id": uid,
                "grant_key": key,
                "units": units,
                "expires_at": (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat(),
                **fields,
            },
        )
    )


def send(wallet, key, content="ok", **kwargs):
    client, _, member, _, _, model_id, _ = wallet
    return client.post(
        AI + "/runs",
        headers={**member, "Idempotency-Key": key},
        json={"model_id": model_id, "content": content, **kwargs},
    )


def events(response):
    assert response.status_code == 200, response.text
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def balance(wallet):
    client, _, member, _, _, _, _ = wallet
    return data(client.get(AI + "/wallet", headers=member))


def test_admin_free_ai_policies_are_separate_and_access_controlled(wallet):
    client, admin, member, _, uid, model_id, _ = wallet
    path = ADMIN + "/free-ai/policies"
    info = data(client.get(ADMIN + "/models", headers=admin))["items"][0]
    user_url = f"{path}/users/{uid}"
    budget = {"currency": "CNY", "daily_minor": 50, "warning_percent": 80, "paused": False}
    user_limits = {"daily_tokens": 1000, "paused": True}
    assert client.put(user_url, headers=member, json=user_limits).status_code == 403
    assert (
        client.put(user_url, headers=admin, json={**user_limits, "daily_tokens": -1}).status_code
        == 400
    )
    assert (
        client.put(
            user_url, headers=admin, json={**user_limits, "daily_requests": True}
        ).status_code
        == 400
    )
    assert (
        client.put(user_url, headers=admin, json={**user_limits, "daily_requests": -1}).status_code
        == 400
    )
    assert data(client.get(user_url, headers=admin)) is None
    assert data(client.put(user_url, headers=admin, json=user_limits)) == user_limits
    assert data(client.get(user_url, headers=admin)) == user_limits
    targets = [
        f"{path}/platform/default",
        f"{path}/providers/{info['connection_id']}",
        f"{path}/models/{model_id}",
    ]
    for url in targets:
        assert data(client.put(url, headers=admin, json=budget)) == budget
        assert data(client.get(url, headers=admin)) == budget
    assert client.put(f"{path}/models/missing", headers=admin, json=budget).status_code == 404


def enable_free_ai(
    wallet, *, token_limit=400, budget_minor=8, default_user=False, daily_requests=None
):
    client, admin, _, _, uid, model_id, _ = wallet
    model = data(client.get(ADMIN + "/models", headers=admin))["items"][0]
    connection_id = model["connection_id"]
    path = ADMIN + "/free-ai/policies"
    budget = {"currency": "USD", "daily_minor": budget_minor, "warning_percent": 80}
    user_target = "default" if default_user else uid
    limits = {"daily_tokens": token_limit}
    if daily_requests is not None:
        limits["daily_requests"] = daily_requests
    data(client.put(f"{path}/users/{user_target}", headers=admin, json=limits))
    data(client.put(f"{path}/platform/default", headers=admin, json=budget))
    data(client.put(f"{path}/providers/{connection_id}", headers=admin, json=budget))
    data(
        client.put(
            f"{path}/models/{model_id}", headers=admin, json={**budget, "max_request_minor": 4}
        )
    )
    client.app.state.settings.ai_isolated_free_enabled = True
    return connection_id, budget


@pytest.mark.parametrize(
    ("trace", "state"),
    [
        ({}, "succeeded"),
        ({"state": "succeeded"}, "succeeded"),
        ({"state": "failed"}, "failed"),
        ({"failed": True}, "failed"),
        ({"state": "streaming", "run_id": "expired-fixture-run"}, "interrupted"),
        ({"interrupted": True}, "interrupted"),
        ({"interrupted": True, "failed": True}, "interrupted"),
        ({"aborted": True}, "canceled"),
    ],
)
def test_continue_history_uses_the_same_state_as_the_conversation_api(
    wallet, upstream, trace, state
):
    client, _, member, _, _, _, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    path = "/api/v1/ai/conversations"
    conversation_id = data(client.post(path, headers=member, json={"title": "旧对话"}))["id"]
    with sessions() as db:
        db.add_all(
            [
                AIMessage(conversation_id=conversation_id, role="user", content="Earlier question"),
                AIMessage(
                    conversation_id=conversation_id,
                    role="assistant",
                    content="Earlier answer",
                    tool_trace=json.dumps(trace),
                ),
            ]
        )
        db.commit()

    body = {"conversation_id": conversation_id, "content": "Next question"}
    receipt = events(send(wallet, "history-replay", **body))[-1]["receipt"]
    assert receipt["billing_mode"] == "free" and receipt["debited_units"] == 0
    expected = [{"role": "user", "content": "Next question"}]
    if state == "succeeded":
        expected = [
            {"role": "user", "content": "Earlier question"},
            {"role": "assistant", "content": "Earlier answer"},
            *expected,
        ]
    assert upstream[0][0][2]["messages"] == expected
    history = data(client.get(f"{path}/{conversation_id}", headers=member))["messages"]
    previous_answer = next(row for row in history if row["content"] == "Earlier answer")
    assert previous_answer["state"] == state
    assert events(send(wallet, "history-replay", **body))[-1]["receipt"] == receipt
    assert len(upstream[0]) == 1


def test_free_ai_default_request_limit_and_user_override(wallet, upstream):
    client, admin, member, _, uid, _, _ = wallet
    path = ADMIN + "/free-ai/policies"
    enable_free_ai(wallet, budget_minor=100, default_user=True, daily_requests=1)
    assert data(client.get(f"{path}/users/default", headers=admin)) == {
        "daily_tokens": 400,
        "daily_requests": 1,
        "paused": False,
    }
    assert data(client.get(f"{path}/users/{uid}", headers=admin)) is None

    first = events(send(wallet, "default-first"))[-1]["receipt"]
    assert events(send(wallet, "default-first"))[-1]["receipt"] == first
    assert len(upstream[0]) == 1
    denied = send(wallet, "default-second")
    assert denied.status_code == 429 and denied.json()["code"] == 42925
    assert len(upstream[0]) == 1

    usage_url = f"{ADMIN}/free-ai/usage/users/{uid}"
    usage = data(client.get(usage_url, headers=admin))
    assert usage["active_requests"] == 1
    assert usage["user_limits"]["daily_requests"] == 1
    assert client.get(usage_url, headers=member).status_code == 403

    data(client.put(f"{path}/users/{uid}", headers=admin, json={"daily_tokens": 450}))
    assert send(wallet, "default-second").status_code == 429
    assert data(client.get(usage_url, headers=admin))["user_limits"] == {
        "daily_tokens": 450,
        "daily_requests": 1,
        "paused": False,
    }

    data(
        client.put(
            f"{path}/users/{uid}",
            headers=admin,
            json={
                "daily_tokens": 400,
                "daily_requests": 2,
            },
        )
    )
    second = events(send(wallet, "default-second"))[-1]["receipt"]
    assert second["billing_mode"] == "free" and second["debited_units"] == 0
    assert len(upstream[0]) == 2
    assert data(client.get(usage_url, headers=admin))["active_requests"] == 2


def test_free_ai_known_tokens_release_unused_tokens_without_wallet_debit(wallet, upstream):
    client, admin, member, _, uid, model_id, _ = wallet
    client.app.state.settings.ai_isolated_free_enabled = True
    assert send(wallet, "no-free-policy").json()["code"] == 40925
    assert upstream[0] == []
    enable_free_ai(wallet)
    quote = data(
        client.post(AI + "/quotes", headers=member, json={"model_id": model_id, "content": "ok"})
    )
    assert quote["maximum_units"] == 0
    first = events(send(wallet, "free-first", quote_id=quote["quote_id"]))[-1]["receipt"]
    assert first["billing_mode"] == "free" and first["debited_units"] == 0
    second = events(send(wallet, "free-second"))[-1]["receipt"]
    assert second["debited_units"] == 0
    assert send(wallet, "no-more-tokens").json()["code"] == 42925
    assert len(upstream[0]) == 2 and balance(wallet)["available"] == 0
    path = ADMIN + "/free-ai/usage"
    assert client.get(f"{path}/users/{uid}", headers=member).status_code == 403
    used = data(client.get(f"{path}/users/{uid}", headers=admin))
    assert used["known_tokens"] == 26 and used["held_tokens"] == 0 and used["requests"] == 2
    platform = data(client.get(f"{path}/platform/default", headers=admin))
    assert (
        platform["warning"] is True
        and platform["held_minor"] == 8
        and platform["awaiting_statement"] == 2
    )


def test_free_ai_unknown_dispatched_cost_keeps_provider_budget_reserved(wallet, upstream):
    client, admin, _, _, uid, _, _ = wallet
    connection_id, budget = enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    path = ADMIN + "/free-ai/policies"
    data(
        client.put(
            f"{path}/providers/{connection_id}", headers=admin, json={**budget, "daily_minor": 4}
        )
    )
    upstream[2]["unknown_usage"] = True
    first = events(send(wallet, "unknown-free-usage"))[-1]["receipt"]
    assert first["reason"] == "usage_unverified" and first["debited_units"] == 0
    assert send(wallet, "provider-budget").json()["code"] == 42926
    assert len(upstream[0]) == 1
    usage = data(client.get(f"{ADMIN}/free-ai/usage/users/{uid}", headers=admin))
    assert usage["known_tokens"] == 0 and usage["held_tokens"] == 386


def test_free_ai_pause_after_reservation_prevents_dispatch_and_releases_budget(wallet, upstream):
    client, admin, _, _, uid, model_id, sessions = wallet
    _, budget = enable_free_ai(wallet)
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db, db.get(User, uid), AIPlatformChatInput(model_id=model_id, content="ok"), "pause"
        )
        run_id = run.id
    path = ADMIN + "/free-ai/policies/platform/default"
    data(client.put(path, headers=admin, json={**budget, "paused": True}))
    with sessions() as db:
        assert ai_wallet.claim_dispatch(db, uid, run_id) is None
        assert ai_wallet.finish(db, uid, run_id, reason="interrupted").debited == 0
    platform = data(client.get(ADMIN + "/free-ai/usage/platform/default", headers=admin))
    assert platform["held_minor"] == 0 and platform["held_tokens"] == 0
    assert upstream[0] == []


def test_free_ai_platform_budget_serializes_two_users(wallet, upstream):
    client, admin, member, other, _, model_id, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=4)
    with sessions() as db:
        other_id = db.scalar(select(User.id).where(User.email == "wallet-other@example.com"))
    data(
        client.put(
            f"{ADMIN}/models/{model_id}/grants/{other_id}", headers=admin, json={"allowed": True}
        )
    )
    data(
        client.put(
            f"{ADMIN}/free-ai/policies/users/{other_id}", headers=admin, json={"daily_tokens": 2000}
        )
    )
    _, _, controls, arrived, resume = upstream
    controls["hold"] = True
    barrier = Barrier(2)

    def submit(headers):
        barrier.wait(timeout=5)
        return client.post(
            AI + "/runs", headers=headers, json={"model_id": model_id, "content": "ok"}
        )

    with ThreadPoolExecutor(2) as executor:
        calls = [executor.submit(submit, headers) for headers in (member, other)]
        try:
            assert arrived.wait(timeout=5)
            done, active = wait(calls, timeout=5, return_when=FIRST_COMPLETED)
            assert len(done) == len(active) == 1
            assert next(iter(done)).result().json()["code"] == 42926
        finally:
            resume.set()
        assert events(next(iter(active)).result())[-1]["receipt"]["billing_mode"] == "free"
    assert len(upstream[0]) == 1


def test_free_ai_statement_releases_difference_and_stops_after_overrun(wallet, upstream):
    client, admin, member, _, _, _, _ = wallet
    connection_id, _ = enable_free_ai(wallet, token_limit=3000, budget_minor=4)
    route = f"{ADMIN}/connections/{connection_id}/statement-entries"
    usage_route = f"{ADMIN}/free-ai/usage/platform/default"
    payload = {
        "statement_ref": "fixture-doc",
        "line_ref": "zero",
        "provider_request_id": "free-zero",
        "currency": "USD",
        "amount_minor": 0,
    }
    upstream[2]["request_id"] = "free-zero"
    first = events(send(wallet, "free-zero"))[-1]["receipt"]
    assert send(wallet, "unbilled-block").json()["code"] == 42926
    assert client.post(route, headers=member, json=payload).status_code == 403
    row = data(client.post(route, headers=admin, json=payload))
    assert row["free_run_id"] == first["run_id"] and row["attempt_id"] is None
    assert row["status"] == "matched_no_estimate"
    assert data(client.post(route, headers=admin, json=payload)) == row
    usage = data(client.get(usage_route, headers=admin))
    assert usage["held_minor"] == 0 and usage["matched_statement_minor"] == 0
    assert usage["awaiting_statement"] == 0 and usage["statement_exceeded"] is False
    reconcile = data(
        client.get(f"{ADMIN}/wallet/reconciliation/runs/{first['run_id']}", headers=admin)
    )
    assert reconcile["provider_request_id"] == "free-zero" and reconcile["supplier_cost_minor"] == 0
    assert reconcile["consistent"] is True and reconcile["debited_units"] == 0

    upstream[2]["request_id"] = "free-overrun"
    second = events(send(wallet, "free-overrun"))[-1]["receipt"]
    extra = {
        **payload,
        "line_ref": "overrun",
        "provider_request_id": "free-overrun",
        "amount_minor": 5,
    }
    excess = data(client.post(route, headers=admin, json=extra))
    assert excess["status"] == "ceiling_exceeded" and excess["free_run_id"] == second["run_id"]
    duplicate = data(client.post(route, headers=admin, json={**extra, "line_ref": "duplicate"}))
    assert duplicate["status"] == "already_reconciled" and duplicate["free_run_id"] is None
    usage = data(client.get(usage_route, headers=admin))
    assert usage["statement_exceeded"] is True and usage["matched_statement_minor"] == 5
    assert send(wallet, "after-overrun").json()["code"] == 42926
    assert len(upstream[0]) == 2 and balance(wallet)["available"] == 0


def test_free_ai_statement_rejects_ambiguous_request_reference(wallet, upstream):
    client, admin, _, _, _, model_id, _ = wallet
    connection_id, _ = enable_free_ai(wallet, budget_minor=8)
    upstream[2]["request_id"] = "shared-reference"
    events(send(wallet, "free-shared-id"))
    data(
        client.patch(
            f"{ADMIN}/models/{model_id}",
            headers=admin,
            json={
                "supplier_rates": {
                    "currency": "USD",
                    "input_minor_per_million": 1000,
                    "output_minor_per_million": 1000,
                },
                "probe_max_cost_minor": 10,
            },
        )
    )
    settings = client.app.state.settings
    settings.ai_probe_daily_limit = 20
    settings.ai_probe_daily_budget_minor = 100
    settings.ai_probe_currency = "USD"
    data(
        client.post(f"{ADMIN}/models/{model_id}/probe", headers=admin, json={"capability": "text"})
    )
    row = data(
        client.post(
            f"{ADMIN}/connections/{connection_id}/statement-entries",
            headers=admin,
            json={
                "statement_ref": "fixture-doc",
                "line_ref": "shared",
                "provider_request_id": "shared-reference",
                "currency": "USD",
                "amount_minor": 0,
            },
        )
    )
    assert row["status"] == "ambiguous" and row["free_run_id"] is None and row["attempt_id"] is None


def test_free_ai_statement_uses_first_match_utc_day_and_never_rearms_on_replay(wallet, upstream):
    client, admin, _, _, _, model_id, sessions = wallet
    connection_id, _ = enable_free_ai(wallet, token_limit=3000, budget_minor=20)
    yesterday = utcnow().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(minutes=1)
    upstream[2]["request_id"] = "late-statement"
    first = events(send(wallet, "previous-day-run"))[-1]["receipt"]
    with sessions.begin() as db:
        db.get(AIFreeReservation, first["run_id"]).day = yesterday.date().isoformat()

    route = f"{ADMIN}/connections/{connection_id}/statement-entries"
    usage = f"{ADMIN}/free-ai/usage/models/{model_id}"
    payload = {
        "statement_ref": "fixture-doc",
        "line_ref": "late",
        "provider_request_id": "late-statement",
        "currency": "USD",
        "amount_minor": 5,
    }
    bill = data(client.post(route, headers=admin, json=payload))
    assert bill["status"] == "ceiling_exceeded"
    report = data(client.get(usage, headers=admin))
    assert report["requests"] == 0 and report["statement_exceeded"] is True
    assert send(wallet, "after-late-overrun").json()["code"] == 42926
    assert len(upstream[0]) == 1
    with sessions.begin() as db:
        audit = db.scalar(
            select(AIPlatformAudit).where(AIPlatformAudit.action == "supplier.statement")
        )
        audit.created_at = yesterday

    assert data(client.post(route, headers=admin, json=payload)) == bill
    assert data(client.get(usage, headers=admin))["statement_exceeded"] is False
    upstream[2]["request_id"] = "next-allowed"
    assert events(send(wallet, "after-pause-day"))[-1]["receipt"]["debited_units"] == 0
    assert len(upstream[0]) == 2


def test_free_ai_statement_can_match_late_provider_header_after_cancel(wallet, upstream):
    client, admin, member, _, _, _, sessions = wallet
    connection_id, _ = enable_free_ai(wallet)
    _, _, controls, arrived, resume = upstream
    controls.update(hold=True, request_id="late-free-reference")
    with ThreadPoolExecutor(1) as pool:
        request = pool.submit(send, wallet, "cancel-free")
        try:
            assert arrived.wait(timeout=5)
            with sessions() as db:
                run = db.scalar(select(AIWalletRun).where(AIWalletRun.state == "reserved"))
                run_id, message_id = run.id, run.message_id
            result = data(
                client.post(
                    f"{AI}/messages/{message_id}/cancel", headers=member, json={"run_id": run_id}
                )
            )
            assert result["state"] == "canceled"
        finally:
            resume.set()
        assert events(request.result(timeout=8))[-1]["receipt"]["debited_units"] == 0
    row = data(
        client.post(
            f"{ADMIN}/connections/{connection_id}/statement-entries",
            headers=admin,
            json={
                "statement_ref": "fixture-doc",
                "line_ref": "canceled",
                "provider_request_id": "late-free-reference",
                "currency": "USD",
                "amount_minor": 1,
            },
        )
    )
    assert row["free_run_id"] == run_id
    receipt = data(client.get(f"{AI}/runs/{run_id}/receipt", headers=member))
    assert receipt["state"] == "canceled" and receipt["debited_units"] == 0
    assert "provider_request_id" not in receipt


def test_admin_published_credit_rates_lock_each_quote_and_replay(wallet):
    client, admin, member, _, _, model_id, _ = wallet
    grant(wallet, 5000)
    path = f"{ADMIN}/models/{model_id}/user-credit-pricing"
    rates = {
        "input_units_per_million": 2_000_000,
        "output_units_per_million": 3_000_000,
        "max_output": 64,
    }
    assert client.put(path + "/draft", headers=member, json=rates).status_code == 403

    def save(rates):
        return data(client.put(path + "/draft", headers=admin, json=rates))["draft"]["version"]

    def publish(version):
        return client.post(path + "/publish", headers=admin, json={"version": version})

    def quote():
        return data(
            client.post(
                AI + "/quotes", headers=member, json={"model_id": model_id, "content": "ok"}
            )
        )

    stale = save(rates)
    first = save(rates)
    assert publish(stale).status_code == 409
    assert data(publish(first))["published"]["version"] == first
    old_quote = quote()
    second = save({**rates, "input_units_per_million": 0, "output_units_per_million": 0})
    assert quote()["policy_version"] == first
    assert data(publish(second))["published"]["version"] == second
    new_quote = quote()
    assert new_quote["maximum_units"] == 0 and new_quote["policy_version"] == second
    old_receipt = events(send(wallet, "old-price", quote_id=old_quote["quote_id"]))[-1]["receipt"]
    assert old_receipt["policy_version"] == first and old_receipt["debited_units"] == 29
    new_receipt = events(send(wallet, "new-price", quote_id=new_quote["quote_id"]))[-1]["receipt"]
    assert new_receipt["policy_version"] == second and new_receipt["debited_units"] == 0
    assert (
        events(send(wallet, "old-price", quote_id=old_quote["quote_id"]))[-1]["receipt"]
        == old_receipt
    )
    assert balance(wallet)["available"] == 4971 and balance(wallet)["reserved"] == 0


def test_wallet_quote_is_single_use_and_locks_policy_across_price_change(
    wallet, upstream, monkeypatch
):
    client, _, member, other, _, model_id, sessions = wallet
    grant(wallet, 10)
    body = {"model_id": model_id, "content": "quote me"}
    assert client.post(AI + "/quotes", headers=other, json=body).status_code == 403
    quote = data(client.post(AI + "/quotes", headers=member, json=body))
    assert quote["maximum_units"] == 392 and quote["available_units"] == 10
    assert balance(wallet)["reserved"] == 0 and upstream[0] == []
    quote_id = quote["quote_id"]
    assert send(wallet, "quoted", body["content"], quote_id=quote_id).status_code == 402
    grant(wallet, 790, "fund-after-quote")
    assert send(wallet, "different-content", "same size", quote_id=quote_id).status_code == 409
    assert upstream[0] == []
    monkeypatch.setattr(
        ai_wallet, "POLICY", {**ai_wallet.POLICY, "version": "test-next", "output_units": 2}
    )
    receipt = events(send(wallet, "quoted", body["content"], quote_id=quote_id))[-1]["receipt"]
    assert receipt["quote_id"] == quote_id and receipt["policy_version"] == "isolated-text-v1"
    assert receipt["quote_units"] == 392 and receipt["debited_units"] == 13
    assert (
        events(send(wallet, "quoted", body["content"], quote_id=quote_id))[-1]["receipt"] == receipt
    )
    assert send(wallet, "new-request", body["content"], quote_id=quote_id).status_code == 409
    with sessions() as db:
        assert db.get(AIWalletQuote, quote_id).run_id == receipt["run_id"]
    assert len(upstream[0]) == 1


def test_wallet_quote_rejects_expiration_and_context_change_before_dispatch(wallet, upstream):
    client, _, member, _, _, model_id, sessions = wallet
    grant(wallet, 800)
    first = events(send(wallet, "context-first"))[-1]
    convo_id = first["conversation_id"]
    body = {"model_id": model_id, "content": "next", "conversation_id": convo_id}
    stale = data(client.post(AI + "/quotes", headers=member, json=body))["quote_id"]
    with sessions.begin() as db:
        db.get(
            AIMessage, first["message_id"]
        ).content = "NO"  # Change meaning without changing history size.
    assert (
        send(wallet, "stale-context", "next", conversation_id=convo_id, quote_id=stale).status_code
        == 409
    )
    expired = data(client.post(AI + "/quotes", headers=member, json=body))["quote_id"]
    with sessions.begin() as db:
        db.get(AIWalletQuote, expired).expires_at = utcnow() - timedelta(seconds=1)
    assert (
        send(wallet, "stale-time", "next", conversation_id=convo_id, quote_id=expired).status_code
        == 409
    )
    assert len(upstream[0]) == 1 and balance(wallet)["reserved"] == 0


def test_wallet_quote_and_run_follow_the_switch_in_every_environment(wallet, upstream):
    client, admin, member, _, _, model_id, _ = wallet
    # 所有者确认正式环境同样开放对话：是否开放只由对话计量开关决定，与环境无关。
    for environment in ("test", "production"):
        client.app.state.settings.environment = environment
        client.app.state.settings.ai_isolated_wallet_enabled = False
        for path in ["/quotes", "/runs"]:
            for body in (
                {"model_id": model_id, "content": "gate"},
                {"content": "旧客户端自动选择"},
            ):
                for headers in [member, admin]:
                    response = client.post(AI + path, headers=headers, json=body)
                    assert (response.status_code, response.json()["code"]) == (409, 40920)
            assert client.post(AI + path, json={"content": "gate"}).status_code == 401
        client.app.state.settings.ai_isolated_wallet_enabled = True
        # 开关开启后，未登录仍然被拒绝；已登录用户可以正常取得报价。
        assert (
            client.post(AI + "/quotes", json={"model_id": model_id, "content": "gate"}).status_code
            == 401
        )
        quote = data(
            client.post(
                AI + "/quotes", headers=member, json={"model_id": model_id, "content": "gate"}
            )
        )
        assert quote["model_id"] == model_id and quote["quote_id"]
    assert upstream[0] == []


def test_wallet_reserve_actual_usage_release_and_idempotent_replay(wallet, upstream):
    client, _, member, other, _, model_id, sessions = wallet
    assert data(client.get(AI + "/catalog", headers=member))["default_model_id"] == model_id
    assert data(client.get(AI + "/catalog", headers=other))["chat_available"] is False
    assert send(wallet, "insufficient").status_code == 402
    assert upstream[0] == []
    first = grant(wallet, 7, "early", minutes=10)
    grant(wallet, 500, "late")
    request_id = str(uuid4())
    result = events(send(wallet, request_id))
    assert [event["type"] for event in result] == ["status", "delta", "done"]
    receipt = result[-1]["receipt"]
    assert receipt["quote_units"] == 386 and receipt["debited_units"] == 13
    assert balance(wallet)["available"] == 494 and balance(wallet)["reserved"] == 0
    assert len(upstream[0]) == 1 and upstream[0][0][2]["max_tokens"] == 256
    replay = client.post(
        AI + "/runs",
        headers=member,
        json={
            "model_id": model_id,
            "content": "ok",
            "request_id": request_id,
        },
    )
    assert events(replay)[-1]["receipt"] == receipt
    assert send(wallet, request_id, "changed").status_code == 409
    assert len(upstream[0]) == 1
    assert client.get(f"{AI}/runs/{receipt['run_id']}/receipt", headers=other).status_code == 404
    with sessions() as db:
        bucket = db.get(AIWalletBucket, first["bucket_id"])
        assert bucket.available == 0 and bucket.reserved == 0
        rows = db.scalars(
            select(AIWalletEvent).where(AIWalletEvent.run_id == receipt["run_id"])
        ).all()
        assert sum(row.available_delta for row in rows) == -13
        assert sum(row.reserved_delta for row in rows) == 0


def test_wallet_local_grant_cannot_fund_external_model(wallet, upstream):
    client, admin, _, _, uid, _, _ = wallet
    expiration = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    payload = dict(
        user_id=uid, grant_key="local", units=700, expires_at=expiration, scope="local_only"
    )
    route = ADMIN + "/wallet/grants"
    first = data(client.post(route, headers=admin, json=payload))
    assert data(client.post(route, headers=admin, json=payload)) == first
    assert (
        client.post(route, headers=admin, json={**payload, "scope": "general"}).status_code == 409
    )
    grant(wallet, 100, "general-small")
    assert balance(wallet)["available"] == 100
    assert send(wallet, "scope-rejected").status_code == 402
    assert upstream[0] == []
    grant(wallet, 450, "general-funded")
    assert events(send(wallet, "scope-accepted"))[-1]["receipt"]["debited_units"] == 13
    assert balance(wallet)["available"] == 537


def test_wallet_admin_reconciles_snapshots_against_events(wallet, upstream):
    client, admin, member, _, uid, _, sessions = wallet
    local = grant(wallet, 500, "local-snapshot", scope="local_only")["bucket_id"]
    external = grant(wallet, 500, "general-snapshot")["bucket_id"]
    receipt = events(send(wallet, "reconciliation"))[-1]["receipt"]
    assert receipt["debited_units"] == 13
    route = f"{ADMIN}/wallet/reconciliation"
    params = {"user_id": uid, "limit": 1}
    assert client.get(route, headers=member, params=params).status_code == 403
    first = data(client.get(route, headers=admin, params=params))
    assert first == {
        "items": [
            dict(
                bucket_id=local,
                scope="local_only",
                available=500,
                reserved=0,
                ledger_available=500,
                ledger_reserved=0,
                consistent=True,
            )
        ],
        "next_after_id": local,
    }
    with sessions.begin() as db:
        db.get(
            AIWalletBucket, external
        ).available += 1  # Simulate a snapshot drift without changing the ledger.
    second = data(client.get(route, headers=admin, params={**params, "after_id": local}))
    assert second == {
        "items": [
            dict(
                bucket_id=external,
                scope="general",
                available=488,
                reserved=0,
                ledger_available=487,
                ledger_reserved=0,
                consistent=False,
            )
        ],
        "next_after_id": None,
    }
    assert balance(wallet)["available"] == 488
    run_route = f"{route}/runs/{receipt['run_id']}"
    assert client.get(run_route, headers=member).status_code == 403
    report = data(client.get(run_route, headers=admin))
    assert report["consistent"] is True and report["provider_usage_quality"] == "exact"
    assert report["supplier_cost_minor"] is None
    assert report["ledger_held_units"] == receipt["quote_units"]
    assert report["ledger_debited_units"] == 13 and report["ledger_outstanding_units"] == 0


@pytest.mark.parametrize(
    "control,reason", [("reject", "provider_failed"), ("unknown_usage", "usage_unverified")]
)
def test_wallet_provider_failure_releases_without_delivering(wallet, upstream, control, reason):
    client, admin, _, _, _, _, _ = wallet
    grant(wallet, 500)
    upstream[2][control] = True
    result = events(send(wallet, "failed"))
    assert [item["type"] for item in result] == ["status", "error"]
    assert result[-1]["receipt"]["reason"] == reason
    assert result[-1]["receipt"]["debited_units"] == 0
    assert balance(wallet)["available"] == 500 and balance(wallet)["reserved"] == 0
    receipt = result[-1]["receipt"]
    report = data(
        client.get(f"{ADMIN}/wallet/reconciliation/runs/{receipt['run_id']}", headers=admin)
    )
    assert report["provider_usage_quality"] == "unknown" and report["supplier_cost_minor"] is None
    assert report["consistent"] is True and report["ledger_outstanding_units"] == 0


@pytest.mark.parametrize(
    "code,reason",
    [
        ("upstream_timeout", "provider_timeout"),
        ("upstream_incomplete", "provider_incomplete"),
        ("private fixture detail", "provider_failed"),
    ],
)
def test_wallet_replays_sanitized_provider_failure_without_debit(wallet, monkeypatch, code, reason):
    grant(wallet, 500)
    calls = []

    def fail(*args):
        calls.append(True)
        raise ProviderError(code)

    monkeypatch.setattr(Provider, "complete_text", fail)
    result = events(send(wallet, "provider-failure"))[-1]
    assert result["type"] == "error" and result["state"] == "failed"
    assert result["receipt"]["reason"] == reason
    assert result["receipt"]["debited_units"] == 0
    assert "private fixture detail" not in json.dumps(result)
    assert balance(wallet)["available"] == 500 and balance(wallet)["reserved"] == 0
    assert events(send(wallet, "provider-failure"))[-1]["receipt"] == result["receipt"]
    assert len(calls) == 1


@pytest.mark.parametrize("identity", ["another-vendor-model", None])
def test_wallet_unverified_model_never_delivers_or_debits(wallet, upstream, identity):
    client, admin, member, _, _, _, _ = wallet
    grant(wallet, 500)
    upstream[2]["reply_model"] = identity
    first = events(send(wallet, "identity"))
    assert [e["type"] for e in first] == ["status", "error"]
    stored = data(client.get(f"{AI}/conversations/{first[0]['conversation_id']}", headers=member))
    assert [m["content"] for m in stored["messages"] if m["role"] == "assistant"] == [""]
    receipt = first[-1]["receipt"]
    assert receipt["reason"] == "model_unverified" and receipt["usage_verification"] == "pending"
    assert receipt["debited_units"] == 0 and receipt["served_model"] == identity
    assert balance(wallet)["available"] == 500 and balance(wallet)["reserved"] == 0
    report = data(
        client.get(f"{ADMIN}/wallet/reconciliation/runs/{receipt['run_id']}", headers=admin)
    )
    assert report["provider_usage_quality"] == "unknown" and report["supplier_cost_minor"] is None
    assert events(send(wallet, "identity"))[-1]["receipt"] == receipt and len(upstream[0]) == 1


def test_free_identity_conflict_holds_supplier_budget_until_statement(wallet, upstream):
    *_, sessions = wallet
    enable_free_ai(wallet)
    upstream[2]["reply_model"] = "unrelated-model"
    receipt = events(send(wallet, "held-identity"))[-1]["receipt"]
    with sessions() as db:
        hold = db.get(AIFreeReservation, receipt["run_id"])
        assert hold.state == "awaiting_statement" and hold.actual_tokens is None
        assert hold.token_ceiling > 0 and hold.provider_request_id


@pytest.mark.parametrize("identity", ["fixture-chat", "fixture-chat-20260101"])
def test_wallet_recognized_model_and_snapshot_still_settle(wallet, upstream, identity):
    grant(wallet, 500)
    upstream[2]["reply_model"] = identity
    result = events(send(wallet, "recognized"))[-1]
    assert result["type"] == "done" and result["receipt"]["served_model"] == identity
    assert result["receipt"]["debited_units"] == 13


def test_wallet_delivered_truncation_settles_verified_usage_and_survives_replay(wallet, upstream):
    client, _, member, _, _, _, _ = wallet
    grant(wallet, 500)
    upstream[2]["finish_reason"] = "length"
    result = events(send(wallet, "truncated"))[-1]
    assert result["type"] == "done" and result["truncated"] is True
    assert result["receipt"]["reason"] == "output_limit"
    assert result["receipt"]["debited_units"] == 13
    replay = events(send(wallet, "truncated"))[-1]
    assert replay["truncated"] is True and replay["receipt"] == result["receipt"]
    assert len(upstream[0]) == 1
    history = data(client.get(f"{AI}/conversations/{result['conversation_id']}", headers=member))[
        "messages"
    ]
    assert history[-1]["truncated"] is True and history[-1]["content"] == result["reply"]
    assert balance(wallet)["available"] == 487 and balance(wallet)["reserved"] == 0


def test_wallet_concurrent_reservation_and_cancel_blocks_late_charge(wallet, upstream):
    client, _, member, other, _, _, sessions = wallet
    _, _, controls, arrived, resume = upstream
    controls["hold"] = True
    grant(wallet, 500)
    barrier = Barrier(2)

    def submit(key):
        barrier.wait(timeout=5)
        return send(wallet, key)

    with ThreadPoolExecutor(2) as executor:
        futures = [executor.submit(submit, key) for key in ("race-a", "race-b")]
        try:
            assert arrived.wait(timeout=5)
            done, active = wait(futures, timeout=5, return_when=FIRST_COMPLETED)
            assert len(done) == len(active) == 1
            assert next(iter(done)).result().status_code == 402
            assert balance(wallet)["reserved"] == 386
            with sessions() as db:
                run = db.scalar(select(AIWalletRun).where(AIWalletRun.state == "reserved"))
                assert run.dispatched_at is not None
                path = f"{AI}/messages/{run.message_id}/cancel"
                body = {"run_id": run.id}
            assert client.post(path, headers=other, json=body).status_code == 404
            assert data(client.post(path, headers=member, json=body))["state"] == "canceled"
            assert data(client.post(path, headers=member, json=body))["state"] == "canceled"
            assert balance(wallet)["available"] == 500 and balance(wallet)["reserved"] == 0
        finally:
            resume.set()
        finished = events(next(iter(active)).result(timeout=6))
    assert finished[-1]["receipt"]["state"] == "canceled"
    assert finished[-1]["receipt"]["debited_units"] == 0
    assert len(upstream[0]) == 1


def test_wallet_sweeper_recovers_expired_reservation_and_bucket(wallet, upstream):
    client, _, _, _, uid, model_id, sessions = wallet
    grant(wallet, 500)
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db,
            db.get(User, uid),
            AIPlatformChatInput(model_id=model_id, content="ok"),
            "expired",
        )
        run.expires_at = utcnow() - timedelta(seconds=1)
        db.scalar(select(AIWalletBucket)).expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
        run_id = run.id
    ai_wallet.sweep_expired(sessions)
    ai_wallet.sweep_expired(sessions)
    assert balance(wallet)["available"] == balance(wallet)["reserved"] == 0
    with sessions() as db:
        run = db.get(AIWalletRun, run_id)
        assert (run.state, run.debited, run.dispatched_at) == ("interrupted", 0, None)
        rows = db.scalars(select(AIWalletEvent)).all()
        assert (
            sum(row.available_delta for row in rows) == sum(row.reserved_delta for row in rows) == 0
        )
    assert upstream[0] == []


def test_isolated_wallet_follows_its_switch_in_every_environment():
    # 所有者确认正式环境同样开放对话：开关开启即可用，不依赖环境，也不依赖某一个指定的模型。
    for environment in ("test", "production"):
        on = Settings(environment=environment, ai_isolated_wallet_enabled=True)
        assert on.ai_isolated_wallet_ready is True
        assert (
            Settings(
                environment=environment, ai_isolated_wallet_enabled=False
            ).ai_isolated_wallet_ready
            is False
        )


def test_user_chooses_among_open_models_and_each_debits_its_own_price(wallet, upstream):
    client, admin, member, other, _, first, sessions = wallet
    priced_id, closed_id = str(uuid4()), str(uuid4())
    with sessions() as db:
        connection_id = db.get(AIPlatformModel, first).connection_id
        db.add_all(
            [
                AIPlatformModel(
                    id=priced_id,
                    connection_id=connection_id,
                    provider_model_id="fixture-chat-priced",
                    name="Priced model",
                    capabilities=["text"],
                    verified_capabilities=["text"],
                    status="published",
                    access="all",
                ),
                AIPlatformModel(
                    id=closed_id,
                    connection_id=connection_id,
                    provider_model_id="fixture-chat-closed",
                    name="Closed model",
                    capabilities=["text"],
                    verified_capabilities=["text"],
                    status="draft",
                    access="all",
                ),
            ]
        )
        db.commit()
    # 管理员给第二个模型单独定价：每百万输入 2 个单位，输出不计费。
    path = f"{ADMIN}/models/{priced_id}/user-credit-pricing"
    version = data(
        client.put(
            path + "/draft",
            headers=admin,
            json={
                "input_units_per_million": 2_000_000,
                "output_units_per_million": 0,
                "max_output": 256,
            },
        )
    )["draft"]["version"]
    data(client.post(path + "/publish", headers=admin, json={"version": version}))
    # 每个输入 token 扣 2 个单位，带上下文时需要预占 600 多个单位，因此发放 5000。
    grant(wallet, 5000)

    catalog = data(client.get(AI + "/catalog", headers=member))
    # 后台已上架的模型都向用户开放；未上架的模型不出现在目录里。
    assert sorted(item["id"] for item in catalog["models"]) == sorted([first, priced_id])
    assert all(item["capabilities"] == ["text"] for item in catalog["models"])
    assert catalog["chat_available"] is True and catalog["blocked_code"] is None
    assert catalog["default_model_id"] == first

    def post(headers, model_id, key, **fields):
        return client.post(
            AI + "/runs",
            headers={**headers, "Idempotency-Key": key},
            json={"model_id": model_id, "content": "ok", **fields},
        )

    upstream[2]["reply_model"] = "fixture-chat-priced"
    priced = events(post(member, priced_id, "priced"))[-1]["receipt"]
    assert upstream[0][-1][2]["model"] == priced["served_model"] == "fixture-chat-priced"
    assert priced["debited_units"] == 2 * priced["input_tokens"]
    # 没有单独定价的模型按默认标准扣额度：输入与输出各 1 个单位。
    upstream[2]["reply_model"] = "fixture-chat"
    plain_turn = events(post(member, first, "plain"))[-1]
    assert plain_turn["receipt"]["debited_units"] == (
        plain_turn["receipt"]["input_tokens"] + plain_turn["receipt"]["output_tokens"]
    )
    # 同一个对话里可以换用另一个模型。
    upstream[2]["reply_model"] = "fixture-chat-priced"
    switched = events(
        post(member, priced_id, "switched", conversation_id=plain_turn["conversation_id"])
    )[-1]["receipt"]
    assert switched["debited_units"] == 2 * switched["input_tokens"]
    with sessions() as db:
        used = db.scalar(select(AIWalletRun.model_id).where(AIWalletRun.request_key == "switched"))
        assert used == priced_id
    # 未上架的模型不能使用；已上架但未授权给该用户的模型同样不能使用。
    assert post(member, closed_id, "closed").status_code == 403
    assert [item["id"] for item in data(client.get(AI + "/catalog", headers=other))["models"]] == [
        priced_id
    ]
    assert post(other, first, "not-granted").status_code == 403
    debited = (
        priced["debited_units"] + plain_turn["receipt"]["debited_units"] + switched["debited_units"]
    )
    assert balance(wallet)["available"] == 5000 - debited and balance(wallet)["reserved"] == 0
    # 管理员在后台设置的默认模型优先于配置文件里的默认模型。
    data(
        client.put(
            ADMIN + "/routing",
            headers=admin,
            json={"default_model_id": priced_id, "fallback_model_id": None},
        )
    )
    assert data(client.get(AI + "/catalog", headers=member))["default_model_id"] == priced_id


def test_continuation_preserves_complete_turn_across_failed_history(wallet, upstream):
    client, _, member, _, _, model, sessions = wallet
    enable_free_ai(wallet, token_limit=3000, budget_minor=30)
    cid = data(client.post(AI + "/conversations", headers=member, json={"title": "续聊"}))["id"]
    with sessions.begin() as db:
        for role, value, trace in [
            ("user", "基准问题", {}),
            ("assistant", "可信回答", {}),
            *[
                (role, f"{value}{i}", trace)
                for i in range(5)
                for role, value, trace in [
                    ("user", "失败问题", {}),
                    ("assistant", "残片", {"state": "failed"}),
                ]
            ],
            ("user", "没有回复的问题", {}),
        ]:
            db.add(
                AIMessage(
                    conversation_id=cid, role=role, content=value, tool_trace=json.dumps(trace)
                )
            )
    body = {"content": "继续", "conversation_id": cid}
    q = data(client.post(AI + "/quotes", headers=member, json={"model_id": model, **body}))
    receipt = events(send(wallet, "continue-once", quote_id=q["quote_id"], **body))[-1]["receipt"]
    assert upstream[0][0][2]["messages"] == [
        {"role": "user", "content": "基准问题"},
        {"role": "assistant", "content": "可信回答"},
        {"role": "user", "content": "继续"},
    ]
    assert (
        events(send(wallet, "continue-once", quote_id=q["quote_id"], **body))[-1]["receipt"]
        == receipt
    )
    assert len(upstream[0]) == 1


def test_relay_preview_route_persists_partial_events_and_never_debits_wire_usage(
    wallet, upstream, monkeypatch
):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    from pydantic import SecretStr

    client, admin, member, _, uid, model_id, sessions = wallet
    connection_id, _ = enable_free_ai(wallet, token_limit=10_000, budget_minor=50)
    settings = client.app.state.settings
    settings.ai_relay_preview_connection_id = connection_id
    settings.ai_relay_preview_user_id = uid
    settings.ai_relay_preview_api_key = SecretStr("fake-preview-key")
    calls = []

    test_tls_context = ai_providers.ssl.create_default_context()
    monkeypatch.setattr(ai_providers.ssl, "create_default_context", lambda **_: test_tls_context)

    class SimulatedNewAPI(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append((self.path, payload))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("X-Oneapi-Request-Id", "mock-newapi-req")
            self.end_headers()

            def emit(row):
                body = json.dumps({"model": "fixture-chat", **row}, ensure_ascii=False)
                self.wfile.write(("data: " + body + "\n\n").encode())
                self.wfile.flush()

            for word in ["研", "时", "好"]:
                emit({"choices": [{"index": 0, "delta": {"content": word}, "finish_reason": None}]})
                time.sleep(0.03)
            emit({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            emit({"choices": [], "usage": {"prompt_tokens": 40, "completion_tokens": 2}})
            self.wfile.write(b"data: [DONE]\n\n")

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), SimulatedNewAPI) as mock:
        thread = Thread(target=mock.serve_forever, daemon=True)
        thread.start()
        try:
            settings.ai_relay_preview_base_url = f"http://127.0.0.1:{mock.server_port}/v1"
            quote = data(
                client.post(
                    AI + "/quotes",
                    headers=member,
                    json={"model_id": model_id, "content": "preview test"},
                )
            )
            before = balance(wallet)
            args = {"quote_id": quote["quote_id"]}
            streamed = events(send(wallet, "preview", "preview test", **args))
        finally:
            mock.shutdown()
            thread.join(timeout=3)
    assert [row["type"] for row in streamed] == ["status", "delta", "delta", "delta", "done"]
    assert [row["text"] for row in streamed[1:4]] == ["研", "时", "好"]
    receipt = streamed[-1]["receipt"]
    assert receipt["debited_units"] == 0
    assert receipt["usage_verification"] == "pending"
    assert receipt["input_tokens"] is None and receipt["output_tokens"] is None
    report = data(
        client.get(f"{ADMIN}/wallet/reconciliation/runs/{receipt['run_id']}", headers=admin)
    )
    member_receipt = data(client.get(f"{AI}/runs/{receipt['run_id']}/receipt", headers=member))
    assert member_receipt == receipt
    assert report["state"] == "succeeded"  # Answer delivery, not a supplier usage receipt.
    assert report["provider_usage_quality"] == "unknown"
    assert report["supplier_cost_minor"] is None and report["usage_verification"] == "pending"
    assert balance(wallet) == before
    assert events(send(wallet, "preview", "preview test", **args))[-1]["receipt"] == receipt
    assert len(calls) == 1
    path, payload = calls[0]
    assert path == "/v1/chat/completions"
    assert payload["model"] == "fixture-chat" and payload["max_tokens"] == 2000
    assert payload["messages"] == [{"role": "user", "content": "preview test"}]
    assert upstream[0] == []
    with sessions() as db:
        reservation = db.get(AIFreeReservation, receipt["run_id"])
        assert reservation.provider_request_id == "mock-newapi-req"
        assert reservation.state == "awaiting_statement" and reservation.actual_tokens is None


def test_relay_preview_does_not_send_when_grant_revoked_before_worker(
    wallet, upstream, monkeypatch
):
    from pydantic import SecretStr

    from app.services import ai_relay_preview

    client, admin, _, _, uid, model_id, _ = wallet
    connection_id, _ = enable_free_ai(wallet, token_limit=10_000, budget_minor=50)
    settings = client.app.state.settings
    settings.ai_relay_preview_connection_id = connection_id
    settings.ai_relay_preview_user_id = uid
    settings.ai_relay_preview_base_url = "https://relay.example.test/v1"
    settings.ai_relay_preview_api_key = SecretStr("fake-preview-key")
    original = ai_wallet.claim_dispatch
    reached = []

    def claim(db, user_id, run_id, **kw):
        data(
            client.put(
                f"{ADMIN}/models/{model_id}/grants/{uid}",
                headers=admin,
                json={"allowed": False},
            )
        )
        reached.append(True)
        return original(db, user_id, run_id, **kw)

    def should_not_call(*args, **kwargs):
        pytest.fail("revoked preview must not dispatch")

    monkeypatch.setattr(ai_wallet, "claim_dispatch", claim)
    monkeypatch.setattr(ai_relay_preview.RelayPreview, "stream_text", should_not_call)
    receipt = events(send(wallet, "preview-revoked"))[-1]["receipt"]
    assert reached == [True] and receipt["state"] == "interrupted"
    assert receipt["debited_units"] == 0 and upstream[0] == []


def test_long_cjk_quote_equals_dispatch_and_preserves_independent_history(wallet, upstream):
    import hashlib

    client, _, member, _, _, model_id, sessions = wallet
    grant(wallet, 100000)
    cid = data(
        client.post(
            AI + "/conversations", headers=member, json={"title": "复盘", "scene": "review"}
        )
    )["id"]
    with sessions.begin() as db:
        for role, content, trace in [
            ("user", "上次问题", {}),
            ("assistant", "有效答复", {}),
            ("user", "失败问题", {}),
            ("assistant", "无效残片", {"state": "failed"}),
            ("user", "孤立问题", {}),
        ]:
            db.add(
                AIMessage(
                    conversation_id=cid, role=role, content=content, tool_trace=json.dumps(trace)
                )
            )
    body = {"model_id": model_id, "scene": "review", "conversation_id": cid, "content": "研" * 8000}
    oversized = {**body, "content": "研" * 8193}
    assert client.post(AI + "/quotes", headers=member, json=oversized).status_code == 400
    assert send(wallet, "oversize", **oversized).status_code == 400
    assert not upstream[0]
    quote = data(client.post(AI + "/quotes", headers=member, json=body))
    terminal = events(send(wallet, "long", quote_id=quote["quote_id"], **body))[-1]["receipt"]
    replay = events(send(wallet, "long", quote_id=quote["quote_id"], **body))[-1]["receipt"]
    assert terminal == replay and len(upstream[0]) == 1
    messages = upstream[0][0][2]["messages"]
    assert [m["content"] for m in messages if m["role"] in ("user", "assistant")] == [
        "上次问题",
        "有效答复",
        body["content"],
    ]
    with sessions() as db:
        assert (
            db.get(AIWalletQuote, quote["quote_id"]).context_hash
            == hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode()).hexdigest()
        )


@pytest.mark.parametrize(
    ("scene", "required"), [("review", "学习复盘"), ("interview", "每轮只问一道题")]
)
def test_isolated_scene_quote_is_actual_dispatch_and_does_not_fetch_other_history(
    wallet, upstream, scene, required
):
    import hashlib

    client, _, member, other, _, model, sessions = wallet
    grant(wallet, 100000)
    path = AI + "/conversations"
    foreign = data(client.post(path, headers=other, json={"scene": scene}))["id"]
    own = data(client.post(path, headers=member, json={"scene": scene}))["id"]
    with sessions.begin() as db:
        for cid, role, value in [
            (foreign, "user", "PRIVATE-FOREIGN"),
            (foreign, "assistant", "SECRET-FOREIGN"),
            (own, "user", "earlier"),
            (own, "assistant", "complete"),
        ]:
            db.add(AIMessage(conversation_id=cid, role=role, content=value, tool_trace="{}"))
    body = {"model_id": model, "scene": scene, "content": "研" * 8000, "conversation_id": own}
    for invalid, code in [
        ({**body, "scene": "future-scene"}, 400),
        ({**body, "conversation_id": foreign}, 404),
    ]:
        assert client.post(AI + "/quotes", headers=member, json=invalid).status_code == code
        assert send(wallet, "rejected", **invalid).status_code == code
    assert not upstream[0]
    q = data(client.post(AI + "/quotes", headers=member, json=body))
    result = events(send(wallet, "scene-run", quote_id=q["quote_id"], **body))[-1]["receipt"]
    assert (
        events(send(wallet, "scene-run", quote_id=q["quote_id"], **body))[-1]["receipt"] == result
    )
    assert len(upstream[0]) == 1
    wire = upstream[0][0][2]["messages"]
    assert [m["role"] for m in wire] == ["system", "user", "assistant", "user"]
    assert required in wire[0]["content"] and "learning-scene-v1" in wire[0]["content"]
    assert [m["content"] for m in wire[1:]] == ["earlier", "complete", body["content"]]
    assert "FOREIGN" not in str(wire)
    with sessions() as db:
        quote = db.get(AIWalletQuote, q["quote_id"])
        assert quote.policy["scene_prompt_version"] == "learning-scene-v1"
        assert (
            quote.context_hash
            == hashlib.sha256(json.dumps(wire, ensure_ascii=False).encode()).hexdigest()
        )
        assert quote.policy["input_max"] == sum(len(m["content"].encode()) for m in wire) + 3 * 128


def test_wallet_scene_update_requires_fresh_quote_without_dispatch(wallet, upstream, monkeypatch):
    from app.services import ai_scene_context

    client, _, member, _, _, model, sessions = wallet
    body = {"model_id": model, "scene": "interview", "content": "练习"}
    quote = data(client.post(AI + "/quotes", headers=member, json=body))
    monkeypatch.setattr(ai_scene_context, "SCENE_PROMPT_VERSION", "synthetic-next-version")
    blocked = send(wallet, "unused", quote_id=quote["quote_id"], **body)
    assert blocked.status_code == 409 and blocked.json()["code"] == 40923 and not upstream[0]
    with sessions() as db:
        assert db.get(AIWalletQuote, quote["quote_id"]).run_id is None
        assert db.scalar(select(AIWalletRun.id)) is None


def test_normal_completion_can_take_longer_than_catalog_budget(wallet, upstream):
    # Real TLS fixture withholds headers beyond the 12s discovery/probe budget.
    enable_free_ai(wallet)
    seen, _, controls, *_ = upstream
    controls.update(hold=True, hold_seconds=13)
    result = events(send(wallet, "normal-slow-reply"))
    assert result[-1]["type"] == "done", result[-1]
    assert result[-1]["receipt"]["debited_units"] == 0
    assert len(seen) == 1
    assert events(send(wallet, "normal-slow-reply"))[-1]["type"] == "done"
    assert len(seen) == 1


def test_normal_completion_budget_expires_without_charge_or_retry(wallet, upstream, monkeypatch):
    enable_free_ai(wallet)
    seen, _, controls, *_ = upstream
    monkeypatch.setattr(ai_providers, "_COMPLETION_TIMEOUT", 0.25)
    controls.update(hold=True, hold_seconds=1)
    result = events(send(wallet, "normal-expired"))[-1]
    assert result["type"] == "error"
    assert result["receipt"]["reason"] == "provider_timeout"
    assert result["receipt"]["debited_units"] == 0
    assert events(send(wallet, "normal-expired"))[-1]["type"] == "error"
    assert len(seen) == 1


def test_local_text_excerpt_reaches_synthetic_upstream_as_plain_user_content(wallet, upstream):
    """The integrated wallet accepts the browser's bounded plain-text projection, not a file."""
    client, _, member, _, _, model_id, _ = wallet
    grant(wallet, 10000)
    content = "请根据记录作答\n\n文件：sample.txt\n合成观测值：23"
    body = {"model_id": model_id, "content": content}
    quote = data(client.post(AI + "/quotes", headers=member, json=body))
    terminal = events(send(wallet, "local-text-proof", quote_id=quote["quote_id"], **body))[-1]
    assert terminal["type"] == "done"
    assert len(upstream[0]) == 1
    captured = upstream[0][0][2]["messages"][-1]
    assert captured == {"role": "user", "content": content}


def test_normal_queue_expiry_never_starts_supplier(wallet, upstream, monkeypatch):
    """Advance only the synthetic queue clock, not the running supplier clock."""
    from datetime import timedelta

    import anyio

    from app.services import ai_wallet_stream

    grant(wallet, 500)
    original_sync = anyio.to_thread.run_sync
    real_now = ai_wallet.utcnow
    waited = []

    async def delay_worker(fn, *args, **kwargs):
        # Only the ordinary stream's abandonable generation job; FastAPI also uses this pool.
        if kwargs.get("abandon_on_cancel") is True and not waited:
            waited.append(True)
            monkeypatch.setattr(ai_wallet, "utcnow", lambda: real_now() + timedelta(seconds=61))
        return await original_sync(fn, *args, **kwargs)

    monkeypatch.setattr(ai_wallet_stream.anyio.to_thread, "run_sync", delay_worker)
    first = events(send(wallet, "queue-expired"))[-1]
    assert waited and not upstream[0]
    assert first["type"] == "error" and first["receipt"]["reason"] == "expired"
    assert first["receipt"]["debited_units"] == 0
    assert balance(wallet)["reserved"] == 0
    assert events(send(wallet, "queue-expired"))[-1]["receipt"] == first["receipt"]
    assert not upstream[0]
