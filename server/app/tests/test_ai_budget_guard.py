"""Reserve and claim in separate transactions; synthetic provider never receives a request."""

import pytest
from test_ai_isolated_wallet import enable_free_ai, wallet, wallet_database
from test_ai_platform_gateway import ADMIN, data, upstream

from app.models import User
from app.schemas.ai import AIPlatformChatInput
from app.services import ai_wallet


@pytest.mark.parametrize(
    "change", [{"currency": "CNY"}, {"max_request_minor": 6}, {"max_request_minor": None}]
)
def test_pending_reservation_cannot_authorize_changed_cost_envelope(wallet, upstream, change):
    client, admin, _, _, uid, model, sessions = wallet
    _, budget = enable_free_ai(wallet)
    with sessions() as db:
        db.info["settings"] = client.app.state.settings
        run, _, _ = ai_wallet.begin_run(
            db,
            db.get(User, uid),
            AIPlatformChatInput(model_id=model, content="neutral"),
            "before-edit",
        )
        rid = run.id
    data(
        client.put(
            f"{ADMIN}/free-ai/policies/models/{model}",
            headers=admin,
            json={**budget, "max_request_minor": 4, **change},
        )
    )
    with sessions() as db:
        assert ai_wallet.claim_dispatch(db, uid, rid) is None
        assert ai_wallet.finish(db, uid, rid, reason="interrupted").debited == 0
    usage = data(client.get(ADMIN + "/free-ai/usage/platform/default", headers=admin))
    assert usage["held_minor"] == 0 and usage["held_tokens"] == 0
    assert upstream[0] == []
