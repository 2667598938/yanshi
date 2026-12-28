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
from app.models import AIConversation, AIMessage, User
from app.models.ai import (
    AIFreeReservation,
    AIPlatformAudit,
    AIPlatformModel,
    AIWalletBucket,
    AIWalletEvent,
    AIWalletQuote,
    AIWalletRun,
)
from app.modules.account.services.security import hash_password
from app.modules.ai.schemas.ai import AIPlatformChatInput
from app.modules.ai.services import ai_providers, ai_wallet, ai_wallet_stream
from app.modules.ai.services.ai_providers import Provider, ProviderError
from app.seed import seed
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


def test_gateway_long_question_and_history_are_quoted_and_sent_as_complete_turns(wallet, upstream):
    client, _, member, other, uid, model_id, sessions = wallet
    grant(wallet, 200_000)
    assert data(client.get(AI + "/catalog", headers=member))["max_message_chars"] == 32_000
    assert data(client.get(AI + "/catalog", headers=other))["blocked_code"] == 40321
    with sessions.begin() as db:
        convo = AIConversation(user_id=uid)
        db.add(convo)
        db.flush()
        cid = convo.id
        # Only the recent pair fits. The old short answer must not appear alone.
        for role, content in [
            ("user", "早" * 25_000),
            ("assistant", "旧答"),
            ("user", "近问"),
            ("assistant", "近答"),
        ]:
            db.add(AIMessage(conversation_id=cid, role=role, content=content))
    question = "研" * 8000
    body = {"model_id": model_id, "conversation_id": cid, "content": question}
    quote = data(client.post(AI + "/quotes", headers=member, json=body))
    result = events(
        send(wallet, "long", question, conversation_id=cid, quote_id=quote["quote_id"])
    )[-1]
    assert result["type"] == "done"
    assert upstream[0][-1][2]["messages"] == [
        {"role": "user", "content": "近问"},
        {"role": "assistant", "content": "近答"},
        {"role": "user", "content": question},
    ]
    assert (
        events(send(wallet, "long", question, conversation_id=cid, quote_id=quote["quote_id"]))[-1][
            "receipt"
        ]
        == result["receipt"]
    )
    assert (
        client.post(
            AI + "/quotes", headers=member, json={**body, "content": "a" * 32_001}
        ).status_code
        == 400
    )
    assert len(upstream[0]) == 1 and balance(wallet)["reserved"] == 0


def test_configured_generation_deadline_releases_reservation(wallet, upstream):
    client, _, _, _, _, _, _ = wallet
    grant(wallet, 500)
    client.app.state.settings.ai_generation_timeout_seconds = 1
    seen, _, control, arrived, resume = upstream
    control["hold"] = True
    with ThreadPoolExecutor() as executor:
        future = executor.submit(send, wallet, "deadline")
        try:
            assert arrived.wait(5)
            receipt = events(future.result(timeout=5))[-1]["receipt"]
        finally:
            resume.set()
    assert receipt["reason"] == "provider_timeout" and receipt["debited_units"] == 0
    assert len(seen) == 1 and balance(wallet)["reserved"] == 0


def test_slow_generation_keeps_stream_and_reservation_alive(wallet, upstream, monkeypatch):
    client, _, _, _, _, _, sessions = wallet
    grant(wallet, 500)
    client.app.state.settings.ai_generation_timeout_seconds = 150
    monkeypatch.setattr(ai_wallet_stream, "KEEPALIVE_SECONDS", 0.02)
    monkeypatch.setattr(ai_providers, "_TIMEOUT", 0.3)
    seen, _, control, arrived, resume = upstream
    control["hold"] = True
    with ThreadPoolExecutor() as executor:
        future = executor.submit(send, wallet, "slow")
        try:
            assert arrived.wait(5)
            with sessions() as db:
                run = db.scalar(select(AIWalletRun).where(AIWalletRun.request_key == "slow"))
                convo = db.get(AIConversation, db.get(AIMessage, run.message_id).conversation_id)
                assert run.expires_at == convo.busy_until
                assert run.expires_at >= run.dispatched_at + timedelta(seconds=150)
            time.sleep(0.5)  # Exceeds the connection deadline after TLS has connected.
            ai_wallet.sweep_expired(sessions)
        finally:
            resume.set()
        response = future.result(timeout=5)
    assert ": keep-alive\n\n" in response.text
    assert [row["type"] for row in events(response)] == ["status", "delta", "done"]
    assert events(response)[-1]["receipt"]["debited_units"] == 13
    assert len(seen) == 1 and balance(wallet)["reserved"] == 0


