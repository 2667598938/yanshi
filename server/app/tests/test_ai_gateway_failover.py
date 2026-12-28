from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_ai_isolated_wallet import (
    balance,
    enable_free_ai,
    events,
    grant,
    send,
    wallet,
    wallet_database,
)
from test_ai_platform_gateway import ADMIN, AI, connection, data, upstream

from app.errors import ApiError
from app.models.ai import (
    AIFreeReservation,
    AIPlatformConnection,
    AIPlatformModel,
    AIWalletQuote,
    AIWalletRun,
)
from app.modules.ai.services import ai_model_governance, ai_providers, ai_traffic
from app.time import utcnow


def setup_routes(wallet, *, rpm=0, failures=1, free=False, native=False, anthropic_key=None):
    client, admin, member, _, _uid, primary, sessions = wallet
    if free:
        source, budget = enable_free_ai(wallet, token_limit=2000, budget_minor=6, daily_requests=1)
    else:
        grant(wallet, 2000)
        with sessions() as db:
            source = db.get(AIPlatformModel, primary).connection_id
    policy = {"requests_per_minute": rpm, "failure_threshold": failures, "cooldown_seconds": 120}
    path = f"{ADMIN}/connections/{source}"
    data(client.patch(path, headers=admin, json={"traffic_policy": policy}))
    if anthropic_key:
        cfg = connection(client, admin, "anthropic", "/anthropic")
        target = cfg["id"]
        data(
            client.patch(
                f"{ADMIN}/connections/{target}", headers=admin, json={"api_key": anthropic_key}
            )
        )
    else:
        target = connection(client, admin, suffix="/standby")["id"]
    backup = str(uuid4())
    with sessions.begin() as db:
        capabilities = ["text", "stream_text"] if native else ["text"]
        model = db.get(AIPlatformModel, primary)
        model.capabilities = model.verified_capabilities = capabilities
        db.add(
            AIPlatformModel(
                id=backup,
                connection_id=target,
                provider_model_id="backup-model",
                name="Backup",
                status="published",
                access="all",
                capabilities=capabilities,
                verified_capabilities=capabilities,
                supplier_rates={
                    "currency": "USD",
                    "input_minor_per_million": 100000,
                    "output_minor_per_million": 200000,
                },
            )
        )
    if free:
        prefix = ADMIN + "/free-ai/policies"
        data(client.put(f"{prefix}/providers/{target}", headers=admin, json=budget))
        data(
            client.put(
                f"{prefix}/models/{backup}", headers=admin, json={**budget, "max_request_minor": 5}
            )
        )
    data(
        client.put(
            ADMIN + "/routing",
            headers=admin,
            json={"default_model_id": primary, "fallback_model_id": backup},
        )
    )
    catalog = data(client.get(AI + "/catalog", headers=member))
    assert catalog["fallback_model_id"] == backup and catalog["automatic_routing"]
    return source, target, backup


def fail_first_dns(monkeypatch):
    lookups = []
    original = ai_providers.public_addresses

    def lookup(host):
        lookups.append(host)
        if len(lookups) == 1:
            raise ai_providers.socket.gaierror()
        return original(host)

    monkeypatch.setattr(ai_providers, "public_addresses", lookup)
    return lookups


