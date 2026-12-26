import time
import uuid

import pytest

from app.tests.test_sync import headers, send


def write(client, headers, kind, value, revision=0):
    rid = "learning-settings" if kind == "preferences" else "profile"
    record = {"id": rid, "key": rid, "type": kind, "value": value}
    return send(
        client,
        headers,
        uuid.uuid4().hex,
        [{"id": rid, "expectedRevision": revision, "record": record}],
    )


def test_profile_sync_updates_only_editable_fields_and_is_versioned(client):
    h = headers(client)
    result = write(client, h, "profile", {"nickname": "同步昵称", "privacy_mode": True})
    assert result.status_code == 200, result.text
    user = client.get("/api/v1/auth/me", headers=h)
    assert user.json()["data"]["nickname"] == "同步昵称"
    assert user.json()["data"]["privacy_mode"] is False  # 隐私只能由在线账号接口修改
    assert write(client, h, "profile", {"nickname": "旧版本"}).status_code == 409


@pytest.mark.parametrize(
    "kind,value",
    [
        ("profile", {"role": "admin"}),
        ("profile", {"vip_until": "2099-01-01"}),
        ("preferences", {"longBreakEvery": 9}),
        ("preferences", {"focusMin": 4}),
        ("preferences", {"planningBudgetMin": -1}),
        ("preferences", {"planningBudgetMin": 1441}),
        ("preferences", {"planningBudgetMin": 15.5}),
        ("preferences", {"planningBudgetMin": True}),
        ("preferences", {"apiKey": "secret"}),
    ],
)
def test_preferences_rejects_privilege_fields_and_bad_ranges(client, kind, value):
    h = headers(client)
    assert write(client, h, kind, value).status_code == 400


def test_learning_preferences_defaults_and_long_break_boundary(client):
    h = headers(client)
    response = write(client, h, "preferences", {"longBreakEvery": 8})
    assert response.status_code == 200, response.text
    saved = response.json()["data"]["changed"][0]["record"]["value"]
    assert saved == {
        "bulletEnabled": True,
        "bulletText": "",
        "focusMin": 25,
        "shortBreakMin": 5,
        "longBreakMin": 15,
        "longBreakEvery": 8,
    }


def test_explicit_planning_budget_survives_legacy_preferences_write_and_can_be_cleared(client):
    h = headers(client)
    initial = write(client, h, "preferences", {"planningBudgetMin": 150})
    assert initial.status_code == 200
    legacy = write(client, h, "preferences", {"focusMin": 40}, revision=1)
    assert legacy.status_code == 200
    value = legacy.json()["data"]["changed"][0]["record"]["value"]
    assert value["planningBudgetMin"] == 150
    assert value["focusMin"] == 40
    cleared = write(client, h, "preferences", {**value, "planningBudgetMin": 0}, revision=2)
    assert cleared.status_code == 200
    assert cleared.json()["data"]["changed"][0]["record"]["value"]["planningBudgetMin"] == 0


def test_email_three_requests_per_five_minutes(client, monkeypatch):
    now = time.time()
    monkeypatch.setattr("app.infra.services.persistent_transient.time.time", lambda: now)
    for _index in range(3):
        now += 61
        result = client.post(
            "/api/v1/auth/email-code",
            json={"email": "window@test.com", "scene": "login"},
        )
        assert result.status_code == 200, result.text
    now += 61
    assert (
        client.post(
            "/api/v1/auth/email-code",
            json={"email": "window@test.com", "scene": "login"},
        ).status_code
        == 429
    )


def test_qq_numeric_policy_is_configurable(client):
    client.app.state.settings.auth_email_domains = "qq.com"
    client.app.state.settings.auth_qq_numeric_only = True
    assert (
        client.post(
            "/api/v1/auth/email-code", json={"email": "alias@qq.com", "scene": "login"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/v1/auth/email-code",
            json={"email": "12345678@qq.com", "scene": "login"},
        ).status_code
        == 200
    )
    client.app.state.settings.auth_qq_numeric_only = False
    assert (
        client.post(
            "/api/v1/auth/email-code", json={"email": "alias@qq.com", "scene": "login"}
        ).status_code
        == 200
    )


def test_exam_plan_is_validated_and_preserved_for_legacy_writes(client):
    h = headers(client)
    target = {"id": "math", "total": 150, "target": 125}
    plan = {"schoolKey": "my-school", "major": "计算机科学", "subjects": [target]}
    for invalid in [
        [target, target],
        [dict(target, target=151)],
        [dict(target, total=True)],
        [dict(target, id="")],
        [dict(target, role="admin")],
    ]:
        response = write(client, h, "preferences", {"examPlan": {**plan, "subjects": invalid}})
        assert response.status_code == 400
    assert write(client, h, "preferences", {"examPlan": plan}).status_code == 200
    response = write(client, h, "preferences", {"focusMin": 30}, revision=1)
    assert response.json()["data"]["changed"][0]["record"]["value"]["examPlan"] == plan
    cleared = write(client, h, "preferences", {"examPlan": {}}, revision=2)
    assert cleared.json()["data"]["changed"][0]["record"]["value"]["examPlan"]["subjects"] == []
