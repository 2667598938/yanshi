"""P5 收费落地：AI 按量计费 / 精品资料 / VIP 月季年 / 自习室高级容量。

约定（见 server/app/services/billing.py 与规划文档 P5）：
- 核心打卡功能（番茄、任务、错题、统计、倒计时）对免费用户全程无付费墙。
- AI：免费用户默认每天 5 次（服务端可配 ai_free_daily_limit）；VIP 包月用户
  在有效期内不限量（ai_vip_daily_limit=0 表示不限量）；审批授权用户沿用
  ai_daily_limit；超额只明确提示、不静默扣费、不接真实支付网关。
- VIP 不再新发永久：历史永久 VIP 标记为待管理员确认的 legacy，由管理员
  按月/季/年转为有到期时间的 VIP；定价默认 月 19 / 季 49 / 年 149 元。
- 精品资料：标记后须经现有资源审核流批准才生效，仅提示、不做新支付。
- 自习室：文字房 20/50 人、音视频房 6 人免费；100 人文字房为 VIP 高级功能。
"""
import uuid

import pytest

from app.tests.conftest import login
from app.tests.test_ai import fake_ark  # noqa: F401  (mock 火山方舟，不打真实网络)
from app.tests.test_rooms import ADMIN, h, make_member


def _member(client, email, name):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    member = make_member(client, ah, email, name)
    headers = h(login(client, email, "Friend2028")["access_token"])
    return ah, member, headers


def _grant_vip(client, ah, member_id, days=30):
    r = client.put(
        f"/api/v1/admin/members/{member_id}",
        headers=ah,
        json={"vip_action": "grant", "vip_days": days, "note": "P5 测试开通 VIP"},
    )
    assert r.status_code == 200, r.text


@pytest.fixture
def mock_ai(client, monkeypatch):
    """沿用 test_ai 的 BYOK mock：deepseek 走 call_openai -> mock 的 call_ark。"""
    import app.services.ai as svc

    async def byok(base, key, model, messages, max_tokens):
        return {
            "content": await svc.call_ark(
                client.app.state.settings.model_copy(update={"volc_model": model}),
                messages,
            )
        }

    async def stream(base, key, model, messages, max_tokens):
        async for chunk in svc.stream_ark(
            client.app.state.settings.model_copy(update={"volc_model": model}),
            messages,
        ):
            yield chunk

    monkeypatch.setattr(svc, "call_openai", byok)
    monkeypatch.setattr(svc, "stream_openai", stream)


def _save_key(client, headers):
    r = client.put(
        "/api/v1/ai/key",
        headers=headers,
        json={"provider": "deepseek", "model": "test-model", "api_key": "p5-test-key"},
    )
    assert r.status_code == 200, r.text


def _chat(client, headers, text="请讲一道数学题"):
    return client.post("/api/v1/ai/chat", headers=headers, json={"content": text})


# ---------------------------------------------------------------- AI 按量计费
def test_free_user_gets_small_daily_quota_then_explicit_prompt(client, mock_ai, fake_ark):
    client.app.state.settings.ai_free_daily_limit = 2
    _, _, headers = _member(client, "p5-free@test.com", "免费同学")
    _save_key(client, headers)
    assert _chat(client, headers, "first").status_code == 200
    assert _chat(client, headers, "second").status_code == 200
    third = _chat(client, headers, "third")
    assert third.status_code == 429, third.text
    assert "免费额度" in third.text and "不会自动扣费" in third.text
    usage = client.get("/api/v1/ai/usage", headers=headers).json()["data"]
    assert (usage["requests"], usage["remaining"], usage["daily_limit"]) == (2, 0, 2)
    assert usage["quota_kind"] == "free"
    enabled = client.get("/api/v1/ai/enabled", headers=headers).json()["data"]
    assert enabled["free_daily_limit"] == 2 and enabled["free_remaining"] == 0


def test_vip_monthly_user_is_unlimited_within_validity(client, mock_ai, fake_ark):
    client.app.state.settings.ai_free_daily_limit = 2
    client.app.state.settings.ai_vip_daily_limit = 0  # 0 = 不限量
    ah, member, headers = _member(client, "p5-vip@test.com", "包月同学")
    _grant_vip(client, ah, member["id"], days=30)
    _save_key(client, headers)
    for text in ("one", "two", "three"):
        assert _chat(client, headers, text).status_code == 200
    usage = client.get("/api/v1/ai/usage", headers=headers).json()["data"]
    assert usage["quota_kind"] == "vip" and usage["vip_unlimited"] is True
    assert usage["daily_limit"] is None and usage["remaining"] is None