@pytest.mark.parametrize("free,native", [(False, False), (True, False), (True, True)])
def test_pre_send_failure_moves_one_hold_and_replay_never_retries(
    wallet, upstream, monkeypatch, free, native
):
    client, admin, member, _, _uid, primary, sessions = wallet
    source, target, backup = setup_routes(wallet, free=free, native=native)
    quote = data(
        client.post(AI + "/quotes", headers=member, json={"model_id": "auto", "content": "ok"})
    )
    assert quote["routing_mode"] == "auto" and quote["model_id"] == primary
    route = {"model_id": "auto", "quote_id": quote["quote_id"]}
    lookups = fail_first_dns(monkeypatch)
    answer = events(send(wallet, "preflight", **route))[-1]
    assert answer["type"] == "done", answer
    receipt = answer["receipt"]
    assert receipt["model_id"] == backup and receipt["fallback_used"]
    assert receipt["debited_units"] == (0 if free else 13)
    assert events(send(wallet, "preflight", **route))[-1]["receipt"] == receipt
    assert send(wallet, "preflight").status_code == 409
    assert len(lookups) == 2 and len(upstream[0]) == 1
    assert upstream[0][0][0] == "/standby/chat/completions"
    assert upstream[0][0][2]["model"] == "backup-model"
    report = data(
        client.get(f"{ADMIN}/wallet/reconciliation/runs/{receipt['run_id']}", headers=admin)
    )
    assert report["consistent"] and report["estimated_supplier_cost_minor"] == 2
    assert report["supplier_cost_minor"] is None and "estimated_supplier_cost_minor" not in receipt
    with sessions() as db:
        assert len(db.scalars(select(AIWalletRun)).all()) == 1
        assert (
            ai_traffic.status(db.get(AIPlatformConnection, source), utcnow())["circuit"] == "open"
        )
        if free:
            (hold,) = db.scalars(select(AIFreeReservation)).all()
            assert (hold.connection_id, hold.model_id, hold.cost_ceiling_minor) == (
                target,
                backup,
                5,
            )
            assert hold.actual_tokens == 13 and hold.state == "awaiting_statement"
        else:
            assert balance(wallet)["available"] == 1987
    actions = data(client.get(ADMIN + "/audit", headers=admin))["items"]
    assert sum(row["action"] == "routing.fallback" for row in actions) == 1


def test_cross_protocol_fallback_translates_once_for_target_and_keeps_one_receipt(
    wallet, upstream, monkeypatch
):
    from app.modules.ai.services.ai import SCENES

    credential = str(uuid4())
    _, _, backup = setup_routes(wallet, free=True, native=True, anthropic_key=credential)
    lookups = fail_first_dns(monkeypatch)
    options = {"model_id": "auto", "scene": "plan", "content": "分解目标"}
    receipt = events(send(wallet, "translated", **options))[-1]["receipt"]
    assert receipt["model_id"] == backup and receipt["fallback_used"]
    assert (receipt["input_tokens"], receipt["output_tokens"]) == (15, 3)
    assert events(send(wallet, "translated", **options))[-1]["receipt"] == receipt
    assert len(lookups) == 2
    ((path, headers, payload),) = upstream[0]
    assert path == "/anthropic/messages"
    assert headers["x-api-key"] == credential and "Authorization" not in headers
    assert payload["stream"] and "stream_options" not in payload
    assert payload["system"] == [{"type": "text", "text": SCENES["plan"]}]
    assert payload["messages"] == [
        {"role": "user", "content": [{"type": "text", "text": "分解目标"}]}
    ]


def test_ambiguous_http_failure_only_routes_the_next_auto_request(wallet, upstream):
    client, admin, _member, _other, _, _primary, _sessions = wallet
    _source, _, backup = setup_routes(wallet)
    upstream[2]["http_failure"] = (503, "unavailable")
    receipt = events(send(wallet, "ambiguous", model_id="auto"))[-1]["receipt"]
    assert receipt["debited_units"] == 0 and not receipt["fallback_used"]
    assert send(wallet, "pinned").status_code == 429
    assert len(upstream[0]) == 1
    del upstream[2]["http_failure"]
    second = events(send(wallet, "new", model_id="auto"))[-1]["receipt"]
    assert second["model_id"] == backup and second["fallback_used"]
    assert events(send(wallet, "ambiguous", model_id="auto"))[-1]["receipt"] == receipt
    assert len(upstream[0]) == 2
    data(client.patch(f"{ADMIN}/models/{backup}", headers=admin, json={"access": "restricted"}))
    assert send(wallet, "revoked", model_id="auto").status_code == 429
    assert len(upstream[0]) == 2
    assert balance(wallet)["available"] == 1987


def test_explicit_model_and_overpriced_backup_are_never_retried(wallet, upstream, monkeypatch):
    _, _, _, _, _, primary, sessions = wallet
    _, _, backup = setup_routes(wallet, failures=0)
    with sessions.begin() as db:
        db.get(AIPlatformModel, backup).user_credit_pricing = {
            "published": {
                "input_units_per_million": 2_000_000,
                "output_units_per_million": 1_000_000,
                "max_output": 256,
                "version": "alt",
            }
        }
    for index, model_id in enumerate([primary, "auto"]):
        with monkeypatch.context() as patch:
            lookups = fail_first_dns(patch)
            result = events(send(wallet, f"failed-{index}", model_id=model_id))[-1]
            assert result["type"] == "error" and result["receipt"]["debited_units"] == 0
            assert len(lookups) == 1
    assert not upstream[0] and balance(wallet)["available"] == 2000


