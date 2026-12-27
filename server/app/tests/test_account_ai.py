"""账号与 AI：验证码登录、开放注册、资料、错误类型、历史密钥。"""

from app.models import UserAIKey
from app.modules.account.legal_text import LEGAL_VERSION
from app.tests.ai_history_fixtures import historical_key
from app.tests.conftest import login, read_latest_code

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def h(token):
    return {"Authorization": "Bearer " + token}


def test_code_login_confirm_register(client):
    email = "newbie@test.com"
    assert (
        client.post("/api/v1/auth/email-code", json={"email": email, "scene": "login"}).status_code
        == 200
    )
    code = read_latest_code(client.app.state.settings.mail_directory)

    r = client.post(
        "/api/v1/auth/email-login", json={"email": email, "code": code, "accepted_terms": True}
    )
    assert r.status_code == 200, r.text
    pending = r.json()["data"]
    assert pending["registration_required"]
    confirmed = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "intent": pending["intent"],
            "legal_version": pending["legal_version"],
            "accepted_terms": True,
            "confirmed": True,
            "nickname": "新同学",
            "password": "Example2028",
        },
    )
    assert confirmed.json()["data"]["registered"]
    data = login(client, email, "Example2028")
    assert data["user"]["email"] == email and data["user"]["figure_id"] == "figure-1"
    assert data["user"]["exam_date"] is None and data["user"]["exam_year"] is None

    # 已注册账号走验证码登录：不重复建号
    admin_email = "admin@test.com"
    assert (
        client.post(
            "/api/v1/auth/email-code", json={"email": admin_email, "scene": "login"}
        ).status_code
        == 200
    )
    code2 = read_latest_code(client.app.state.settings.mail_directory)
    again = client.post(
        "/api/v1/auth/email-login",
        json={"email": admin_email, "code": code2, "accepted_terms": True},
    )
    assert again.status_code == 200, again.text
    assert again.json()["data"]["registered"] is False


def test_register_without_invite_and_profile(client):
    email = "free@test.com"
    client.post("/api/v1/auth/email-code", json={"email": email, "scene": "register"})
    code = read_latest_code(client.app.state.settings.mail_directory)
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "code": code,
            "password": "Friend2028",
            "nickname": "自由注册",
            "legal_version": LEGAL_VERSION,
            "accepted_terms": True,
        },
    )
    assert r.status_code == 200, r.text

    token = r.json()["data"]["access_token"]
    up = client.put(
        "/api/v1/users/me",
        headers=h(token),
        json={"signature": "一战上岸", "figure_id": "figure-4"},
    )
    assert up.status_code == 200, up.text
    assert up.json()["data"]["signature"] == "一战上岸"
    assert up.json()["data"]["figure_id"] == "figure-4"


