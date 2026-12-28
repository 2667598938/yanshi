"""Admin probes share one admission time across traffic, reservation and reporting."""

from datetime import UTC, timedelta

import pytest
from test_ai_isolated_wallet import wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, enable_probes, upstream

from app.models.ai import AIPlatformAttempt, AIPlatformConnection, AIPlatformModel
from app.modules.ai.services import ai_capability_probe, ai_probe_budget, ai_usage
from app.time import utcnow


def configure_probe(wallet):
    client, admin, _, _, _, model_id, sessions = wallet
    settings = client.app.state.settings
    settings.ai_probe_daily_limit = 1
    settings.ai_probe_daily_budget_minor = 10
    settings.ai_probe_currency = "USD"
    enable_probes(client, admin, model_id, ["text"])
    with sessions.begin() as db:
        channel = db.get(AIPlatformModel, model_id).connection_id
        db.get(AIPlatformConnection, channel).traffic_policy = {
            "requests_per_minute": 2,
            "failure_threshold": 0,
            "cooldown_seconds": 60,
        }
    return channel, f"{ADMIN}/models/{model_id}/probe"


def test_traffic_slot_budget_and_probe_use_one_instant(wallet, upstream, monkeypatch):
    client, admin, _, _, _, _, sessions = wallet
    channel, path = configure_probe(wallet)
    settings = client.app.state.settings
    midnight = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    before = midnight - timedelta(microseconds=1)
    clock = [before]
    monkeypatch.setattr(ai_capability_probe, "utcnow", lambda: clock[0])
    original = ai_probe_budget.daily_budget
    budget_times = []

    def cross_midnight(db, settings, now):
        budget_times.append(now)
        clock[0] = midnight
        return original(db, settings, now)

    monkeypatch.setattr(ai_probe_budget, "daily_budget", cross_midnight)
    first = data(client.post(path, headers=admin, json={"capability": "text"}))
    assert first["status"] == "succeeded"
    with sessions() as db:
        created = db.get(AIPlatformAttempt, first["id"]).created_at
        traffic = db.get(AIPlatformConnection, channel).traffic_state
        assert traffic["minute"] == int(before.replace(tzinfo=UTC).timestamp()) // 60
        assert budget_times == [before] and created == before
        assert original(db, settings, before)["reserved_minor"] == 10
        assert original(db, settings, midnight)["attempts"] == 0
        assert ai_usage.platform_probe_metrics(db, before)["requests"] == 1
        assert ai_usage.platform_probe_metrics(db, midnight)["requests"] == 0
    second = data(client.post(path, headers=admin, json={"capability": "text"}))
    assert second["status"] == "succeeded"
    blocked = client.post(path, headers=admin, json={"capability": "text"})
    assert blocked.status_code == 429 and blocked.json()["code"] == 42921
    assert len(upstream[0]) == 2


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_budget_and_metrics_share_utc_day_boundaries(wallet, upstream, offset):
    channel, _ = configure_probe(wallet)
    settings = wallet[0].app.state.settings
    start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    at = start + timedelta(days=offset)
    with wallet[6].begin() as db:
        db.add(
            AIPlatformAttempt(
                actor_id=1,
                connection_id=channel,
                model_id=wallet[5],
                capability="text",
                created_at=at,
                status="succeeded",
                estimated_cost_minor=11,
                reserved_cost_minor=10,
                reserved_currency="USD" if offset == 0 else "EUR",
            )
        )
        db.flush()
        budget = ai_probe_budget.daily_budget(db, settings, start)
        metrics = ai_usage.platform_probe_metrics(db, start)
        assert budget["attempts"] == metrics["requests"] == int(offset == 0)
        assert budget["reserved_minor"] == (10 if offset == 0 else 0)
        assert budget["estimate_exceeded"] is (offset == 0)
    assert not upstream[0]