def test_free_backup_rechecks_budget_and_never_bypasses_a_pause(wallet, upstream, monkeypatch):
    client, admin, _, _, _, primary, sessions = wallet
    source, _, backup = setup_routes(wallet, free=True)
    data(
        client.put(
            f"{ADMIN}/free-ai/policies/models/{backup}",
            headers=admin,
            json={
                "currency": "USD",
                "daily_minor": 6,
                "max_request_minor": 5,
                "warning_percent": 80,
                "paused": True,
            },
        )
    )
    lookups = fail_first_dns(monkeypatch)
    assert events(send(wallet, "pause", model_id="auto"))[-1]["type"] == "error"
    assert len(lookups) == 1 and not upstream[0]
    with sessions() as db:
        (hold,) = db.scalars(select(AIFreeReservation)).all()
        assert hold.model_id == primary and hold.connection_id == source
        assert hold.state == "released" and hold.actual_tokens == 0


def test_minute_rate_and_half_open_trial_serialize_across_sessions(wallet):
    _client, _admin, _member, _, uid, _, sessions = wallet
    source, _, _backup = setup_routes(wallet, rpm=1)
    instant = utcnow()

    def admit(at):
        try:
            with sessions.begin() as db:
                ai_model_governance.lock_configuration(db)
                return ai_traffic.admit(db.get(AIPlatformConnection, source), at, 60)
        except ApiError as exc:
            assert exc.code == 42927
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        (epoch,) = filter(None, pool.map(admit, [instant, instant]))
    with sessions.begin() as db:
        ai_model_governance.lock_configuration(db)
        channel = db.get(AIPlatformConnection, source)
        assert ai_traffic.status(channel, instant)["rate_limited"]
        ai_traffic.observe(db, channel, epoch, "provider_timeout", uid, instant)
        ai_traffic.observe(db, channel, epoch, None, uid, instant)
        assert ai_traffic.status(channel, instant)["circuit"] == "open"
    later = instant + timedelta(seconds=121)
    with ThreadPoolExecutor(max_workers=2) as pool:
        (trial,) = filter(None, pool.map(admit, [later, later]))
    with sessions.begin() as db:
        ai_model_governance.lock_configuration(db)
        channel = db.get(AIPlatformConnection, source)
        ai_traffic.observe(db, channel, epoch, None, uid, later)
        assert ai_traffic.status(channel, later)["circuit"] == "open"
        ai_traffic.observe(db, channel, trial, None, uid, later)
        assert ai_traffic.status(channel, later)["circuit"] == "closed"


def test_paused_stream_with_content_is_never_replayed_on_backup(wallet, upstream):
    setup_routes(wallet, free=True, native=True)
    upstream[2]["stream_incomplete"] = True
    result = events(send(wallet, "broken", model_id="auto"))[-1]
    assert result["type"] == "error" and result["discard_provisional"]
    assert len(upstream[0]) == 1 and not result["receipt"]["fallback_used"]


def test_traffic_patch_preserves_other_limits_and_probes_share_user_slots(
    wallet, upstream, monkeypatch
):
    from app.modules.ai.services import ai_capability_probe, ai_wallet

    instant = utcnow()
    monkeypatch.setattr(ai_capability_probe, "utcnow", lambda: instant)
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: instant)
    client, admin, member, _, _, primary, _ = wallet
    source, _, backup = setup_routes(wallet, rpm=1)
    endpoint = f"{ADMIN}/connections/{source}"
    fields = {"traffic_policy": {"failure_threshold": 2}}
    assert client.patch(endpoint, headers=member, json=fields).status_code == 403
    result = data(client.patch(endpoint, headers=admin, json=fields))
    assert result["traffic_policy"] == {
        "requests_per_minute": 1,
        "failure_threshold": 2,
        "cooldown_seconds": 120,
    }
    invalid = {"traffic_policy": {"cooldown_seconds": 0}}
    assert client.patch(endpoint, headers=admin, json=invalid).status_code in {400, 422}
    settings = client.app.state.settings
    settings.ai_probe_daily_budget_minor = 500
    settings.ai_probe_daily_limit = 3
    settings.ai_probe_currency = "USD"
    path = f"{ADMIN}/models/{primary}"
    data(
        client.patch(
            path,
            headers=admin,
            json={
                "supplier_rates": {
                    "currency": "USD",
                    "input_minor_per_million": 10,
                    "output_minor_per_million": 20,
                },
                "probe_max_cost_minor": 50,
            },
        )
    )
    assert (
        data(client.post(path + "/probe", headers=admin, json={"capability": "text"}))["status"]
        == "succeeded"
    )
    assert send(wallet, "blocked-manual").status_code == 429
    quote = data(
        client.post(AI + "/quotes", headers=member, json={"content": "ok", "model_id": "auto"})
    )
    assert quote["fallback_used"] and quote["model_id"] == backup
    assert len(upstream[0]) == 1


