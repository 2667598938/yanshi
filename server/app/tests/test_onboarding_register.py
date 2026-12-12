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
            "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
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


def test_email_login_confirm_register_exam_fields_null(client):
    email = "onboard-code@test.com"
    assert (
        client.post("/api/v1/auth/email-code", json={"email": email, "scene": "login"}).status_code
        == 200
    )
    code = read_latest_code(client.app.state.settings.mail_directory)
    r = client.post(
        "/api/v1/auth/email-login",
        json={
            "email": email,
            "code": code,
            "accepted_terms": True,
            "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
        },
    )
    assert r.status_code == 409 and r.json()["code"] == 40973
    assert "set-cookie" not in r.headers
    r = client.post(
        "/api/v1/auth/email-registration/confirm",
        json={
            "email": email,
            "intent_ticket": r.json()["data"]["intent_ticket"],
            "confirm_registration": True,
            "accepted_terms": True,
            "document_set_id": client.get("/api/v1/legal").json()["data"]["document_set_id"],
        },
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