def test_error_type_crud(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    base = client.get("/api/v1/mistake/error-types", headers=ah).json()["data"]
    assert len(base["presets"]) == 6

    created = client.post("/api/v1/mistake/error-types", headers=ah, json={"name": "单位换算"})
    assert created.status_code == 200, created.text
    tid = created.json()["data"]["id"]

    # 重名
    assert (
        client.post(
            "/api/v1/mistake/error-types", headers=ah, json={"name": "单位换算"}
        ).status_code
        == 409
    )

    renamed = client.put(
        f"/api/v1/mistake/error-types/{tid}", headers=ah, json={"name": "单位/量纲"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["data"]["name"] == "单位/量纲"

    assert client.delete(f"/api/v1/mistake/error-types/{tid}", headers=ah).status_code == 200
    rows = client.get("/api/v1/mistake/error-types", headers=ah).json()["data"]["custom"]
    assert all(x["id"] != tid for x in rows)


def test_new_personal_key_is_blocked_and_historical_key_stays_encrypted(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    m = client.post(
        "/api/v1/admin/members",
        headers=ah,
        json={"email": "byok@test.com", "nickname": "BYOK", "password": "Friend2028"},
    ).json()["data"]
    member = login(client, "byok@test.com", "Friend2028")
    mh = h(member["access_token"])

    key = "synthetic-key-1234567890"
    params = {"provider": "deepseek", "model": "deepseek-chat", "api_key": key}
    assert client.get("/api/v1/ai/key").status_code == 401
    blocked = client.put("/api/v1/ai/key", headers=mh, json=params)
    assert (blocked.status_code, blocked.json()["code"]) == (403, 40321)
    assert client.get("/api/v1/ai/key", headers=mh).json()["data"]["configured"] is False
    up = client.put(
        f"/api/v1/admin/members/{m['id']}",
        headers=ah,
        json={"vip_action": "grant", "vip_days": 30, "note": "测试开通会员"},
    )
    assert up.status_code == 200, up.text
    blocked = client.put("/api/v1/ai/key", headers=mh, json=params)
    assert (blocked.status_code, blocked.json()["code"]) == (403, 40321)
    with client.app.state.session_factory() as db:
        assert db.get(UserAIKey, m["id"]) is None

    historical_key(client, m["id"], key)
    metadata = client.get("/api/v1/ai/key", headers=mh)
    assert metadata.status_code == 200
    assert key not in metadata.text
    with client.app.state.session_factory() as db:
        row = db.get(UserAIKey, m["id"])
        assert row.key_mask.endswith("7890")
        assert row.key_cipher and row.key_cipher not in metadata.text and key not in row.key_cipher
    assert client.delete("/api/v1/ai/key", headers=mh).status_code == 200
    assert client.get("/api/v1/ai/key", headers=mh).json()["data"]["configured"] is False
    with client.app.state.session_factory() as db:
        assert db.get(UserAIKey, m["id"]) is None


def test_oauth_channels_disabled_by_default(client):
    cfg = client.get("/api/v1/config/public").json()["data"]
    assert cfg["enabled_auth_channels"] == ["email"]

    assert client.get("/api/v1/auth/oauth/wechat/authorize").status_code == 403
    assert client.get("/api/v1/auth/oauth/qq/authorize").status_code == 403
    assert (
        client.post("/api/v1/auth/phone/send-code", json={"phone": "13800138000"}).status_code
        == 403
    )
    # 未知渠道
    assert client.get("/api/v1/auth/oauth/github/authorize").status_code == 403
    assert client.get("/api/v1/auth/oauth/unknown/authorize").status_code == 404
    # 无效 ticket
    assert (
        client.post("/api/v1/auth/oauth/exchange", json={"ticket": "not-a-real-ticket"}).status_code
        == 400
    )


def test_phone_login_when_channel_enabled(client, monkeypatch):
    client.app.state.settings.auth_channels = "email,phone"
    import app.modules.account.routes.oauth as oauth

    monkeypatch.setattr(oauth.secrets, "randbelow", lambda _n: 123456)

    phone = "13800138000"
    assert client.post("/api/v1/auth/phone/send-code", json={"phone": phone}).status_code == 200
    r = client.post(
        "/api/v1/auth/phone/verify-code",
        json={"phone": phone, "code": "123456", "accepted_terms": True},
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["registration_required"] and "access_token" not in data
    receipt = client.post(
        "/api/v1/auth/channel-register",
        json={
            "intent": data["intent"],
            "confirmed": True,
            "accepted_terms": True,
            "legal_version": data["legal_version"],
        },
    ).json()["data"]
    assert receipt["registered"]

    # 同一手机号已绑定：再次验证码登录应复用账号
    # （发送验证码有 60 秒限流，这里直接复用内存中的票据键做校验）
    from app.infra.services.transient import digest

    client.app.state.transient.set("phone-code:" + digest(phone), digest("123456"), 300)
    again = client.post(
        "/api/v1/auth/phone/verify-code",
        json={"phone": phone, "code": "123456", "accepted_terms": True},
    )
    assert again.status_code == 200
    assert again.json()["data"]["user"]["id"] == receipt["user_id"]
    assert again.json()["data"]["user"]["phone"] == phone
    assert again.json()["data"]["access_token"]


def test_concurrent_custom_error_types_respect_last_slot(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.models import UserErrorType
    from app.tests.test_room_sharing import account, admin

    owner = admin(client)
    uid, learner = account(client, owner, 1)
    with client.app.state.session_factory.begin() as db:
        db.add_all(UserErrorType(user_id=uid, name=f"验收-{i}") for i in range(29))
    path = "/api/v1/mistake/error-types"
    barrier = Barrier(4, timeout=10)

    def submit(index):
        barrier.wait()
        return client.post(path, headers=learner, json={"name": f"新增-{index}"})

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(submit, range(4)))
    assert sorted(r.status_code for r in results) == [200, 400, 400, 400]
    won = next(r.json()["data"] for r in results if r.status_code == 200)
    custom = client.get(path, headers=learner).json()["data"]["custom"]
    assert len(custom) == 30 and won in custom
    assert client.post(path, headers=owner, json={"name": won["name"]}).status_code == 200
    assert client.delete(f"{path}/{won['id']}", headers=learner).status_code == 200
    assert client.post(path, headers=learner, json={"name": "替补"}).status_code == 200


def test_deleted_error_type_id_cannot_change_replacement(client):
    auth = h(login(client, **ADMIN)["access_token"])
    path = "/api/v1/mistake/error-types"

    def add(name):
        response = client.post(path, headers=auth, json={"name": name})
        assert response.status_code == 200, response.text
        return response.json()["data"]

    old = add("旧错因")
    stale = f"{path}/{old['id']}"
    assert client.delete(stale, headers=auth).status_code == 200
    new = add("新错因")
    assert client.put(stale, headers=auth, json={"name": "离线改名"}).status_code == 404
    assert client.delete(stale, headers=auth).status_code == 404
    assert client.get(path, headers=auth).json()["data"]["custom"] == [new]