def test_no_native_fallback_after_vendor_reports_another_model(wallet, upstream):
    setup_routes(wallet, free=True, native=True)
    upstream[2]["reply_model"] = "a-different-model"
    result = events(send(wallet, "substitution", model_id="auto"))
    assert [item["type"] for item in result] == ["status", "error"]
    assert result[-1]["receipt"]["reason"] == "provider_model_mismatch"
    assert result[-1]["receipt"]["debited_units"] == 0
    assert len(upstream[0]) == 1


def test_auto_quote_cannot_be_used_to_replace_a_manual_selection(wallet, upstream):
    client, _, member, _, _, primary, _ = wallet
    setup_routes(wallet)
    manual = data(
        client.post(AI + "/quotes", headers=member, json={"model_id": primary, "content": "ok"})
    )
    denied = send(wallet, "switch-mode", model_id="auto", quote_id=manual["quote_id"])
    assert denied.status_code == 409 and denied.json()["code"] == 40923
    assert not upstream[0] and balance(wallet)["reserved"] == 0


@pytest.mark.parametrize(
    "change", ["replace", "add", "rotate", "model_only", "channel_only", "legacy"]
)
def test_quote_cannot_acquire_a_new_fallback_after_issue(wallet, upstream, monkeypatch, change):
    client, admin, member, _, _, primary, sessions = wallet
    _, target, backup = setup_routes(wallet, failures=0)

    def set_backup(identifier):
        data(
            client.put(
                ADMIN + "/routing",
                headers=admin,
                json={
                    "default_model_id": primary,
                    "fallback_model_id": identifier,
                },
            )
        )

    if change == "add":
        set_backup(None)
    request = {"model_id": "auto", "content": "ok"}
    quote = data(client.post(AI + "/quotes", headers=member, json=request))
    if change == "replace":
        backup = str(uuid4())
        with sessions.begin() as db:
            db.add(
                AIPlatformModel(
                    id=backup,
                    connection_id=target,
                    provider_model_id="changed-model",
                    name="Changed",
                    status="published",
                    access="all",
                    capabilities=["text"],
                    verified_capabilities=["text"],
                )
            )
        set_backup(backup)
    elif change == "add":
        set_backup(backup)
    elif change == "model_only":
        data(client.patch(f"{ADMIN}/models/{backup}", headers=admin, json={"name": "Updated"}))
    elif change == "channel_only":
        data(
            client.patch(
                f"{ADMIN}/connections/{target}",
                headers=admin,
                json={"traffic_policy": {"requests_per_minute": 10}},
            )
        )
    elif change == "legacy":
        with sessions.begin() as db:
            previous = db.get(AIWalletQuote, quote["quote_id"])
            previous.policy = {
                key: value
                for key, value in previous.policy.items()
                if key not in {"backup_model_revision", "backup_connection_revision"}
            }
    else:
        # Same model and channel IDs but credentials have been rotated and reverified.
        data(
            client.patch(
                f"{ADMIN}/connections/{target}", headers=admin, json={"api_key": str(uuid4())}
            )
        )
        with sessions.begin() as db:
            model = db.get(AIPlatformModel, backup)
            model.status, model.verified_capabilities = "published", ["text"]
        set_backup(backup)

    with monkeypatch.context() as patch:
        calls = fail_first_dns(patch)
        result = events(send(wallet, "old-quote", quote_id=quote["quote_id"], **request))[-1]
        assert result["type"] == "error" and result["receipt"]["debited_units"] == 0
        assert len(calls) == 1 and not upstream[0]
        assert balance(wallet)["reserved"] == 0
    refreshed = data(client.post(AI + "/quotes", headers=member, json=request))
    calls = fail_first_dns(monkeypatch)
    receipt = events(send(wallet, "new-quote", quote_id=refreshed["quote_id"], **request))[-1][
        "receipt"
    ]
    assert receipt["model_id"] == backup and receipt["fallback_used"]
    assert len(calls) == 2 and len(upstream[0]) == 1