@pytest.mark.parametrize(
    ("status", "code", "reason"),
    [
        (429, "limit", "provider_rate_limited"),
        (503, "busy", "provider_unavailable"),
        (401, "forbidden", "provider_access_denied"),
        (404, "missing", "provider_not_found"),
        (400, "context_length_exceeded", "provider_input_limit"),
        (504, "timeout", "provider_timeout"),
    ],
)
def test_gateway_reports_supplier_rejections_once_without_debit(
    wallet, upstream, status, code, reason
):
    grant(wallet, 500)
    upstream[2]["http_failure"] = (status, code)
    terminal = events(send(wallet, "rejected"))[-1]
    assert terminal["type"] == "error" and terminal["receipt"]["reason"] == reason
    assert terminal["receipt"]["debited_units"] == 0
    assert "test-provider-secret-value" not in json.dumps(terminal)
    assert events(send(wallet, "rejected"))[-1]["receipt"] == terminal["receipt"]
    assert len(upstream[0]) == 1 and balance(wallet)["available"] == 500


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


@pytest.mark.parametrize("free", [True, False])
def test_statement_can_match_late_provider_header_after_cancel(wallet, upstream, free):
    client, admin, member, _, _, model_id, sessions = wallet
    if free:
        connection_id, _ = enable_free_ai(wallet)
    else:
        grant(wallet, 2000)
        with sessions.begin() as db:
            model = db.get(AIPlatformModel, model_id)
            connection_id = model.connection_id
            model.supplier_rates = {
                "currency": "USD",
                "input_minor_per_million": 1,
                "output_minor_per_million": 1,
            }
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
    assert row["free_run_id" if free else "wallet_run_id"] == run_id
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
    for path in ("/catalog", "/enabled"):
        assert data(client.get(AI + path, headers=other))["blocked_code"] == 40321
        assert data(client.get(AI + path, headers=member))["chat_available"] is True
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
    deadline = (utcnow() + timedelta(hours=1)).isoformat() + "Z"
    local = grant(wallet, 500, "local-snapshot", scope="local_only", expires_at=deadline)[
        "bucket_id"
    ]
    external = grant(wallet, 500, "general-snapshot", expires_at=deadline)["bucket_id"]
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
                expires_at=deadline,
                expired=False,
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
                expires_at=deadline,
                expired=False,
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

    def fail(*args, on_request_id=None):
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


def test_explicit_wallet_model_rejects_silent_substitution_but_accepts_dated_snapshot(
    wallet, upstream
):
    grant(wallet, 500)
    upstream[2]["reply_model"] = "another-vendor-model"
    result = events(send(wallet, "mismatch"))[-1]
    assert result["type"] == "error" and "reply" not in result
    assert result["receipt"]["reason"] == "provider_model_mismatch"
    assert result["receipt"]["served_model"] == "another-vendor-model"
    assert result["receipt"]["debited_units"] == 0
    assert balance(wallet)["available"] == 500 and balance(wallet)["reserved"] == 0
    replay = events(send(wallet, "mismatch"))[-1]
    assert replay["receipt"] == result["receipt"] and len(upstream[0]) == 1
    upstream[2]["reply_model"] = "fixture-chat-20260101"
    result = events(send(wallet, "snapshot"))[-1]
    assert result["type"] == "done" and result["receipt"]["served_model"] == "fixture-chat-20260101"
    assert balance(wallet)["available"] == 487 and balance(wallet)["reserved"] == 0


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
        assert ai_wallet.reconcile_run(db, run_id)["consistent"]
        assert ai_wallet.reconcile_buckets(db, uid, 0, 1)["items"][0]["consistent"]
    ai_wallet.sweep_expired(sessions)
    ai_wallet.sweep_expired(sessions)
    assert balance(wallet)["available"] == balance(wallet)["reserved"] == 0
    with sessions() as db:
        run = db.get(AIWalletRun, run_id)
        assert (run.state, run.debited, run.dispatched_at) == ("interrupted", 0, None)
        assert ai_wallet.reconcile_run(db, run_id)["consistent"]
        assert ai_wallet.reconcile_buckets(db, uid, 0, 1)["items"][0]["consistent"]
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

    priced = events(post(member, priced_id, "priced"))[-1]["receipt"]
    assert priced["debited_units"] == 2 * priced["input_tokens"]
    # 没有单独定价的模型按默认标准扣额度：输入与输出各 1 个单位。
    plain_turn = events(post(member, first, "plain"))[-1]
    assert plain_turn["receipt"]["debited_units"] == (
        plain_turn["receipt"]["input_tokens"] + plain_turn["receipt"]["output_tokens"]
    )
    # 同一个对话里可以换用另一个模型。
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


