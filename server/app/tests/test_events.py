"""实时事件票据：登录要求、短期票据与非法票据拒绝。"""

import pytest

from app.tests.conftest import login


def h(token):
    return {"Authorization": "Bearer " + token}


def test_event_ticket_requires_login(client):
    assert client.post("/api/v1/events/ticket").status_code == 401
    data = login(client, "admin@test.com", "Admin2028")
    ticket = client.post("/api/v1/events/ticket", headers=h(data["access_token"]))
    assert ticket.status_code == 200, ticket.text
    payload = ticket.json()["data"]
    assert payload["expires_in"] == 60
    assert payload["ticket"].count(".") == 2


def test_invalid_event_ticket_is_rejected(client):
    response = client.get("/api/v1/events/stream", params={"ticket": "not-a-token"})
    assert response.status_code == 401
    assert response.json()["code"] == 40101


def _ticket_for(client, auth):
    response = client.post("/api/v1/events/ticket", headers=auth)
    assert response.status_code == 200
    return response.json()["data"]["ticket"]


def _event_request(client):
    from starlette.requests import Request

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    return Request({"type": "http", "app": client.app}, receive=receive)


def test_event_ticket_is_bound_to_login_after_rotation(client):
    import asyncio

    from app.errors import ApiError
    from app.modules.notifications.routes import events
    from app.tests.test_group_v1 import headers

    first = headers(client)
    old_ticket = _ticket_for(client, first)
    refreshed = client.post("/api/v1/auth/refresh").json()["data"]
    assert asyncio.run(events.stream(_event_request(client), old_ticket)).status_code == 200
    refresh = client.cookies.get("yanshi_refresh")
    second = headers(client)
    assert (
        client.post(
            "/api/v1/auth/logout",
            headers=h(refreshed["access_token"]),
            json={"refresh_token": refresh},
        ).status_code
        == 200
    )
    assert client.get("/api/v1/auth/me", headers=first).status_code == 401
    with pytest.raises(ApiError) as error:
        asyncio.run(events.stream(_event_request(client), old_ticket))
    assert error.value.code == 40101
    assert client.get("/api/v1/auth/me", headers=second).status_code == 200
    response = asyncio.run(events.stream(_event_request(client), _ticket_for(client, second)))
    assert response.status_code == 200


