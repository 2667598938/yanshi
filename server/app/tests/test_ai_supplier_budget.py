"""Wallet supplier spend is independently reserved and reconciled, never user credits."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import select
from test_ai_gateway_failover import fail_first_dns, setup_routes
from test_ai_isolated_wallet import (
    balance,
    enable_free_ai,
    events,
    grant,
    send,
    wallet,
    wallet_database,
)
from test_ai_platform_gateway import ADMIN, AI, data, upstream
from test_ai_wallet_statements import configure, report, statement

from app.errors import ApiError
from app.models import User
from app.models.ai import AIPlatformAudit, AIPlatformConnection, AIPlatformModel, AIWalletRun
from app.modules.ai.schemas.ai import AIPlatformChatInput
from app.modules.ai.services import ai_supplier_budget, ai_usage, ai_wallet
from app.time import utcnow

PATH = ADMIN + "/supplier-budgets"


def save(wallet, scope, target, *, daily=8, ceiling=4, **fields):
    policy = {"currency": "USD", "daily_minor": daily, "warning_percent": 80, **fields}
    if scope == "models":
        policy["max_request_minor"] = ceiling
    return wallet[0].put(f"{PATH}/policies/{scope}/{target}", headers=wallet[1], json=policy)


def budgets(wallet, *, daily=8, ceiling=4, fund=True):
    if fund:
        channel = configure(wallet, rates=False)
    else:
        with wallet[6]() as db:
            channel = db.get(AIPlatformModel, wallet[5]).connection_id
    for scope, target in (("platform", "default"), ("providers", channel), ("models", wallet[5])):
        data(save(wallet, scope, target, daily=daily, ceiling=ceiling))
    return channel


def usage(wallet, scope="platform", target="default"):
    return data(wallet[0].get(f"{PATH}/usage/{scope}/{target}", headers=wallet[1]))


def test_independent_hold_zero_bill_and_replay_keep_original_user_debit(wallet, upstream):
    channel = budgets(wallet, daily=4)
    upstream[2]["request_id"] = "budget-one"
    receipt = events(send(wallet, "one"))[-1]["receipt"]
    assert receipt["debited_units"] == 13 and "supplier_budget" not in receipt
    before = balance(wallet)
    assert usage(wallet)["held_minor"] == 4
    assert send(wallet, "blocked").status_code == 429 and len(upstream[0]) == 1
    assert events(send(wallet, "one"))[-1]["receipt"] == receipt
    bill = data(statement(wallet, channel, "budget-one", amount=0))
    assert bill["status"] == "matched_no_estimate" and bill["wallet_run_id"] == receipt["run_id"]
    assert usage(wallet)["held_minor"] == 0 and usage(wallet)["matched_statement_minor"] == 0
    view = report(wallet, receipt["run_id"])
    assert (
        view["supplier_currency"] == "USD"
        and view["supplier_budget"]["state"] == "awaiting_statement"
    )
    assert balance(wallet) == before
    assert events(send(wallet, "next"))[-1]["receipt"]["debited_units"] == 13


@pytest.mark.parametrize("scope", ["platform", "providers", "models"])
def test_each_scope_can_stop_new_spend_without_upstream_or_extra_user_debit(
    wallet, upstream, scope
):
    channel = budgets(wallet)
    target = {"platform": "default", "providers": channel, "models": wallet[5]}[scope]
    data(save(wallet, scope, target, daily=3))
    before = balance(wallet)
    response = send(wallet, "blocked")
    assert response.status_code == 429 and response.json()["code"] == 42928
    assert balance(wallet) == before and not upstream[0]


def test_partial_policies_and_currency_disagreement_fail_closed_and_are_admin_only(
    wallet, upstream
):
    channel = configure(wallet, rates=False)
    client, admin, member, *_ = wallet
    assert client.get(f"{PATH}/policies/platform/default", headers=member).status_code == 403
    assert (
        client.put(f"{PATH}/policies/platform/default", headers=member, json={}).status_code == 403
    )
    data(save(wallet, "platform", "default"))
    assert send(wallet, "missing").status_code == 409
    data(save(wallet, "providers", channel))
    data(save(wallet, "models", wallet[5], currency="EUR"))
    assert send(wallet, "currency").status_code == 409
    assert not upstream[0]
    assert data(client.get(ADMIN + "/overview", headers=admin))["wallet_configuration"][
        "supplier_limits_configured"
    ]


@pytest.mark.parametrize("change", ["paused", "daily", "ceiling", "day", "new_policy"])
def test_queue_rechecks_policy_and_day_then_releases_both_reservations(wallet, upstream, change):
    channel = configure(wallet, rates=False) if change == "new_policy" else budgets(wallet)
    _, _, _, _, uid, model_id, sessions = wallet
    with sessions() as db:
        db.info["settings"] = wallet[0].app.state.settings
        user = db.get(User, uid)
        run, _, _ = ai_wallet.begin_run(
            db, user, AIPlatformChatInput(model_id=model_id, content="ok"), "queued"
        )
        run_id = run.id
    if change == "paused":
        data(save(wallet, "providers", channel, paused=True))
    elif change == "daily":
        data(save(wallet, "platform", "default", daily=3))
    elif change == "ceiling":
        data(save(wallet, "models", model_id, ceiling=3))
    elif change == "new_policy":
        data(save(wallet, "platform", "default"))
    else:
        with sessions.begin() as db:
            stored = db.get(AIWalletRun, run_id)
            snapshot = stored.policy["supplier_budget"]
            stored.policy = {
                **stored.policy,
                "supplier_budget": {
                    **snapshot,
                    "day": (utcnow() - timedelta(days=1)).date().isoformat(),
                },
            }
    with sessions() as db:
        assert ai_wallet.claim_dispatch(db, uid, run_id) is None
    with sessions() as db:
        result = ai_wallet.finish(db, uid, run_id, reason="interrupted")
        assert result.debited == 0
        if change != "new_policy":
            assert result.policy["supplier_budget"]["state"] == "released"
    assert balance(wallet)["available"] == 2000 and not upstream[0]


def test_sent_unknown_cost_is_held(wallet, upstream):
    budgets(wallet, daily=4)
    upstream[2].update(http_failure=(503, "unavailable"), request_id="unknown-cost")
    receipt = events(send(wallet, "failed"))[-1]["receipt"]
    assert receipt["debited_units"] == 0 and usage(wallet)["held_minor"] == 4
    assert send(wallet, "cannot-repeat").status_code == 429
    assert balance(wallet)["available"] == 2000


def test_unprotected_today_run_requires_bill_before_enabling_new_spend(wallet, upstream):
    channel = configure(wallet, rates=False)
    upstream[2]["request_id"] = "legacy-uncovered"
    receipt = events(send(wallet, "legacy"))[-1]["receipt"]
    for scope, target in (("platform", "default"), ("providers", channel), ("models", wallet[5])):
        data(save(wallet, scope, target))
    assert send(wallet, "not-zero").status_code == 409
    # Unpriced historical requests have no currency snapshot and cannot be fabricated into a bill.
    assert data(statement(wallet, channel, "legacy-uncovered"))["status"] == "currency_unverified"
    assert report(wallet, receipt["run_id"])["supplier_cost_minor"] is None
    assert usage(wallet)["unverified_requests"] == 1


def test_fallback_transfers_only_one_supplier_hold(wallet, upstream, monkeypatch):
    source, target, backup = setup_routes(wallet)
    channel = budgets(wallet, daily=4, fund=False)
    assert source == channel
    with wallet[6].begin() as db:
        db.get(AIPlatformModel, backup).supplier_rates = None
    data(save(wallet, "providers", target, daily=4))
    data(save(wallet, "models", backup, daily=4))
    fail_first_dns(monkeypatch)
    receipt = events(send(wallet, "fallback", model_id="auto"))[-1]["receipt"]
    assert receipt["model_id"] == backup and receipt["fallback_used"]
    assert report(wallet, receipt["run_id"])["requested_model"] == "backup-model"
    assert usage(wallet, "providers", source)["held_minor"] == 0
    assert usage(wallet, "providers", target)["held_minor"] == 4
    assert usage(wallet)["requests"] == 1 and len(upstream[0]) == 1


def test_late_overrun_bill_stops_today_but_replay_does_not_extend_it(wallet, upstream):
    channel = budgets(wallet)
    upstream[2]["request_id"] = "late-overrun"
    receipt = events(send(wallet, "old"))[-1]["receipt"]
    with wallet[6].begin() as db:
        run = db.get(AIWalletRun, receipt["run_id"])
        run.policy = {
            **run.policy,
            "supplier_budget": {
                **run.policy["supplier_budget"],
                "day": (utcnow() - timedelta(days=1)).date().isoformat(),
            },
        }
    assert usage(wallet)["held_minor"] == 0
    before = balance(wallet)
    data(statement(wallet, channel, "late-overrun", amount=5))
    assert usage(wallet)["statement_exceeded"]
    assert send(wallet, "overrun").status_code == 429
    assert balance(wallet) == before
    with wallet[6].begin() as db:
        audit = db.scalar(
            select(AIPlatformAudit).where(AIPlatformAudit.action == "supplier.statement")
        )
        audit.created_at -= timedelta(days=1)
    data(statement(wallet, channel, "late-overrun", amount=5))
    assert not usage(wallet)["statement_exceeded"]
    assert events(send(wallet, "new-day"))[-1]["receipt"]["debited_units"] == 13


def test_free_mode_does_not_consume_wallet_supplier_limits(wallet, upstream):
    budgets(wallet, daily=0)
    enable_free_ai(wallet)
    receipt = events(send(wallet, "free"))[-1]["receipt"]
    assert receipt["debited_units"] == 0
    assert usage(wallet)["requests"] == 0


@pytest.mark.parametrize("failure", ["limit", "currency"])
def test_rejected_fallback_rolls_back_the_cost_transfer_and_releases_user_hold(
    wallet, upstream, monkeypatch, failure
):
    source, target, backup = setup_routes(wallet)
    budgets(wallet, daily=4, fund=False)
    with wallet[6].begin() as db:
        db.get(AIPlatformModel, backup).supplier_rates = None
    data(
        save(
            wallet,
            "providers",
            target,
            daily=3 if failure == "limit" else 4,
            currency="EUR" if failure == "currency" else "USD",
        )
    )
    data(save(wallet, "models", backup, daily=4))
    fail_first_dns(monkeypatch)
    receipt = events(send(wallet, "backup-denied", model_id="auto"))[-1]["receipt"]
    assert receipt["debited_units"] == 0 and not receipt["fallback_used"]
    snapshot = report(wallet, receipt["run_id"])["supplier_budget"]
    assert snapshot["connection_id"] == source and snapshot["state"] == "released"
    assert usage(wallet)["held_minor"] == 0 and balance(wallet)["available"] == 2000
    assert not upstream[0]


def test_known_flat_supplier_rates_must_fit_the_reserved_ceiling(wallet, upstream):
    budgets(wallet)
    with wallet[6].begin() as db:
        db.get(AIPlatformModel, wallet[5]).supplier_rates = {
            "currency": "USD",
            "input_minor_per_million": 100000,
            "output_minor_per_million": 200000,
        }
    assert send(wallet, "ceiling-too-small").status_code == 409
    assert balance(wallet)["available"] == 2000 and not upstream[0]


def test_two_users_compete_for_one_global_hold_without_overspending(wallet, upstream):
    budgets(wallet, daily=4)
    _, _, _, _, uid, model_id, sessions = wallet
    with sessions() as db:
        other = db.scalar(select(User).where(User.email == "wallet-other@example.com"))
        admin = db.scalar(select(User).where(User.role == "admin"))
        other_id = other.id
        db.get(AIPlatformModel, model_id).access = "all"
        db.commit()
        ai_wallet.grant(db, other_id, admin.id, "fund-other", 2000, utcnow() + timedelta(hours=1))
    barrier = Barrier(2, timeout=10)

    def reserve(user_id):
        with sessions() as db:
            db.info["settings"] = wallet[0].app.state.settings
            user = db.get(User, user_id)
            barrier.wait()
            try:
                run, _, _ = ai_wallet.begin_run(
                    db, user, AIPlatformChatInput(model_id=model_id, content="ok"), "competing"
                )
                return run.id
            except ApiError as error:
                db.rollback()
                assert error.code == 42928
                return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(reserve, (uid, other_id)))
    assert sum(result is not None for result in results) == 1
    assert usage(wallet)["held_minor"] == 4 and usage(wallet)["requests"] == 1
    assert not upstream[0]


def test_confirmed_unsent_failure_releases_cost_hold_and_user_units(wallet, upstream, monkeypatch):
    from app.modules.ai.services import ai_providers

    budgets(wallet, daily=4)
    monkeypatch.setattr(
        ai_providers,
        "public_addresses",
        lambda _: (_ for _ in ()).throw(ai_providers.socket.gaierror()),
    )
    receipt = events(send(wallet, "never-sent"))[-1]["receipt"]
    assert receipt["debited_units"] == 0 and receipt["reason"] == "provider_unavailable"
    assert usage(wallet)["held_minor"] == 0 and balance(wallet)["available"] == 2000
    assert report(wallet, receipt["run_id"])["supplier_budget"]["state"] == "released"
    assert not upstream[0]


def test_readiness_distinguishes_draft_and_zero_prices_and_hides_retired_models(wallet, upstream):
    channel = budgets(wallet)
    client, admin, member, _, _, model_id, sessions = wallet

    def configuration():
        return data(client.get(ADMIN + "/overview", headers=admin))["wallet_configuration"]

    first = configuration()
    assert first["published_text_models"] == 1
    assert set(first["models_with_gaps"][0]["issues"]) == {
        "fixed_credit_fallback",
        "supplier_rates_missing",
    }
    quote_body = {"model_id": model_id, "content": "ok"}
    before = data(client.post(AI + "/quotes", headers=member, json=quote_body))["maximum_units"]
    path = f"{ADMIN}/models/{model_id}/user-credit-pricing"
    draft = data(
        client.put(
            path + "/draft",
            headers=admin,
            json={"input_units_per_million": 0, "output_units_per_million": 0, "max_output": 64},
        )
    )
    assert "fixed_credit_fallback" in configuration()["models_with_gaps"][0]["issues"]
    assert (
        data(client.post(AI + "/quotes", headers=member, json=quote_body))["maximum_units"]
        == before
    )
    data(client.post(path + "/publish", headers=admin, json={"version": draft["draft"]["version"]}))
    with sessions.begin() as db:
        db.get(AIPlatformModel, model_id).supplier_rates = {
            "currency": "USD",
            "input_minor_per_million": 0,
            "output_minor_per_million": 0,
        }
    assert configuration()["models_with_gaps"] == []
    for state in ("draft", "disabled", "deleted"):
        with sessions.begin() as db:
            db.get(AIPlatformModel, model_id).status = "draft" if state == "draft" else "published"
            connection = db.get(AIPlatformConnection, channel)
            connection.enabled = state != "disabled"
            connection.deleted_at = utcnow() if state == "deleted" else None
        assert configuration()["published_text_models"] == 0
    assert not upstream[0]


@pytest.mark.parametrize("reference", [None, "test-vendor-reference"])
def test_unconfirmed_model_and_statement_do_not_authorize_each_other(wallet, upstream, reference):
    channel = budgets(wallet, daily=4)
    requested = "deepseek-v4.1-flash"
    returned = "deepseek-v4-1-flash-1017"
    with wallet[6].begin() as db:
        db.get(AIPlatformModel, wallet[5]).provider_model_id = requested
    upstream[2].update(reply_model=returned, request_id=reference or "")
    before = balance(wallet)
    receipt = events(send(wallet, "identity"))[-1]["receipt"]
    assert receipt["reason"] == "provider_model_mismatch" and receipt["debited_units"] == 0
    assert "requested_model" not in receipt and "supplier_statement_status" not in receipt
    run = receipt["run_id"]
    view = report(wallet, run)
    assert view["requested_model"] == requested and view["served_model"] == returned
    assert view["provider_request_id"] == reference
    assert view["model_matches"] is False and view["provider_usage_quality"] == "unknown"
    assert view["supplier_statement_status"] is None and view["supplier_cost_minor"] is None
    assert usage(wallet)["held_minor"] == 4
    assert send(wallet, "blocked").status_code == 429
    # A later catalog revision must not rewrite an earlier request.
    with wallet[6].begin() as db:
        db.get(AIPlatformModel, wallet[5]).provider_model_id = returned
    entry = data(statement(wallet, channel, reference or "unrelated", amount=0))
    view = report(wallet, run)
    assert view["requested_model"] == requested and view["model_matches"] is False
    if reference:
        assert entry["status"] == view["supplier_statement_status"] == "matched_no_estimate"
        assert view["supplier_cost_minor"] == 0 and usage(wallet)["held_minor"] == 0
    else:
        assert entry["status"] == "unmatched" and view["supplier_cost_minor"] is None
        assert usage(wallet)["held_minor"] == 4
    assert balance(wallet) == before
    assert events(send(wallet, "identity"))[-1]["receipt"] == receipt
    assert len(upstream[0]) == 1


def test_legacy_model_snapshot_is_unknown_not_backfilled(wallet, upstream):
    budgets(wallet)
    upstream[2].update(reply_model="fixture-chat-20260101")
    run = events(send(wallet, "old-request"))[-1]["receipt"]["run_id"]
    assert report(wallet, run)["model_matches"] is True
    with wallet[6].begin() as db:
        record = db.get(AIWalletRun, run)
        record.policy = {k: v for k, v in record.policy.items() if k != "provider_model_id"}
    old = report(wallet, run)
    assert old["requested_model"] is None and old["model_matches"] is None


def test_oversized_response_cannot_look_like_exact_model_in_reconciliation(wallet, upstream):
    budgets(wallet)
    requested = "a" * 200
    with wallet[6].begin() as db:
        db.get(AIPlatformModel, wallet[5]).provider_model_id = requested
    upstream[2].update(reply_model=requested + "-other")
    receipt = events(send(wallet, "long-identity"))[-1]["receipt"]
    assert receipt["reason"] == "provider_model_mismatch" and receipt["debited_units"] == 0
    view = report(wallet, receipt["run_id"])
    assert view["model_matches"] is False and view["served_model"] is None
    assert (
        wallet[0]
        .get(f"{ADMIN}/wallet/reconciliation/runs/{receipt['run_id']}", headers=wallet[2])
        .status_code
        == 403
    )


def test_nonempty_answer_without_output_usage_cannot_settle(wallet, upstream):
    channel = budgets(wallet)
    upstream[2].update(completion_tokens=0, request_id="zero-usage")
    before = balance(wallet)
    result = events(send(wallet, "zero-usage"))[-1]["receipt"]
    assert result["reason"] == "usage_unverified" and result["debited_units"] == 0
    run = result["run_id"]
    view = report(wallet, run)
    assert view["provider_usage_quality"] == "unknown" and view["supplier_cost_minor"] is None
    assert usage(wallet)["held_minor"] == 4
    assert (
        data(statement(wallet, channel, "zero-usage", amount=0))["status"] == "matched_no_estimate"
    )
    assert usage(wallet)["held_minor"] == 0 and balance(wallet) == before


def test_free_empty_usage_keeps_token_hold_after_dispatch(wallet, upstream):
    from app.models.ai import AIFreeReservation

    enable_free_ai(wallet, token_limit=2000, budget_minor=20)
    upstream[2].update(completion_tokens=0)
    receipt = events(send(wallet, "free-zero"))[-1]["receipt"]
    assert receipt["reason"] == "usage_unverified" and receipt["debited_units"] == 0
    with wallet[6]() as db:
        reservation = db.get(AIFreeReservation, receipt["run_id"])
        assert reservation.actual_tokens is None and reservation.state == "awaiting_statement"


@pytest.mark.parametrize("dispatched", [False, True])
def test_cancel_at_gift_expiry_keeps_supplier_accounting_independent(
    wallet, upstream, monkeypatch, dispatched
):
    client, _, _, _, uid, model_id, sessions = wallet
    channel = budgets(wallet, daily=4, fund=False)
    deadline = utcnow() + timedelta(seconds=20)
    grant(wallet, 500, expires_at=deadline.isoformat() + "Z")
    body = AIPlatformChatInput(model_id=model_id, content="ok")
    key = "expiry-cancel"
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(db, db.get(User, uid), body, key)
        if dispatched:
            assert ai_wallet.claim_dispatch(db, uid, run.id) is not None
        assert run.expires_at > deadline
    assert usage(wallet)["held_minor"] == 4
    monkeypatch.setattr(ai_wallet, "utcnow", lambda: deadline)
    with sessions() as db:
        canceled = ai_wallet.finish(db, uid, run.id, reason="canceled")
        assert canceled.state == "canceled" and canceled.debited == 0
    ai_wallet.sweep_expired(sessions)
    assert usage(wallet)["held_minor"] == (4 if dispatched else 0)
    if dispatched:
        # A supplier reference and invoice can arrive after the user's cancellation.
        ai_usage.record_provider_reference(sessions, run.id, "late-after-expiry")
        bill = data(statement(wallet, channel, "late-after-expiry", amount=2))
        assert bill["wallet_run_id"] == run.id
        assert data(statement(wallet, channel, "late-after-expiry", amount=2)) == bill
    with sessions() as db:
        ai_wallet.finish(db, uid, run.id, result=("late", 5, 8, False, None))
        db.info["settings"] = client.app.state.settings
        replay, provider, _ = ai_wallet.begin_run(db, db.get(User, uid), body, key)
        assert replay.id == run.id and replay.state == "canceled" and provider is None
    view = report(wallet, run.id)
    assert view["consistent"] and view["ledger_expired_units"] == run.quoted_max
    assert view["ledger_released_units"] == view["ledger_debited_units"] == 0
    account = balance(wallet)
    assert account["available"] == account["reserved"] == 0
    cost = usage(wallet)
    assert cost["held_minor"] == 0
    assert cost["matched_statement_minor"] == (2 if dispatched else None)
    assert cost["booked_minor"] == (2 if dispatched else 0)
    assert cost["requests"] == int(dispatched)
    assert not upstream[0]


@pytest.mark.parametrize("outcome", ["primary_unsent", "backup_unsent", "backup_pending"])
def test_midnight_cancel_has_one_final_channel_and_no_credit_revival(
    wallet, upstream, monkeypatch, outcome
):
    from app.models import ai
    from app.models.ai import AIWalletBucket, AIWalletEvent
    from app.modules.ai.routes import ai_admin
    from app.modules.ai.services import ai_providers

    _, _, _, _, uid, _, sessions = wallet
    source, target, backup = setup_routes(wallet)
    budgets(wallet, fund=False)
    data(save(wallet, "providers", target))
    data(save(wallet, "models", backup))
    before = utcnow().replace(hour=23, minute=59, second=50, microsecond=0) + timedelta(days=1)
    midnight = before + timedelta(seconds=10)
    now = before
    with sessions.begin() as db:
        db.get(AIPlatformModel, backup).supplier_rates = None
        db.scalar(select(AIWalletBucket).where(AIWalletBucket.user_id == uid)).expires_at = midnight
    for module in (ai_wallet, ai, ai_admin):
        monkeypatch.setattr(module, "utcnow", lambda: now)
    lookups = []
    original = ai_providers.public_addresses

    def resolve(host):
        nonlocal now
        lookups.append(host)
        if len(lookups) == 1 and outcome != "primary_unsent":
            raise ai_providers.socket.gaierror()
        with sessions() as db:
            run = db.scalar(select(AIWalletRun).where(AIWalletRun.user_id == uid))
            assert run.policy["supplier_budget"]["connection_id"] == (
                source if outcome == "primary_unsent" else target
            )
            now = midnight
            assert ai_wallet.finish(db, uid, run.id, reason="canceled").state == "canceled"
        if outcome != "backup_pending":
            raise ai_providers.socket.gaierror()
        return original(host)

    monkeypatch.setattr(ai_providers, "public_addresses", resolve)
    upstream[2].update(request_id="midnight-id", reply_model="backup-model")
    key = "switch-midnight"
    receipt = events(send(wallet, key, model_id="auto"))[-1]["receipt"]
    assert receipt["state"] == "canceled" and receipt["debited_units"] == 0
    run_id = receipt["run_id"]
    ai_wallet.sweep_expired(sessions)
    view = report(wallet, run_id)
    assert view["consistent"] and view["ledger_expired_units"] == receipt["quote_units"]
    assert view["ledger_released_units"] == view["ledger_outstanding_units"] == 0
    assert usage(wallet)["booked_minor"] == 0

    def old_cost(channel):
        with sessions() as db:
            return ai_supplier_budget.totals(db, before, "USD", scoped=True, connection_id=channel)

    assert old_cost(source).total == 0
    with sessions() as db:
        count = db.query(AIWalletEvent).count()
    if outcome == "backup_pending":
        assert old_cost(target).held == 4 and old_cost(target).awaiting == 1
        assert not data(statement(wallet, source, "midnight-id", amount=5))["wallet_run_id"]
        assert old_cost(target).held == 4
        bill = data(statement(wallet, target, "midnight-id", amount=5))
        assert bill["wallet_run_id"] == run_id
        assert old_cost(target).actual == 5 and usage(wallet)["statement_exceeded"]
        now += timedelta(days=1)
        assert data(statement(wallet, target, "midnight-id", amount=5)) == bill
        assert not usage(wallet)["statement_exceeded"] and old_cost(target).actual == 5
    else:
        assert view["supplier_budget"]["state"] == "released"
        assert old_cost(target).total == 0
    assert old_cost(target).held == 0
    assert events(send(wallet, key, model_id="auto"))[-1]["receipt"] == receipt
    assert balance(wallet)["available"] == balance(wallet)["reserved"] == 0
    assert len(lookups) == (1 if outcome == "primary_unsent" else 2)
    assert len(upstream[0]) == int(outcome == "backup_pending")
    with sessions() as db:
        assert db.query(AIWalletEvent).count() == count
        assert ai_wallet.reconcile_buckets(db, uid, 0, 10)["items"][0]["consistent"]
