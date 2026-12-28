"""授权校验后，由另一个进程切换策略。后台数据和附带通知必须一并回滚。"""

import pytest

from app.models import Audit, MarketingCampaign, Message
from app.modules.account.services import workspace
from app.tests.test_group_v1 import headers
from app.tests.test_marketing import create_campaign, member
from app.tests.test_workspace_security import rotate_in_another_process

CASES = {
    "segments": {"code": "support_users", "name": "回访", "rules": {"has_support": True}},
    "appearance": {"name": "合成主题", "config": {"brand_name": "研时"}},
    "help/categories": {"name": "反馈测试", "slug": "feedback-test"},
    "support/shifts/clock-in": {"note": "测试值班"},
    "marketing": {"status": "published"},
}


@pytest.mark.parametrize("path", CASES)
def test_admin_rotation_rolls_back(client, monkeypatch, path):
    admin = headers(client)
    state = client.app.state
    body = CASES[path]
    if path == "marketing":
        member(client, admin, "synthetic@test.invalid")
        campaign = create_campaign(client, admin)
        path = f"marketing/campaigns/{campaign['id']}/status"
    with state.session_factory() as db:
        counts = db.query(Audit).count(), db.query(Message).count()
    original = workspace.verify

    def verified(*args):
        result = original(*args)
        rotate_in_another_process(state)
        return result

    monkeypatch.setattr(workspace, "verify", verified)
    response = client.post("/api/v1/admin/" + path, headers=admin, json=body)
    assert response.status_code == 403
    with state.session_factory() as db:
        assert counts == (db.query(Audit).count(), db.query(Message).count())
        if path.startswith("marketing/"):
            assert db.get(MarketingCampaign, campaign["id"]).status == "draft"


@pytest.mark.parametrize("path", ["wallet/grants", "free-ai/policies/platform/default", "routing"])
def test_ai_rotation_rolls_back(client, monkeypatch, path):
    from datetime import timedelta

    from app.models import Config
    from app.models.ai import AIPlatformAudit, AIPlatformRouting, AIWalletBucket, AIWalletEvent
    from app.time import utcnow

    admin = headers(client)
    state = client.app.state
    state.settings.ai_isolated_wallet_enabled = True
    payload = {
        "wallet/grants": {
            "grant_key": "synthetic-grant",
            "user_id": 1,
            "units": 45,
            "expires_at": (utcnow() + timedelta(days=2)).isoformat() + "Z",
        },
        "free-ai/policies/platform/default": {
            "daily_minor": 900,
            "currency": "CNY",
            "warning_percent": 80,
        },
        "routing": {"default_model_id": None, "fallback_model_id": None},
    }[path]
    original = workspace.verify

    def verified(*args):
        result = original(*args)
        rotate_in_another_process(state)
        return result

    def snapshot():
        with state.session_factory() as db:
            return (
                db.get(Config, "ai_free_limits:platform") is not None,
                db.query(AIPlatformRouting).count(),
                db.query(AIPlatformAudit).count(),
                db.query(AIWalletBucket).count(),
                db.query(AIWalletEvent).count(),
            )

    before = snapshot()
    monkeypatch.setattr(workspace, "verify", verified)
    send = client.post if path == "wallet/grants" else client.put
    response = send("/api/v1/admin/ai/" + path, headers=admin, json=payload)
    assert response.status_code == 403
    assert snapshot() == before


@pytest.mark.parametrize("when", ["before", "during"])
def test_ai_probe_rotation_keeps_only_actual_receipt(client, monkeypatch, when):
    from app.models.ai import AIPlatformAttempt, AIPlatformAudit, AIPlatformModel
    from app.modules.ai.services.ai_providers import Provider
    from app.tests.test_ai_platform_gateway import ADMIN, connection, data, enable_probes

    state = client.app.state
    state.settings.ai_key_enc_secret = "synthetic-ai-configuration-for-probe"
    state.settings.ai_probe_daily_limit = 5
    state.settings.ai_probe_daily_budget_minor = 100
    state.settings.ai_probe_currency = "USD"
    admin = headers(client)
    config = connection(client, admin)
    payload = dict(name="合成模型", connection_id=config["id"], provider_model_id="model-test")
    model = data(client.post(ADMIN + "/models", headers=admin, json=payload))
    enable_probes(client, admin, model["id"], ["text"])
    calls = []
    original = workspace.verify

    def verified(*args):
        result = original(*args)
        if when == "before":
            rotate_in_another_process(state)
        return result

    def upstream(self, name, capability, *, max_output_tokens):
        assert capability == "text" and max_output_tokens == 32
        calls.append(name)
        if when == "during":
            rotate_in_another_process(state)
        return "succeeded", (10, 5, {}), "fixture-receipt", name

    monkeypatch.setattr(workspace, "verify", verified)
    monkeypatch.setattr(Provider, "probe", upstream)
    response = client.post(
        f"{ADMIN}/models/{model['id']}/probe", headers=admin, json={"capability": "text"}
    )
    assert response.status_code == 403
    with state.session_factory() as db:
        assert not db.get(AIPlatformModel, model["id"]).verified_capabilities
        assert db.query(AIPlatformAudit).filter_by(action="model.verification").count() == 0
        if when == "before":
            assert not calls and not db.query(AIPlatformAttempt).count()
        else:
            assert calls == ["model-test"]
            attempt = db.query(AIPlatformAttempt).one()
            assert attempt.status == "superseded"
            assert attempt.provider_request_id == "fixture-receipt"
            assert (attempt.input_tokens, attempt.output_tokens) == (10, 5)
            assert attempt.estimated_cost_minor == 2