def test_existing_event_stream_checks_logout_before_delivery(client, monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from app.models import Message
    from app.modules.notifications.routes import events
    from app.tests.test_group_v1 import headers
    from app.tests.test_operations import member

    first = headers(client)
    uid = client.get("/api/v1/auth/me", headers=first).json()["data"]["id"]
    refresh = client.cookies.get("yanshi_refresh")
    other = h(member(client, first, "event-peer@test.invalid")["access_token"])
    other_uid = client.get("/api/v1/auth/me", headers=other).json()["data"]["id"]
    second = headers(client)

    async def tick(_):
        await asyncio.sleep(0)

    monkeypatch.setattr(events, "asyncio", SimpleNamespace(sleep=tick))

    async def open_stream(auth):
        response = await events.stream(_event_request(client), _ticket_for(client, auth))
        stream = response.body_iterator
        assert "retry:" in await anext(stream)
        assert "event: ready" in await anext(stream)
        return stream

    async def check():
        old = await open_stream(first)
        active = await open_stream(second)
        late = (
            await events.stream(_event_request(client), _ticket_for(client, first))
        ).body_iterator
        assert "retry:" in await anext(late)
        try:
            assert (
                client.post(
                    "/api/v1/auth/logout", headers=first, json={"refresh_token": refresh}
                ).status_code
                == 200
            )
            assert "event: expired" in await anext(late)
            assert await anext(late, None) is None
            with client.app.state.session_factory() as db:
                db.add_all(
                    [
                        Message(user_id=other_uid, title="其他账号"),
                        Message(user_id=uid, title="本人通知"),
                    ]
                )
                db.commit()
            frame = await anext(old)
            assert "event: expired" in frame and "本人通知" not in frame
            assert await anext(old, None) is None
            frame = await anext(active)
            assert "本人通知" in frame and "其他账号" not in frame
        finally:
            await late.aclose()
            await old.aclose()
            await active.aclose()

    asyncio.run(check())


def test_access_log_omits_query_but_keeps_route_and_status(client):
    import logging

    logger = logging.getLogger("uvicorn.access")
    entry = logger.makeRecord(
        logger.name,
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("loopback", "GET", "/api/v1/events/stream?ticket=synthetic-marker&extra=1", "1.1", 200),
        None,
    )
    assert logger.filter(entry)
    message = entry.getMessage()
    assert "GET /api/v1/events/stream HTTP/1.1" in message and "200" in message
    assert "synthetic-marker" not in message and "?" not in message


def test_stream_without_ticket_requires_authentication(client):
    response = client.get("/api/v1/events/stream")
    assert response.status_code == 401
    assert response.json()["code"] == 40101


@pytest.mark.parametrize("change", ["version", "banned", "deleted"])
def test_idle_stream_stops_after_account_revocation(client, monkeypatch, change):
    import asyncio
    from types import SimpleNamespace

    from app.models import User
    from app.modules.notifications.routes import events
    from app.tests.test_group_v1 import headers

    first = headers(client)
    uid = client.get("/api/v1/auth/me", headers=first).json()["data"]["id"]

    async def tick(_):
        await asyncio.sleep(0)

    monkeypatch.setattr(events, "asyncio", SimpleNamespace(sleep=tick))

    async def check():
        ticket = _ticket_for(client, first)
        response = await events.stream(_event_request(client), ticket)
        stream = response.body_iterator
        assert "retry:" in await anext(stream)
        assert "event: ready" in await anext(stream)
        with client.app.state.session_factory.begin() as db:
            account = db.get(User, uid)
            if change == "version":
                account.token_version += 1
            else:
                account.status = change
        for _ in range(4):
            frame = await anext(stream)
            if "event: expired" in frame:
                break
            assert frame.startswith(": keep-alive")
        assert "event: expired" in frame
        assert await anext(stream, None) is None

    asyncio.run(check())


def test_stream_refreshes_at_notice_window_boundaries(client, monkeypatch):
    import asyncio
    from datetime import timedelta
    from types import SimpleNamespace

    from app.modules.notifications.routes import events
    from app.modules.notifications.services import notices
    from app.tests.test_group_v1 import headers
    from app.tests.test_notice_delivery import ACTIVE, create_notice, publish, recipient

    admin = headers(client)
    uid, reader = recipient(client, admin, "scheduled")
    now = events.utcnow()
    monkeypatch.setattr(events, "utcnow", lambda: now)
    monkeypatch.setattr(notices, "utcnow", lambda: now)
    for index in (1, 2):
        draft = create_notice(
            client,
            admin,
            title=f"定时公告{index}",
            audience="user",
            audience_value=[uid],
            starts_at=(now + timedelta(minutes=index)).isoformat(),
            ends_at=(now + timedelta(minutes=index + 1)).isoformat(),
        )
        assert publish(client, admin, draft["id"])["notified_users"] == 0

    async def tick(_):
        await asyncio.sleep(0)

    monkeypatch.setattr(events, "asyncio", SimpleNamespace(sleep=tick))

    async def check():
        nonlocal now
        result = await events.stream(_event_request(client), _ticket_for(client, reader))
        stream = result.body_iterator
        try:
            assert "retry:" in await anext(stream)
            assert "event: ready" in await anext(stream)
            assert client.get(ACTIVE, headers=reader).json()["data"] == []
            for expected in (["定时公告1"], ["定时公告2"], []):
                now += timedelta(minutes=1)
                rows = client.get(ACTIVE, headers=reader).json()["data"]
                assert [r["title"] for r in rows] == expected
                assert all(r["message_id"] is None for r in rows)
                assert await anext(stream) == 'event: notice\ndata: {"refresh": true}\n\n'
                assert (await anext(stream)).startswith(": keep-alive")
        finally:
            await stream.aclose()

    asyncio.run(check())