def test_gateway_long_question_and_history_are_quoted_and_sent_as_complete_turns(wallet, upstream):
    client, _, member, other, uid, model_id, sessions = wallet
    grant(wallet, 200_000)
    assert data(client.get(AI + "/catalog", headers=member))["max_message_chars"] == 32_000
    assert data(client.get(AI + "/catalog", headers=other))["blocked_code"] == 40321
    with sessions.begin() as db:
        convo = AIConversation(user_id=uid)
        db.add(convo)
        db.flush()
        cid = convo.id
        # Only the recent pair fits. The old short answer must not appear alone.
        for role, content in [
            ("user", "早" * 25_000),
            ("assistant", "旧答"),
            ("user", "近问"),
            ("assistant", "近答"),
        ]:
            db.add(AIMessage(conversation_id=cid, role=role, content=content))
    question = "研" * 8000
    body = {"model_id": model_id, "conversation_id": cid, "content": question}
    quote = data(client.post(AI + "/quotes", headers=member, json=body))
    result = events(
        send(wallet, "long", question, conversation_id=cid, quote_id=quote["quote_id"])
    )[-1]
    assert result["type"] == "done"
    assert upstream[0][-1][2]["messages"] == [
        {"role": "user", "content": "近问"},
        {"role": "assistant", "content": "近答"},
        {"role": "user", "content": question},
    ]
    assert (
        events(send(wallet, "long", question, conversation_id=cid, quote_id=quote["quote_id"]))[-1][
            "receipt"
        ]
        == result["receipt"]
    )
    assert (
        client.post(
            AI + "/quotes", headers=member, json={**body, "content": "a" * 32_001}
        ).status_code
        == 400
    )
    assert len(upstream[0]) == 1 and balance(wallet)["reserved"] == 0


def test_configured_generation_deadline_releases_reservation(wallet, upstream):
    client, _, _, _, _, _, _ = wallet
    grant(wallet, 500)
    client.app.state.settings.ai_generation_timeout_seconds = 1
    seen, _, control, arrived, resume = upstream
    control["hold"] = True
    with ThreadPoolExecutor() as executor:
        future = executor.submit(send, wallet, "deadline")
        try:
            assert arrived.wait(5)
            receipt = events(future.result(timeout=5))[-1]["receipt"]
        finally:
            resume.set()
    assert receipt["reason"] == "provider_timeout" and receipt["debited_units"] == 0
    assert len(seen) == 1 and balance(wallet)["reserved"] == 0


def test_slow_generation_keeps_stream_and_reservation_alive(wallet, upstream, monkeypatch):
    client, _, _, _, _, _, sessions = wallet
    grant(wallet, 500)
    client.app.state.settings.ai_generation_timeout_seconds = 150
    monkeypatch.setattr(ai_wallet_stream, "KEEPALIVE_SECONDS", 0.02)
    monkeypatch.setattr(ai_providers, "_TIMEOUT", 0.3)
    seen, _, control, arrived, resume = upstream
    control["hold"] = True
    with ThreadPoolExecutor() as executor:
        future = executor.submit(send, wallet, "slow")
        try:
            assert arrived.wait(5)
            with sessions() as db:
                run = db.scalar(select(AIWalletRun).where(AIWalletRun.request_key == "slow"))
                convo = db.get(AIConversation, db.get(AIMessage, run.message_id).conversation_id)
                assert run.expires_at == convo.busy_until
                assert run.expires_at >= run.dispatched_at + timedelta(seconds=150)
            time.sleep(0.5)  # Exceeds the connection deadline after TLS has connected.
            ai_wallet.sweep_expired(sessions)
        finally:
            resume.set()
        response = future.result(timeout=5)
    assert ": keep-alive\n\n" in response.text
    assert [row["type"] for row in events(response)] == ["status", "delta", "done"]
    assert events(response)[-1]["receipt"]["debited_units"] == 13
    assert len(seen) == 1 and balance(wallet)["reserved"] == 0


