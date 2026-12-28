import json

import pytest

from app.models import AIMessage, UserAIKey
from app.modules.ai.services.ai_key import encrypt, mask
from app.tests.conftest import login


@pytest.fixture
def history_owner(client):
    admin = login(client, "admin@test.com", "Admin2028")
    email = "history-owner@example.com"
    response = client.post(
        "/api/v1/admin/members",
        headers={"Authorization": f"Bearer {admin['access_token']}"},
        json={
            "email": email,
            "nickname": "历史记录所有者",
            "password": "Fixture2028",
        },
    )
    assert response.status_code == 200, response.text
    session = login(client, email, "Fixture2028")
    return {"Authorization": f"Bearer {session['access_token']}"}


def historical_reply(client, headers, content, *, scene="plan", trace=None):
    response = client.post("/api/v1/ai/conversations", headers=headers, json={"scene": scene})
    assert response.status_code == 200, response.text
    cid = response.json()["data"]["id"]
    with client.app.state.session_factory() as db:
        reply = AIMessage(
            conversation_id=cid,
            role="assistant",
            content=content,
            tool_trace=json.dumps(trace or {}),
        )
        db.add(reply)
        db.flush()
        mid = reply.id
        db.commit()
    return cid, mid


def historical_key(client, user_id, key):
    state = client.app.state
    secret = state.settings.ai_key_enc_secret or state.secret
    with state.session_factory() as db:
        db.add(
            UserAIKey(
                user_id=user_id,
                provider="deepseek",
                model="deepseek-chat",
                base_url="https://api.deepseek.com/v1",
                key_cipher=encrypt(secret, key, str(user_id)),
                key_mask=mask(key),
            )
        )
        db.commit()
