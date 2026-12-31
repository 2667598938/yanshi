"""预览修复：新用户注册不再把全局默认 exam_date / exam_year 写进行。

根因：注册时把全站默认 exam_date='2027-12-25' 写进新用户行，
shouldAutoShowOnboarding 见 exam_date 非空即不弹，导致新用户
注册后永不自动进新手引导。修法：新用户两字段留空（null），
直到用户在引导里自己设了考研时间才落库；老用户行不动。
"""

from app.tests.conftest import login, read_latest_code

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def _register(client, email):
    assert (
        client.post(
            "/api/v1/auth/email-code", json={"email": email, "scene": "register"}
        ).status_code
        == 200
    )
    code = read_latest_code(client.app.state.settings.mail_directory)
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "code": code,
            "password": "Friend2028",
            "nickname": "新研友",
            "accepted_terms": True,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_register_new_user_exam_fields_null(client):
    data = _register(client, "onboard-new@test.com")
    # 注册响应里就不带默认值
    assert data["user"]["exam_date"] is None
    assert data["user"]["exam_year"] is None
    # /me 也不回填默认值
    me = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + data["access_token"]})
    assert me.status_code == 200, me.text
    assert me.json()["data"]["exam_date"] is None
    assert me.json()["data"]["exam_year"] is None
    # 落库值本身就是 null，不是空串
    from app.models import User

    with client.app.state.session_factory() as db:
        user = db.query(User).filter_by(email="onboard-new@test.com").one()
        assert user.exam_date is None
        assert user.exam_year is None


def test_email_login_auto_register_exam_fields_null(client):
    email = "onboard-code@test.com"
    assert (
        client.post("/api/v1/auth/email-code", json={"email": email, "scene": "login"}).status_code
        == 200
    )
    code = read_latest_code(client.app.state.settings.mail_directory)
    r = client.post(
        "/api/v1/auth/email-login", json={"email": email, "code": code, "accepted_terms": True}
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["registered"] is True
    assert r.json()["data"]["user"]["exam_date"] is None
    assert r.json()["data"]["user"]["exam_year"] is None


def test_existing_user_exam_date_unchanged(client):
    # 种子老用户已有 exam_date='2027-12-25'，登录后不得被改写或清空；
    # 守卫见其非空仍不触发，老用户不强制走引导。
    admin = login(client, **ADMIN)
    me = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + admin["access_token"]})
    assert me.status_code == 200, me.text
    assert me.json()["data"]["exam_date"] == "2027-12-25"


def test_unknown_exam_date_defers_default_nodes_and_keeps_personal_nodes(client):
    from app.tests.test_group_v1 import push

    data = _register(client, "onboard-nodes@test.com")
    headers = {"Authorization": "Bearer " + data["access_token"]}

    def nodes():
        response = client.get("/api/v1/time-nodes", headers=headers)
        assert response.is_success
        return {row["id"]: row for row in response.json()["data"]}

    assert nodes() == {}
    personal = {
        "node_name": "初试",
        "target_date": "2030-12-21",
        "show_on_home": True,
        "custom_msg": "东门集合",
    }
    push(client, headers, [{"id": "node-personal", "type": "timeNode", "value": personal}])
    before = nodes()
    assert list(before) == ["node-personal"]
    assert before["node-personal"]["custom_msg"] == "东门集合"
    assert client.put(
        "/api/v1/users/me", headers=headers, json={"exam_date": personal["target_date"]}
    ).is_success
    after = nodes()
    assert after["node-personal"] == before["node-personal"]
    assert after["time-node-exam"]["target_date"] == personal["target_date"]
    assert nodes() == after


def test_template_needs_personal_exam_date_and_can_retry(client):
    data = _register(client, "template-anchor@test.com")
    headers = {"Authorization": "Bearer " + data["access_token"]}
    path = "/api/v1/v3/schedule-templates/foundation/apply"
    rejected = client.post(path, headers=headers)
    assert rejected.status_code == 409
    assert client.get("/api/v1/time-nodes", headers=headers).json()["data"] == []
    assert client.put(
        "/api/v1/users/me", headers=headers, json={"exam_date": "2030-12-21"}
    ).is_success
    applied = client.post(path, headers=headers).json()["data"]
    assert applied["exam_date"] == "2030-12-21"
    assert applied["nodes"][0]["target_date"] == "2029-12-21"
    assert client.post(path, headers=headers).json()["data"]["created"] == 0