def test_wallet_reconciles_each_run_against_each_bucket(wallet):
    client, admin, _, _, uid, _, sessions = wallet
    expires = (datetime.now(UTC) + timedelta(minutes=20)).isoformat()
    body = dict(user_id=uid, grant_key="split-1", units=100, expires_at=expires)
    route = ADMIN + "/wallet/grants"
    first = data(client.post(route, headers=admin, json=body))["bucket_id"]
    second = grant(wallet, 1000, "split-2")["bucket_id"]
    runs = [events(send(wallet, key))[-1]["receipt"]["run_id"] for key in ("one", "two")]

    def checks():
        with sessions() as db:
            page = ai_wallet.reconcile_buckets(db, uid, 0, 1)
            assert page["next_after_id"] == first
            buckets = page["items"] + ai_wallet.reconcile_buckets(db, uid, first, 1)["items"]
            reports = [ai_wallet.reconcile_run(db, run_id) for run_id in runs]
            assert all(b["reserved"] == b["ledger_reserved"] == 0 for b in buckets)
            assert all(b["available"] == b["ledger_available"] for b in buckets)
            assert all(r["ledger_outstanding_units"] == 0 for r in reports)
            return [r["consistent"] for r in buckets + reports]

    assert checks() == [True] * 4
    assert client.post(route, headers=admin, json=body).is_success
    # 保持每桶净额与快照同步，但把扣款挪到第二桶或把未过期余额提前作废。
    for fault in ("debit_order", "early_expiry", "missing_events", "malformed"):
        # 第二次扣款后的可退余额才能在不透支的前提下模拟过期。
        run_id = runs[1] if fault == "early_expiry" else runs[0]
        with sessions() as db:
            entries = db.query(AIWalletEvent).filter_by(run_id=run_id)
            release = entries.filter_by(bucket_id=first, kind="release").one()
            if fault == "debit_order":
                charge = entries.filter_by(kind="settle").one()
                charge.bucket_id = second
                other = entries.filter_by(bucket_id=second, kind="release").one()
                for entry, change in (
                    (release, -charge.reserved_delta),
                    (other, charge.reserved_delta),
                ):
                    entry.available_delta += change
                    entry.reserved_delta -= change
                    db.get(AIWalletBucket, entry.bucket_id).available += change
            elif fault == "early_expiry":
                db.get(AIWalletBucket, first).available -= release.available_delta
                release.kind, release.available_delta = "expire", 0
            elif fault == "missing_events":
                entries.filter_by(bucket_id=second).delete()
            else:
                run = db.get(AIWalletRun, run_id)
                run.allocation = [*run.allocation, {"bucket_id": first, "units": True}]
            db.flush()
            buckets = ai_wallet.reconcile_buckets(db, uid, 0, 2)["items"]
            assert all(b["available"] == b["ledger_available"] for b in buckets)
            assert not ai_wallet.reconcile_run(db, run_id)["consistent"]
            assert [b["consistent"] for b in buckets] == [
                fault == "missing_events",
                fault == "early_expiry",
            ]
    # 预占与退回一起错桶，按运行和按桶分别核对甚至每组净额都会对平。
    with sessions.begin() as db:
        for bucket_id, delta in ((first, -1), (second, 1)):
            for kind, change in (("reserve", delta), ("release", -delta)):
                entry = (
                    db.query(AIWalletEvent)
                    .filter_by(run_id=runs[0], bucket_id=bucket_id, kind=kind)
                    .one()
                )
                entry.available_delta -= change
                entry.reserved_delta += change
    assert checks() == [False, False, False, True]
    assert client.post(route, headers=admin, json=body).status_code == 409
    with sessions.begin() as db:
        for entry in db.query(AIWalletEvent).filter_by(run_id=runs[0]):
            if entry.kind in ("reserve", "release"):
                sign = 1 if entry.bucket_id == first else -1
                correction = sign if entry.kind == "reserve" else -sign
                entry.available_delta -= correction
                entry.reserved_delta += correction
    assert checks() == [True] * 4
    with sessions.begin() as db:
        charge = db.query(AIWalletEvent).filter_by(run_id=runs[0], kind="settle").one()
        charge.actor_id = (
            db.query(AIWalletEvent).filter_by(bucket_id=first, kind="grant").one().actor_id
        )
        assert charge.actor_id != uid
        charge_id = charge.id
    assert checks() == [False, True, False, True]
    with sessions.begin() as db:
        db.get(AIWalletEvent, charge_id).actor_id = uid
        # 两次生成反向错退 1 单位，按桶或按运行单独汇总都能对平。
        for run_id, shift in zip(runs, (1, -1), strict=True):
            for bucket_id, delta in ((first, shift), (second, -shift)):
                release = (
                    db.query(AIWalletEvent)
                    .filter_by(run_id=run_id, bucket_id=bucket_id, kind="release")
                    .one()
                )
                release.available_delta += delta
                release.reserved_delta -= delta
    assert checks() == [False] * 4
    assert client.post(route, headers=admin, json=body).status_code == 409


def test_branch_quote_and_supplier_share_prefix_and_scene(wallet, upstream):
    from app.modules.ai.services.ai import SCENES

    client, _, member, _, _, model_id, sessions = wallet
    grant(wallet, 5000)
    path = AI + "/conversations"
    parent = data(client.post(path, headers=member, json={"scene": "essay"}))["id"]
    with sessions() as db:
        db.add_all(
            [
                AIMessage(conversation_id=parent, role=role, content=value)
                for role, value in [("user", "第一问"), ("assistant", "第一答"), ("user", "第二问")]
            ]
        )
        db.commit()
        anchor = db.scalar(
            select(AIMessage.id).where(
                AIMessage.conversation_id == parent, AIMessage.role == "assistant"
            )
        )
    branch = data(
        client.post(
            f"{path}/{parent}/branches",
            headers=member,
            json={"message_id": anchor, "request_id": str(uuid4())},
        )
    )["id"]
    assert upstream[0] == []
    body = {"model_id": model_id, "conversation_id": branch, "content": "继续"}

    def quote(scene):
        return data(client.post(AI + "/quotes", headers=member, json={**body, "scene": scene}))

    plain = quote("general")
    quoted = quote("interview")
    assert (
        quoted["maximum_units"] - plain["maximum_units"] == len(SCENES["interview"].encode()) + 64
    )
    call = send(
        wallet,
        "branch-reply",
        "继续",
        conversation_id=branch,
        scene="interview",
        quote_id=quoted["quote_id"],
    )
    assert events(call)[-1]["type"] == "done"
    assert upstream[0][0][2]["messages"] == [
        {"role": "system", "content": SCENES["interview"]},
        {"role": "user", "content": "第一问"},
        {"role": "assistant", "content": "第一答"},
        {"role": "user", "content": "继续"},
    ]
    assert data(client.get(f"{path}/{branch}", headers=member))["scene"] == "interview"
    assert len(data(client.get(f"{path}/{parent}", headers=member))["messages"]) == 3
    before_delete = quote("essay")
    data(client.delete(f"{path}/{parent}", headers=member))
    stale = send(
        wallet,
        "stale-branch",
        "继续",
        conversation_id=branch,
        scene="essay",
        quote_id=before_delete["quote_id"],
    )
    assert stale.status_code == 409 and stale.json()["code"] == 40923
    assert len(upstream[0]) == 1


