"""13456：SFU、富文本、客服工时/SLA 与全文索引的边界测试。"""

from datetime import timedelta

import jwt
import pytest
from sqlalchemy import select

from app.models import SupportShift, User
from app.services import help
from app.tests.conftest import login
from app.tests.test_notices import create_notice, h, member, publish
from app.tests.test_room_type_update import setup_room
from app.time import utcnow


def test_sfu_room_capacity_token_and_missing_credentials(client):
    room, auth = setup_room(client)
    settings = client.app.state.settings
    settings.room_sfu_enabled = True
    settings.room_sfu_url = "wss://livekit.example.test"
    settings.room_sfu_api_key = "test-key"
    settings.room_sfu_api_secret = "test-secret-with-enough-length-1234567890"
    response = client.patch(
        f"/api/v1/rooms/{room['id']}",
        headers=auth,
        json={"room_type": "av_room", "media_mode": "sfu", "capacity": 25},
    )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert (data["room_type"], data["media_mode"], data["capacity"]) == ("av_room", "sfu", 25)
    assert data["sfu_available"] is True

    grant = client.get(f"/api/v1/rooms/{room['id']}/sfu-token", headers=auth)
    assert grant.status_code == 200, grant.text
    payload = grant.json()["data"]
    assert payload["url"] == "wss://livekit.example.test"
    assert payload["room"] == f"yanshi-room-{room['id']}"
    claims = jwt.decode(payload["token"], settings.room_sfu_api_secret, algorithms=["HS256"])
    assert claims["sub"] == str(data["owner"]["id"])
    assert claims["video"]["room"] == payload["room"]
    assert claims["video"]["canPublish"] is True

    settings.room_sfu_api_key = ""
    denied = client.get(f"/api/v1/rooms/{room['id']}/sfu-token", headers=auth)
    assert denied.status_code == 403


def test_sfu_room_rejects_non_member(client):
    room, auth = setup_room(client)
    settings = client.app.state.settings
    settings.room_sfu_enabled = True
    settings.room_sfu_url = "wss://livekit.example.test"
    settings.room_sfu_api_key = "test-key"
    settings.room_sfu_api_secret = "test-secret-with-enough-length-1234567890"
    response = client.patch(
        f"/api/v1/rooms/{room['id']}",
        headers=auth,
        json={"room_type": "av_room", "media_mode": "sfu"},
    )
    assert response.status_code == 200, response.text
    outside = h(login(client, "admin@test.com", "Admin2028")["access_token"])
    # 同一个 admin 是房主，先造一个普通成员账号作为房外用户。
    outsider = member(client, outside, "sfu-outsider@test.com")
    denied = client.get(
        f"/api/v1/rooms/{room['id']}/sfu-token", headers=h(outsider["access_token"])
    )
    assert denied.status_code == 403


def test_help_html_is_sanitized_and_versions_keep_format(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    cat = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "富文本", "slug": "rich-text"},
    )
    assert cat.status_code == 200, cat.text
    category_id = cat.json()["data"]["id"]
    response = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": category_id,
            "title": "富文本文章",
            "slug": "rich-text-article",
            "summary": "富文本",
            "content": '<h2>标题</h2><p onclick="evil()">正文</p><script>alert(1)</script>',
            "content_format": "html",
        },
    )
    assert response.status_code == 200, response.text
    article_id = response.json()["data"]["id"]
    detail = client.get("/api/v1/admin/help/articles/" + str(article_id), headers=ah)
    assert detail.status_code == 200, detail.text
    content = detail.json()["data"]["content"]
    assert "<h2>标题</h2>" in content and "onclick" not in content and "<script" not in content
    revisions = client.get(f"/api/v1/admin/help/articles/{article_id}/revisions", headers=ah)
    assert revisions.json()["data"][0]["content_format"] == "html"


def test_notice_html_sanitized_and_message_plain_text(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "notice-rich@test.com")
    uh = h(user["access_token"])
    notice = create_notice(
        client,
        ah,
        title="富文本公告",
        content='<h2>维护</h2><p onclick="evil()">今晚维护</p><script>alert(1)</script>',
        content_format="html",
        placements=["home", "popup", "message"],
    )
    assert "onclick" not in notice["content"] and "<script" not in notice["content"]
    publish(client, ah, notice["id"])
    feed = client.get("/api/v1/notices/active?placement=home", headers=uh).json()["data"][0]
    assert feed["content_format"] == "html"
    assert "<h2>维护</h2>" in feed["content"] and "onclick" not in feed["content"]
    assert "<" not in feed["content_text"]
    messages = client.get("/api/v1/messages", headers=uh).json()["data"]
    row = next(item for item in messages if item["title"] == "富文本公告")
    assert "<" not in row["content"]