def test_granted_user_still_uses_granted_daily_limit(client, mock_ai, fake_ark):
    client.app.state.settings.ai_daily_limit = 2
    ah, member, headers = _member(client, "p5-grant@test.com", "授权同学")
    req = client.post(
        "/api/v1/requests", headers=headers,
        json={"feature": "ai", "reason": "P5 授权额度测试"},
    )
    rid = req.json()["data"]["id"]
    assert client.post(
        f"/api/v1/admin/requests/{rid}/review", headers=ah,
        json={"action": "approve", "note": "同意 AI"},
    ).status_code == 200
    _save_key(client, headers)
    assert _chat(client, headers, "one").status_code == 200
    assert _chat(client, headers, "two").status_code == 200
    assert _chat(client, headers, "three").status_code == 429
    usage = client.get("/api/v1/ai/usage", headers=headers).json()["data"]
    assert usage["quota_kind"] == "granted" and usage["daily_limit"] == 2


# ---------------------------------------------------------------- 免费核心流程无付费墙
def test_free_user_core_flows_have_no_paywall(client):
    _, _, headers = _member(client, "p5-core@test.com", "打卡同学")
    changes = [
        {"id": "s1", "expectedRevision": 0, "record": {
            "id": "s1", "type": "subject", "name": "数学", "color": "#1a73e8",
            "icon": "math", "tags": [], "order": 0, "archived": 0, "builtin": 0,
            "createdAt": 1767225600000}},
        {"id": "t1", "expectedRevision": 0, "record": {
            "id": "t1", "type": "task", "title": "做极限", "subjectId": "s1",
            "phase": "base", "acceptCriteria": "", "dueDate": "", "done": 0,
            "doneAt": 0, "createdAt": 1767225600000}},
        {"id": "sess1", "expectedRevision": 0, "record": {
            "id": "sess1", "type": "session", "subjectId": "s1",
            "startedAt": 1767225600000, "endedAt": 1767225660000, "actualSec": 60,
            "mode": "stopwatch", "activityType": "", "plannedMin": 0,
            "pauseAccum": 0, "status": "done", "date": "2026-01-01",
            "note": "", "createdAt": 1767225660000}},
    ]
    synced = client.post(
        "/api/v1/sync/commands", headers=headers,
        json={"operationId": uuid.uuid4().hex, "changes": changes},
    )
    assert synced.status_code == 200, synced.text
    probes = [
        client.get("/api/v1/sync/records", headers=headers),
        client.get("/api/v1/timer/current", headers=headers),
        client.get("/api/v1/time-nodes", headers=headers),
        client.get("/api/v1/vip/status", headers=headers),
    ]
    for resp in probes:
        assert resp.status_code == 200, resp.text
        assert "付费" not in resp.text and "开通 VIP" not in resp.text
        assert "需要 VIP" not in resp.text and "付费墙" not in resp.text


# ---------------------------------------------------------------- VIP 月/季/年与到期失效
def test_vip_plans_default_pricing(client):
    plans = client.get("/api/v1/vip/plans").json()["data"]
    by_key = {p["key"]: p for p in plans}
    assert (by_key["monthly"]["price_cny"], by_key["monthly"]["days"]) == (19, 30)
    assert (by_key["quarterly"]["price_cny"], by_key["quarterly"]["days"]) == (49, 90)
    assert (by_key["yearly"]["price_cny"], by_key["yearly"]["days"]) == (149, 365)
    assert "默认定价" in plans[0]["note"] or "默认定价" in str(plans)
    assert "未接" in str(plans) or "兑换码" in str(plans)


def test_vip_expires_by_until_and_plans_cover_terms(client):
    from datetime import timedelta
    from sqlalchemy import select

    from app.models import User
    from app.services.features import is_vip
    from app.time import utcnow

    ah, member, headers = _member(client, "p5-expire@test.com", "到期同学")
    _grant_vip(client, ah, member["id"], days=30)
    assert client.get("/api/v1/vip/status", headers=headers).json()["data"]["is_vip"]
    with client.app.state.session_factory() as db:
        user = db.get(User, member["id"])
        user.vip_until = utcnow() - timedelta(seconds=1)
        db.commit()
        assert not is_vip(user)
    assert client.get("/api/v1/vip/status", headers=headers).json()["data"]["is_vip"] is False