def test_scene_budget_counts_instructions_before_adding_history(wallet, upstream):
    from app.modules.ai.services.ai import SCENES

    client, _, member, _, _, model_id, sessions = wallet
    path = AI + "/conversations"
    cid = data(client.post(path, headers=member, json={"scene": "interview"}))["id"]
    content = "当轮"
    scene_cost = len(SCENES["interview"].encode()) + 64
    with sessions() as db:
        budget = client.app.state.settings.ai_history_budget_bytes
        width = budget - 128 - len(content.encode()) - 128 - 1
        db.add_all(
            [
                AIMessage(conversation_id=cid, role="user", content="q"),
                AIMessage(conversation_id=cid, role="assistant", content="x" * width),
            ]
        )
        db.commit()

    def quote(scene):
        return data(
            client.post(
                AI + "/quotes",
                headers=member,
                json={
                    "model_id": model_id,
                    "scene": scene,
                    "conversation_id": cid,
                    "content": content,
                },
            )
        )

    assert quote("general")["maximum_units"] == budget + 256
    assert quote("interview")["maximum_units"] == 128 + len(content.encode()) + scene_cost + 256
    assert upstream[0] == []


@pytest.mark.parametrize("good,bad", [(1, 31), (1, 32), (0, 32), (5, 27), (5, 28), (5, 29)])
def test_history_quote_after_failed_turns(wallet, upstream, good, bad):
    client, _, member, _, _, model, sessions = wallet
    enable_free_ai(wallet, token_limit=5000)
    cid = data(client.post(AI + "/conversations", headers=member, json={"title": "scan"}))["id"]
    with sessions.begin() as db:
        for i in range(good + bad):
            db.add(AIMessage(conversation_id=cid, role="user", content=f"q{i}"))
            db.add(
                AIMessage(
                    conversation_id=cid,
                    role="assistant",
                    content=f"a{i}",
                    tool_trace="{}" if i < good else '{"state":"failed"}',
                )
            )
    body = {"conversation_id": cid, "content": "next"}
    quote = data(client.post(AI + "/quotes", headers=member, json={"model_id": model, **body}))
    kept = min(good, 4)
    assert quote["history_coverage"] == {
        "included_turns": kept,
        "omitted_by": "turn_limit" if good > kept else None,
    }
    assert not upstream[0]
    response = send(wallet, "scan-window", quote_id=quote["quote_id"], **body)
    receipt = events(response)[-1]["receipt"]
    assert (
        events(send(wallet, "scan-window", quote_id=quote["quote_id"], **body))[-1]["receipt"]
        == receipt
    )
    assert len(upstream[0]) == 1
    assert receipt["debited_units"] == balance(wallet)["reserved"] == 0
    payload = [m["content"] for m in upstream[0][0][2]["messages"] if m["role"] != "system"]
    assert payload == [s for i in range(good - kept, good) for s in (f"q{i}", f"a{i}")] + ["next"]


def test_quote_scan_bound_distinguishes_uncertainty_from_known_omission(wallet, monkeypatch):
    from app.modules.ai.services import ai_history

    client, _, member, _, _, model, sessions = wallet
    monkeypatch.setattr(ai_history, "HISTORY_SCAN_ROWS", 4)
    cid = data(client.post(AI + "/conversations", headers=member, json={"title": "scan"}))["id"]
    with sessions.begin() as db:
        for i in range(4):
            db.add(AIMessage(conversation_id=cid, role="user", content=f"q{i}"))
            db.add(
                AIMessage(
                    conversation_id=cid,
                    role="assistant",
                    content=f"a{i}",
                    tool_trace='{"failed":true}',
                )
            )
    quote = data(
        client.post(
            AI + "/quotes",
            headers=member,
            json={"model_id": model, "conversation_id": cid, "content": "next"},
        )
    )
    assert quote["history_coverage"] == {"included_turns": 0, "omitted_by": "scan_limit"}


def publish_output_limit(wallet, max_output):
    client, admin, _, _, _, model_id, _ = wallet
    path = f"{ADMIN}/models/{model_id}/user-credit-pricing"
    draft = data(
        client.put(
            path + "/draft",
            headers=admin,
            json={
                "input_units_per_million": 0,
                "output_units_per_million": 0,
                "max_output": max_output,
            },
        )
    )["draft"]
    data(client.post(path + "/publish", headers=admin, json={"version": draft["version"]}))