def test_support_clock_in_out_and_report_work_minutes(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    assert client.get("/api/v1/admin/support/shifts/current", headers=ah).json()["data"] is None
    started = client.post(
        "/api/v1/admin/support/shifts/clock-in", headers=ah, json={"note": "早班"}
    )
    assert started.status_code == 200, started.text
    assert started.json()["data"]["open"] is True
    assert (
        client.post("/api/v1/admin/support/shifts/clock-in", headers=ah, json={}).status_code == 409
    )
    with client.app.state.session_factory() as db:
        shift = db.scalar(select(SupportShift).where(SupportShift.admin_id == 1))
        shift.started_at = utcnow() - timedelta(minutes=65)
        db.commit()
    current = client.get("/api/v1/admin/support/shifts/current", headers=ah).json()["data"]
    assert current["open"] is True
    report = client.get("/api/v1/admin/support/report?days=1", headers=ah).json()["data"]
    row = next(item for item in report["agents"] if item["agent_id"] == 1)
    assert row["clocked_in"] is True and row["work_minutes"] >= 60
    ended = client.post("/api/v1/admin/support/shifts/clock-out", headers=ah)
    assert ended.status_code == 200 and ended.json()["data"]["open"] is False
    assert client.get("/api/v1/admin/support/shifts/current", headers=ah).json()["data"] is None
    report = client.get("/api/v1/admin/support/report?days=1", headers=ah).json()["data"]
    row = next(item for item in report["agents"] if item["agent_id"] == 1)
    assert row["work_minutes"] >= 60 and row["clocked_in"] is False


def test_support_report_flags_first_response_sla_breach(client, monkeypatch):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    user = member(client, ah, "sla-user@test.com")
    uh = h(user["access_token"])
    # 在建单之前调整时间，保证创建时间、提醒和约定截止时间一致。
    with monkeypatch.context() as m:
        m.setattr("app.services.support.utcnow", lambda: utcnow() - timedelta(hours=3))
        ticket = client.post(
            "/api/v1/support/tickets",
            headers=uh,
            json={"category": "payment", "subject": "超时工单", "description": "请尽快处理"},
        )
    assert ticket.status_code == 200, ticket.text
    report = client.get("/api/v1/admin/support/report?days=1", headers=ah).json()["data"]
    assert report["sla"]["first_response_breaches"] >= 1
    assert report["sla"]["breached_tickets"] >= 1
    assert report["sla"]["first_response_limit_minutes"] == 30


def test_published_help_search_with_or_without_fts(client):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    cat = client.post(
        "/api/v1/admin/help/categories",
        headers=ah,
        json={"name": "搜索", "slug": "search"},
    ).json()["data"]
    article = client.post(
        "/api/v1/admin/help/articles",
        headers=ah,
        json={
            "category_id": cat["id"],
            "title": "搜索文章",
            "slug": "search-article",
            "summary": "搜索",
            "content": "人工订单退款流程与凭证审核说明",
        },
    ).json()["data"]
    publish = client.post(f"/api/v1/admin/help/articles/{article['id']}/publish", headers=ah)
    assert publish.status_code == 200, publish.text
    use_fts = client.app.state.engine.dialect.name == "sqlite"
    if use_fts:
        with client.app.state.engine.begin() as conn:
            conn.exec_driver_sql(
                "CREATE VIRTUAL TABLE help_articles_fts USING fts5("
                "article_id UNINDEXED, title, summary, content, tags, tokenize='trigram')"
            )
            conn.exec_driver_sql(
                "INSERT INTO help_articles_fts(rowid, article_id, title, summary, content, tags) "
                "SELECT id, id, title, summary, content, tags FROM help_articles"
            )
    with client.app.state.session_factory() as db:
        ids = help._fts_ids(db, "help_articles_fts", "article_id", "人工订单退款")
        if use_fts:
            assert article["id"] in ids
        else:
            # PostgreSQL uses the public search query without a SQLite FTS table.
            assert ids is None
        rows = help.articles(db, q="人工订单退款")
        assert any(item["slug"] == "search-article" for item in rows)
        assert help.articles(db, q="完全无关的内容") == []
