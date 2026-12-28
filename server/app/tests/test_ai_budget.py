import pytest

from app.errors import ApiError
from app.modules.ai.services import ai_usage
from app.tests.test_ai import authorize_test_model, fake_ark, friend


def test_legacy_daily_counter_still_limits_attempts_and_records_failures(client, friend):
    uid = client.get("/api/v1/auth/me", headers=friend).json()["data"]["id"]
    with client.app.state.session_factory() as db:
        day = ai_usage.reserve(db, uid, 2)
        ai_usage.finish(db, uid, day, {"prompt_tokens": 9, "completion_tokens": 1})
        assert ai_usage.reserve(db, uid, 2) == day
        ai_usage.finish(db, uid, day)
        with pytest.raises(ApiError) as error:
            ai_usage.reserve(db, uid, 2)
        assert error.value.status == 429
        usage = ai_usage.summary(db, uid, 2)
        assert (usage["requests"], usage["succeeded"], usage["failed"], usage["remaining"]) == (
            2,
            1,
            1,
            0,
        )


def test_context_turns_zero_and_learning_records_off(client, friend, fake_ark, monkeypatch):
    reservations = authorize_test_model(monkeypatch)
    assert (
        client.put("/api/v1/ai/preferences", headers=friend, json={"context_turns": 0}).status_code
        == 200
    )
    cid = client.post("/api/v1/ai/conversations", headers=friend, json={}).json()["data"]["id"]
    for text in ("first", "second"):
        assert (
            client.post(
                "/api/v1/ai/chat", headers=friend, json={"conversation_id": cid, "content": text}
            ).status_code
            == 200
        )
    assert len(fake_ark["messages"]) == 2
    assert [item[0] for item in reservations.values()] == ["succeeded", "succeeded"]
    assert (
        client.put("/api/v1/ai/preferences", headers=friend, json={"context_turns": 51}).status_code
        == 400
    )


def test_failed_provider_result_is_sent_to_metering_boundary(client, friend, monkeypatch):
    reservations = authorize_test_model(monkeypatch)

    async def fail(*args):
        raise ApiError(502, 50201, "synthetic unavailable response")

    monkeypatch.setattr("app.modules.ai.services.ai.call_openai", fail)
    response = client.post("/api/v1/ai/chat", headers=friend, json={"content": "question"})
    assert response.status_code == 502
    assert list(reservations.values()) == [("failed", {})]


def test_platform_denial_does_not_increment_legacy_budget(client, friend):
    response = client.post("/api/v1/ai/chat", headers=friend, json={"content": "question"})
    assert (response.status_code, response.json()["code"]) == (409, 40920)
    assert client.get("/api/v1/ai/usage", headers=friend).json()["data"]["requests"] == 0