def test_free_reply_uses_published_admin_cap_and_quotes_stay_locked(wallet, upstream):
    client, _, member, _, _, model_id, _ = wallet
    enable_free_ai(wallet, token_limit=6000, budget_minor=100)
    quote_body = {"model_id": model_id, "content": "ok"}
    fallback_quote = data(client.post(AI + "/quotes", headers=member, json=quote_body))
    assert fallback_quote["max_output_tokens"] == 256
    publish_output_limit(wallet, 1024)
    catalog = data(client.get(AI + "/catalog", headers=member))
    assert catalog["models"][0]["max_output_tokens"] == 1024
    quote = data(client.post(AI + "/quotes", headers=member, json=quote_body))
    assert quote["max_output_tokens"] == 1024 and quote["maximum_units"] == 0
    # Changing the admin cap affects new quotes, not the one already reserved/consented.
    publish_output_limit(wallet, 2048)
    assert (
        data(client.post(AI + "/quotes", headers=member, json=quote_body))["max_output_tokens"]
        == 2048
    )
    text = "长回复😀" * 2000
    upstream[2]["reply_content"] = text
    upstream[2]["completion_tokens"] = 600
    frames = events(send(wallet, "long-free", quote_id=quote["quote_id"]))
    assert frames[-1]["type"] == "done"
    assert frames[-1]["reply"] == text
    assert frames[-1]["receipt"]["debited_units"] == 0
    assert frames[-1]["receipt"]["max_output_tokens"] == 1024
    assert frames[-1]["receipt"]["output_tokens"] == 600
    chunks = [frame["text"] for frame in frames if frame["type"] == "delta"]
    assert len(chunks) > 1 and "".join(chunks) == text
    assert upstream[0][0][2]["max_tokens"] == 1024
    assert (
        events(send(wallet, "long-free", quote_id=quote["quote_id"]))[-1]["receipt"]
        == frames[-1]["receipt"]
    )
    assert len(upstream[0]) == 1


def test_long_free_reply_still_respects_token_and_supplier_budget(wallet, upstream):
    client, admin, _, _, uid, model_id, sessions = wallet
    enable_free_ai(wallet, token_limit=400, budget_minor=100)
    publish_output_limit(wallet, 1024)
    denied = send(wallet, "too-many-tokens")
    assert denied.status_code == 429 and denied.json()["code"] == 42925
    assert not upstream[0]
    data(
        client.put(
            f"{ADMIN}/free-ai/policies/users/{uid}", headers=admin, json={"daily_tokens": 4000}
        )
    )
    with sessions.begin() as db:
        db.get(AIPlatformModel, model_id).supplier_rates = {
            "currency": "USD",
            "input_minor_per_million": 0,
            "output_minor_per_million": 10_000_000,
        }
    denied = send(wallet, "supplier-ceiling")
    assert denied.status_code == 409 and denied.json()["code"] == 40925
    assert not upstream[0]


def test_large_settled_response_does_not_duplicate_oversized_done_event(wallet, upstream):
    enable_free_ai(wallet, token_limit=8000, budget_minor=100)
    publish_output_limit(wallet, 4096)
    text = "x" * 950_000
    upstream[2]["reply_content"] = text
    upstream[2]["completion_tokens"] = 4096
    frames = events(send(wallet, "oversized-done"))
    assert frames[-1]["type"] == "done" and frames[-1]["reply_in_deltas"] is True
    assert "reply" not in frames[-1]
    assert "".join(frame["text"] for frame in frames if frame["type"] == "delta") == text
    assert all(len(json.dumps(frame).encode()) < 1_048_576 for frame in frames)
    assert frames[-1]["receipt"]["debited_units"] == 0
    assert len(upstream[0]) == 1


def test_extended_free_reply_rechecks_cost_before_worker_dispatch(wallet, upstream, monkeypatch):
    _, _, _, _, _, model_id, sessions = wallet
    enable_free_ai(wallet, token_limit=5000, budget_minor=100)
    publish_output_limit(wallet, 1024)
    original = ai_wallet.claim_dispatch

    def change_rates_then_claim(db, *args, **kwargs):
        with sessions.begin() as config_db:
            config_db.get(AIPlatformModel, model_id).supplier_rates = {
                "currency": "USD",
                "input_minor_per_million": 0,
                "output_minor_per_million": 10_000_000,
            }
        return original(db, *args, **kwargs)

    monkeypatch.setattr(ai_wallet, "claim_dispatch", change_rates_then_claim)
    frames = events(send(wallet, "cost-changed-before-dispatch"))
    assert frames[-1]["type"] == "error"
    assert frames[-1]["receipt"]["debited_units"] == 0
    assert not upstream[0]