def test_backup_removal_does_not_invalidate_a_healthy_primary_quote(wallet, upstream):
    client, admin, member, _, _, primary, _ = wallet
    setup_routes(wallet)
    request = {"model_id": "auto", "content": "ok"}
    quote = data(client.post(AI + "/quotes", headers=member, json=request))
    data(
        client.put(
            ADMIN + "/routing",
            headers=admin,
            json={"default_model_id": primary, "fallback_model_id": None},
        )
    )
    result = events(send(wallet, "same-primary", quote_id=quote["quote_id"], **request))[-1]
    assert result["type"] == "done"
    receipt = result["receipt"]
    assert receipt["model_id"] == primary and not receipt["fallback_used"]
    assert receipt["debited_units"] == 13 and len(upstream[0]) == 1


@pytest.mark.parametrize("revoke", ["primary", "backup"])
def test_unsent_retry_checks_both_grants_again(wallet, upstream, monkeypatch, revoke):
    client, admin, _, _, uid, primary, _ = wallet
    _, _, backup = setup_routes(wallet, failures=0)

    lookups = []

    def revoke_during_lookup(host):
        lookups.append(host)
        if revoke == "primary":
            data(
                client.put(
                    f"{ADMIN}/models/{primary}/grants/{uid}", headers=admin, json={"allowed": False}
                )
            )
        else:
            data(
                client.patch(
                    f"{ADMIN}/models/{backup}", headers=admin, json={"access": "restricted"}
                )
            )
        raise ai_providers.socket.gaierror()

    monkeypatch.setattr(ai_providers, "public_addresses", revoke_during_lookup)
    result = events(send(wallet, "revoke-at-connect", model_id="auto"))[-1]
    assert result["type"] == "error" and result["receipt"]["model_id"] == primary
    assert not result["receipt"]["fallback_used"] and not upstream[0] and len(lookups) == 1
    assert balance(wallet)["available"] == 2000 and balance(wallet)["reserved"] == 0


@pytest.mark.parametrize("stage", ["before_connect", "dns", "backup_dns"])
def test_cancel_native_before_http_releases_free_budget(wallet, upstream, monkeypatch, stage):
    import socket

    from app.modules.ai.services import ai_wallet_stream

    *_, sessions = wallet
    setup_routes(wallet, free=True, native=True)
    abort = ai_wallet_stream.StreamAbort()
    monkeypatch.setattr(ai_wallet_stream, "StreamAbort", lambda: abort)
    lookups = []

    def fail_dns(host):
        lookups.append(host)
        if stage == "dns" or len(lookups) == 2:
            abort.cancel()
        raise socket.gaierror

    monkeypatch.setattr(ai_providers, "public_addresses", fail_dns)
    if stage == "before_connect":
        check = abort.check
        calls = []

        def interrupt_before_connect():
            calls.append(1)
            if len(calls) == 2:
                abort.cancel()
            check()

        monkeypatch.setattr(abort, "check", interrupt_before_connect)
    receipt = events(send(wallet, "abort-connect", model_id="auto"))[-1]["receipt"]
    assert receipt["debited_units"] == 0 and not upstream[0]
    assert len(lookups) == {"before_connect": 0, "dns": 1, "backup_dns": 2}[stage]
    with sessions() as db:
        hold = db.get(AIFreeReservation, receipt["run_id"])
        assert hold.state == "released" and hold.actual_tokens == 0
        assert db.get(AIWalletRun, receipt["run_id"]).dispatched_at is None


def test_connection_deadline_is_provably_before_send(monkeypatch):
    import socket
    import ssl
    from types import SimpleNamespace

    ticks = iter([0, 2, 2])
    conn = ai_providers.PinnedHTTPSConnection(
        "vendor.invalid", timeout=1, context=ssl.create_default_context()
    )
    monkeypatch.setattr(ai_providers, "time", SimpleNamespace(monotonic=lambda: next(ticks)))
    monkeypatch.setattr(
        ai_providers, "public_addresses", lambda host: [(socket.AF_INET, ("192.0.2.1", 443))]
    )
    with pytest.raises(ai_providers.BeforeSendError, match="upstream_timeout"):
        conn.connect()