def test_permanent_vip_no_longer_issued_but_legacy_is_flagged_for_admin(client):
    from sqlalchemy import select

    from app.models import User

    ah, member, headers = _member(client, "p5-legacy@test.com", "老永久同学")
    # 新发永久已被停售：管理员入口明确拒绝，不静默改成永久。
    r = client.put(
        f"/api/v1/admin/members/{member['id']}", headers=ah,
        json={"vip_action": "permanent", "note": "P5 停售永久测试"},
    )
    assert r.status_code == 400 and "永久" in r.text
    # 历史永久 VIP：仍有效，但明确标记为待管理员确认的 legacy，不静默延续。
    with client.app.state.session_factory() as db:
        user = db.get(User, member["id"])
        user.vip_permanent = True
        db.commit()
    status = client.get("/api/v1/vip/status", headers=headers).json()["data"]
    assert status["is_vip"] is True
    assert status["legacy_permanent"] is True and status["needs_confirmation"] is True
    legacy = client.get("/api/v1/admin/vip/legacy", headers=ah).json()["data"]
    assert any(x["id"] == member["id"] for x in legacy)
    # 兑换码可把 legacy 永久转为有到期时间的月卡类 VIP，不再是永久。
    invite = client.post(
        "/api/v1/admin/invites", headers=ah,
        json={"remark": "P5 转期", "vip_days": 30},
    ).json()["data"]
    redeemed = client.post("/api/v1/vip/redeem", headers=headers, json={"code": invite["code"]})
    assert redeemed.status_code == 200, redeemed.text
    data = redeemed.json()["data"]
    assert data["vip_permanent"] is False and data["is_vip"] is True
    assert data["vip_until"] is not None


# ---------------------------------------------------------------- 精品资料
def test_premium_resource_needs_review_and_only_then_hints_paywall(client):
    ah, pub, ph = _member(client, "p5-pub@test.com", "精品发布")
    _, _, viewer = _member(client, "p5-viewer@test.com", "免费查看")
    _grant_vip(client, ah, pub["id"], days=30)
    created = client.post(
        "/api/v1/resources", headers=ph,
        json={"title": "精品冲刺资料", "url": "https://example.com/share/premium.zip",
              "code": "8899", "category": "其他", "intro": "精品测试",
              "is_premium": True},
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    # 标记只是申请：审核前不生效、不对外宣称精品。
    assert data["premium_requested"] is True and data["is_premium"] is False
    rid = data["id"]
    assert client.post(
        f"/api/v1/admin/resources/{rid}/review", headers=ah,
        json={"action": "approve", "expected_revision": 1},
    ).status_code == 200
    mine = client.get("/api/v1/resources/mine", headers=ph).json()["data"]
    assert mine[0]["is_premium"] is True
    seen = client.get(f"/api/v1/resources/{rid}", headers=viewer).json()["data"]
    assert seen["is_premium"] is True and seen["masked"] is True
    assert "精品" in seen["premium_hint"] and "VIP" in seen["premium_hint"]
    assert seen["code"] == "" and "premium.zip" not in seen["url"]
    # 普通资料没有精品提示。
    ordinary = client.post(
        "/api/v1/resources", headers=ph,
        json={"title": "普通资料", "url": "https://example.com/share/normal.zip",
              "code": "", "category": "其他", "intro": "普通测试"},
    ).json()["data"]
    assert client.post(
        f"/api/v1/admin/resources/{ordinary['id']}/review", headers=ah,
        json={"action": "approve", "expected_revision": 1},
    ).status_code == 200
    seen2 = client.get(f"/api/v1/resources/{ordinary['id']}", headers=viewer).json()["data"]
    assert seen2["is_premium"] is False and seen2["premium_hint"] == ""


# ---------------------------------------------------------------- 自习室高级容量
def test_large_room_is_vip_only_while_base_capacity_stays_free(client):
    ah, _, free_h = _member(client, "p5-room@test.com", "开房同学")
    _, vip_member, vip_h = _member(client, "p5-roomvip@test.com", "VIP 房主")
    _grant_vip(client, ah, vip_member["id"], days=30)
    base = {"accept_sharing": True, "visibility": "private"}
    r = client.post("/api/v1/rooms", headers=free_h,
                    json={**base, "name": "50人房", "capacity": 50})
    assert r.status_code == 200, r.text
    big = client.post("/api/v1/rooms", headers=free_h,
                      json={**base, "name": "100人房", "capacity": 100})
    assert big.status_code == 403, big.text
    assert "VIP" in big.text
    vip_room = client.post("/api/v1/rooms", headers=vip_h,
                           json={**base, "name": "VIP 100人房", "capacity": 100})
    assert vip_room.status_code == 200, vip_room.text
    # 免费用户把已有 50 人房扩到 100 人同样被拦，基础功能不受影响。
    room_id = r.json()["data"]["id"]
    up = client.patch(f"/api/v1/rooms/{room_id}", headers=free_h, json={"capacity": 100})
    assert up.status_code == 403, up.text
    ok_down = client.patch(f"/api/v1/rooms/{room_id}", headers=free_h, json={"capacity": 20})
    assert ok_down.status_code == 200, ok_down.text