def enable_native(wallet):
    _, _, _, _, _, model_id, sessions = wallet
    with sessions.begin() as db:
        model = db.get(AIPlatformModel, model_id)
        model.capabilities = ["text", "stream_text"]
        model.verified_capabilities = ["text", "stream_text"]


def test_native_stream_only_for_verified_free_models(wallet, upstream):
    client, _, member, _, _, _, _ = wallet
    enable_native(wallet)
    grant(wallet, 3000)
    assert "native_stream" not in data(client.get(AI + "/catalog", headers=member))["models"][0]
    paid = events(send(wallet, "paid-verified-stream"))
    assert paid[-1]["receipt"]["debited_units"] == 13
    assert not upstream[0][-1][2].get("stream")
    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    assert data(client.get(AI + "/catalog", headers=member))["models"][0]["native_stream"] is True
    first = events(send(wallet, "free-verified-stream"))
    assert first[-1]["reply"] == "OK"
    assert "".join(row["text"] for row in first if row["type"] == "delta") == "OK"
    assert first[-1]["receipt"]["delivery_mode"] == "native_stream"
    assert first[-1]["receipt"]["debited_units"] == 0
    assert len(upstream[0]) == 2 and upstream[0][-1][2]["stream"] is True
    replay = events(send(wallet, "free-verified-stream"))
    assert replay[-1]["receipt"] == first[-1]["receipt"]
    assert len(upstream[0]) == 2


@pytest.mark.parametrize("control", ["unknown_usage", "stream_incomplete", "stream_json"])
def test_native_failed_completion_retains_free_hold_and_never_persists_reply(
    wallet, upstream, control
):
    client, admin, _, _, uid, _, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=4)
    enable_native(wallet)
    upstream[2][control] = True
    frames = events(send(wallet, "native-failed"))
    terminal = frames[-1]
    assert terminal["type"] == "error" and terminal["discard_provisional"]
    assert terminal["receipt"]["debited_units"] == 0
    assert terminal["receipt"]["state"] == "failed"
    with sessions() as db:
        reservation = db.get(AIFreeReservation, terminal["run_id"])
        assert reservation.state == "awaiting_statement" and reservation.actual_tokens is None
        assert reservation.provider_request_id == (
            "vendor-test-1" if control == "stream_json" else "native-test-1"
        )
        assert db.get(AIMessage, terminal["message_id"]).content == ""
    assert send(wallet, "native-budget-spent").json()["code"] == 42926
    assert len(upstream[0]) == 1
    usage = data(client.get(f"{ADMIN}/free-ai/usage/users/{uid}", headers=admin))
    assert usage["held_tokens"] > 0 and usage["known_tokens"] == 0


@pytest.mark.parametrize("cancel", [False, True])
def test_native_stream_delivers_before_supplier_finishes_and_cancel_preserves_hold(
    wallet, upstream, cancel
):
    import asyncio

    client, _, _, _, uid, model_id, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    enable_native(wallet)
    upstream[2].update(stream_parts=["第一段😀", "第二段"], stream_hold=True)

    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, provider, call = ai_wallet.begin_run(
            db,
            db.get(User, uid),
            AIPlatformChatInput(model_id=model_id, content="试验"),
            "live-stream",
        )

    async def watch():
        response = ai_wallet_stream.stream_run(sessions, run, provider, call)
        iterator = response.body_iterator
        try:
            status = json.loads((await anext(iterator)).split("data: ")[1])
            assert status["delivery_mode"] == "native_stream"
            first = json.loads((await asyncio.wait_for(anext(iterator), 3)).split("data: ")[1])
            assert first["text"] == "第一段😀" and first["provisional"] is True
            assert upstream[3].is_set() and not upstream[4].is_set()
            with sessions() as db:
                current = db.get(AIWalletRun, run.id)
                assert current.state == "reserved"
                assert db.get(AIMessage, run.message_id).content == ""
                if cancel:
                    ai_wallet.finish(db, uid, run.id, reason="canceled")
            if not cancel:
                upstream[4].set()
            rest = [
                json.loads(line.split("data: ")[1])
                async for line in iterator
                if line.startswith("id:")
            ]
            return [first, *rest]
        finally:
            await iterator.aclose()
            upstream[4].set()

    frames = asyncio.run(watch())
    finished = frames[-1]
    with sessions() as db:
        entry = db.get(AIFreeReservation, run.id)
        message = db.get(AIMessage, run.message_id)
        assert entry.state == "awaiting_statement" and entry.cost_ceiling_minor == 4
        assert entry.provider_request_id == "native-test-1"
        if cancel:
            assert finished["type"] == "error" and finished["discard_provisional"]
            assert finished["receipt"]["state"] == "canceled"
            assert entry.actual_tokens is None and message.content == ""
        else:
            assert finished["type"] == "done"
            assert (
                "".join(row["text"] for row in frames if row["type"] == "delta") == "第一段😀第二段"
            )
            assert entry.actual_tokens == 13 and message.content == "第一段😀第二段"
    assert len(upstream[0]) == 1


def test_native_capability_revoked_between_reservation_and_dispatch(wallet, upstream, monkeypatch):
    _, _, _, _, _, model_id, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    enable_native(wallet)
    original = ai_wallet.claim_dispatch

    def revoke(db, *args, **kwargs):
        with sessions.begin() as config:
            config.get(AIPlatformModel, model_id).verified_capabilities = ["text"]
        return original(db, *args, **kwargs)

    monkeypatch.setattr(ai_wallet, "claim_dispatch", revoke)
    terminal = events(send(wallet, "revoked-native"))[-1]
    assert terminal["type"] == "error" and terminal["receipt"]["state"] == "interrupted"
    assert not upstream[0]
    with sessions() as db:
        assert db.get(AIFreeReservation, terminal["run_id"]).state == "released"


def test_native_sse_over_actual_http_disconnect_stops_without_refunding_unknown_free_usage(
    wallet, upstream
):
    import socket
    import ssl
    import threading

    import httpx
    import uvicorn

    client, _, member, _, _, model_id, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    enable_native(wallet)
    upstream[2].update(stream_parts=["首段😀", "不应收到的尾段"], stream_hold=True)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(client.app, lifespan="off", log_level="error"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started
        with httpx.Client(timeout=5, trust_env=False, verify=ssl.create_default_context()) as http:
            with http.stream(
                "POST",
                f"http://127.0.0.1:{port}{AI}/runs",
                headers={**member, "Idempotency-Key": "native-network-disconnect"},
                json={"model_id": model_id, "content": "测试真实 HTTP"},
            ) as response:
                assert response.status_code == 200
                for line in response.iter_lines():
                    if line.startswith("data: "):
                        event = json.loads(line.removeprefix("data: "))
                        if event["type"] == "delta":
                            assert event["text"] == "首段😀" and event["provisional"] is True
                            assert upstream[3].is_set() and not upstream[4].is_set()
                            break
                else:
                    pytest.fail("no live delta received")
            # Exiting the real HTTP response disconnects before the provider's
            # final token count. There is no terminal reply to settle.
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                with sessions() as db:
                    run = db.get(AIWalletRun, event["run_id"])
                    if run.state != "reserved":
                        assert run.state == "interrupted"
                        entry = db.get(AIFreeReservation, run.id)
                        assert entry.actual_tokens is None and entry.state == "awaiting_statement"
                        assert db.get(AIMessage, run.message_id).content == ""
                        break
                time.sleep(0.03)
            else:
                pytest.fail("HTTP disconnect did not close the reserved run")
        assert len(upstream[0]) == 1
    finally:
        upstream[4].set()
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()


@pytest.mark.parametrize("overrun", [False, True])
def test_native_output_limit_and_untrusted_usage_do_not_bypass_reservation(
    wallet, upstream, overrun
):
    _, _, _, _, _, _, sessions = wallet
    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    enable_native(wallet)
    upstream[2].update(stream_stop="length", completion_tokens=257 if overrun else 256)
    terminal = events(send(wallet, "native-limit"))[-1]
    assert len(upstream[0]) == 1
    assert upstream[0][0][2]["max_tokens"] == 256
    with sessions() as db:
        entry = db.get(AIFreeReservation, terminal["run_id"])
        message = db.get(AIMessage, terminal["message_id"])
        if overrun:
            assert terminal["type"] == "error"
            assert terminal["receipt"]["reason"] == "usage_unverified"
            assert entry.actual_tokens is None and message.content == ""
        else:
            assert terminal["type"] == "done" and terminal["truncated"]
            assert terminal["receipt"]["reason"] == "output_limit"
            assert entry.actual_tokens == 266 and message.content == "OK"


@pytest.mark.parametrize("free", [False, True])
def test_request_profile_revision_invalidates_queued_provider_for_all_wallet_modes(
    wallet, upstream, monkeypatch, free
):
    from app.models.ai import AIPlatformConnection

    _, _, _, _, _, model_id, sessions = wallet
    if free:
        enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    else:
        grant(wallet, 2000)
    original = ai_wallet.claim_dispatch

    def change(db, *args, **kwargs):
        with sessions.begin() as config_db:
            model = config_db.get(AIPlatformModel, model_id)
            provider = config_db.get(AIPlatformConnection, model.connection_id)
            provider.request_profile = "completion_tokens"
            provider.revision += 1
        return original(db, *args, **kwargs)

    monkeypatch.setattr(ai_wallet, "claim_dispatch", change)
    terminal = events(send(wallet, "changed-profile-before-dispatch"))[-1]
    assert terminal["type"] == "error" and terminal["receipt"]["state"] == "interrupted"
    assert terminal["receipt"]["debited_units"] == 0 and not upstream[0]
    if free:
        with sessions() as db:
            assert db.get(AIFreeReservation, terminal["run_id"]).state == "released"
    else:
        assert balance(wallet)["available"] == 2000 and balance(wallet)["reserved"] == 0
