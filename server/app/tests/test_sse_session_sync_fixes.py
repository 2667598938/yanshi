"""审计修复 6-9：SSE 非阻塞/撤销/单次票据/连接上限、refresh 重用撤销、同步日志清理。"""

import time
from contextlib import ExitStack
from datetime import timedelta

from app.models import LearningChange, LearningOperation, RefreshToken
from app.routers import events as events_router
from app.services import sync as sync_service
from app.services.transient import digest
from app.tests.conftest import login
from app.time import utcnow

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def h(token):
    return {"Authorization": "Bearer " + token}


def _ticket(client, token):
    resp = client.post("/api/v1/events/ticket", headers=h(token))
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]["ticket"]


def _read_until(lines_iter, needle, limit=50):
    lines = []
    for line in lines_iter:
        lines.append(line)
        if needle in line:
            return lines
        if len(lines) > limit:
            break
    raise AssertionError(f"未读到 {needle!r}，已读: {lines}")


def _wait_registry_empty(timeout=5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with events_router._connections_lock:
            if not events_router._connections:
                return True
        time.sleep(0.05)
    return False


def test_sse_ticket_single_use_and_logout_disconnects(client, monkeypatch):
    monkeypatch.setattr(events_router, "POLL_SECONDS", 0.05)
    data = login(client, **ADMIN)
    ticket = _ticket(client, data["access_token"])
    with client.stream("GET", "/api/v1/events/stream", params={"ticket": ticket}) as resp:
        assert resp.status_code == 200
        lines = resp.iter_lines()
        _read_until(lines, "event: ready")
        # 连接保持期间普通请求不被阻塞（轮询在线程池执行）。
        assert client.get("/api/v1/auth/me", headers=h(data["access_token"])).status_code == 200
        # 登出撤销会话后，SSE 应在一个轮询周期内收到 expired 并断开。
        assert client.post("/api/v1/auth/logout", headers=h(data["access_token"])).status_code == 200
        _read_until(lines, "event: expired")
    assert _wait_registry_empty()
    # 同一票据重放（模拟日志泄露后复用）被拒绝。
    replay = client.get("/api/v1/events/stream", params={"ticket": ticket})
    assert replay.status_code == 401


def test_sse_connection_cap_per_user(client, monkeypatch):
    monkeypatch.setattr(events_router, "POLL_SECONDS", 0.05)
    data = login(client, **ADMIN)
    with ExitStack() as stack:
        for _ in range(events_router.MAX_CONNECTIONS_PER_USER):
            ticket = _ticket(client, data["access_token"])
            resp = stack.enter_context(
                client.stream("GET", "/api/v1/events/stream", params={"ticket": ticket})
            )
            assert resp.status_code == 200
            _read_until(resp.iter_lines(), "event: ready")
        ticket = _ticket(client, data["access_token"])
        over = client.get("/api/v1/events/stream", params={"ticket": ticket})
        assert over.status_code == 429
    assert _wait_registry_empty()


def _backdate_revoked(client, refresh_token, seconds=60):
    import jwt

    claims = jwt.decode(refresh_token, options={"verify_signature": False})
    factory = client.app.state.session_factory
    with factory() as db:
        row = db.get(RefreshToken, digest(claims["jti"]))
        assert row is not None and row.revoked_at is not None
        row.revoked_at = utcnow() - timedelta(seconds=seconds)
        db.commit()


def test_refresh_reuse_after_grace_revokes_all_sessions(client):
    login(client, **ADMIN)
    rt1 = client.cookies.get("yanshi_refresh")
    resp = client.post("/api/v1/auth/refresh")
    assert resp.status_code == 200, resp.text
    access2 = resp.json()["data"]["access_token"]
    rt2 = client.cookies.get("yanshi_refresh")
    assert rt2 and rt2 != rt1
    # 模拟宽限期后旧 token 被重放（泄露重用）。
    _backdate_revoked(client, rt1)
    client.cookies.clear()
    client.cookies.set("yanshi_refresh", rt1, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    # 家族撤销：当前 refresh 与 access 会话一并失效。
    client.cookies.clear()
    client.cookies.set("yanshi_refresh", rt2, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    assert client.get("/api/v1/auth/me", headers=h(access2)).status_code == 401


def test_refresh_reuse_within_grace_does_not_kill_session(client):
    login(client, **ADMIN)
    rt1 = client.cookies.get("yanshi_refresh")
    assert client.post("/api/v1/auth/refresh").status_code == 200
    rt2 = client.cookies.get("yanshi_refresh")
    # 并发/多标签页宽限内旧 token 重用：仅拒绝本次，不误杀。
    client.cookies.clear()
    client.cookies.set("yanshi_refresh", rt1, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    client.cookies.clear()
    client.cookies.set("yanshi_refresh", rt2, path="/api/v1/auth")
    assert client.post("/api/v1/auth/refresh").status_code == 200


def _seed_logs(client, user_id, ops=10, changes=10):
    factory = client.app.state.session_factory
    base = utcnow() - timedelta(days=1)
    with factory() as db:
        for i in range(ops):
            db.add(
                LearningOperation(
                    user_id=user_id,
                    operation_id=f"seed-op-{i}",
                    signature="0" * 64,
                    result="{}",
                    created_at=base + timedelta(seconds=i),
                )
            )
        change_ids = []
        for i in range(changes):
            row = LearningChange(
                user_id=user_id, record_id=f"seed-{i}", record_type="subject", revision=1
            )
            db.add(row)
            db.flush()
            change_ids.append(row.id)
        db.commit()
    return change_ids


def test_sync_log_prune_and_full_resync_signal(client, monkeypatch, caplog):
    data = login(client, **ADMIN)
    user_id = data["user"]["id"]
    change_ids = _seed_logs(client, user_id)
    monkeypatch.setattr(sync_service, "OPERATIONS_KEEP", 3)
    monkeypatch.setattr(sync_service, "CHANGES_KEEP", 4)
    factory = client.app.state.session_factory
    with factory() as db:
        with caplog.at_level("WARNING", logger="yanshi.sync"):
            deleted = sync_service.prune_sync_logs(db, user_id)
        db.commit()
        assert deleted == {"operations": 7, "changes": 6}
        assert "pruned" in caplog.text
        watermark = sync_service.pruned_through(db, user_id)
        assert watermark == change_ids[5]
        # 旧游标落入已清理区间：全量 + 明确信号，不静默漏变更。
        stale = sync_service.pull_records(db, user_id, since=change_ids[0])
        assert stale["fullResync"] is True
        assert stale["cursor"] == change_ids[-1]
        # 水位之后的游标增量完整。
        fresh = sync_service.pull_records(db, user_id, since=watermark)
        assert fresh["fullResync"] is False


def test_sync_execute_prunes_instead_of_permanent_413(client, monkeypatch):
    data = login(client, **ADMIN)
    user_id = data["user"]["id"]
    _seed_logs(client, user_id, ops=6, changes=0)
    monkeypatch.setattr(sync_service, "OPERATIONS_PRUNE_AT", 5)
    monkeypatch.setattr(sync_service, "OPERATIONS_KEEP", 3)
    monkeypatch.setattr(sync_service, "MAX_OPERATIONS", 6)
    resp = client.post(
        "/api/v1/sync/commands",
        json={
            "operationId": "after-prune-op",
            "changes": [
                {
                    "id": "s-prune",
                    "expectedRevision": 0,
                    "record": {
                        "id": "s-prune",
                        "type": "subject",
                        "name": "数学",
                        "color": "#1a73e8",
                        "icon": "math",
                        "tags": [],
                        "order": 0,
                        "archived": 0,
                        "builtin": 0,
                        "createdAt": 1767225600000,
                    },
                }
            ],
        },
        headers=h(data["access_token"]),
    )
    assert resp.status_code == 200, resp.text
    factory = client.app.state.session_factory
    with factory() as db:
        from sqlalchemy import func, select

        count = db.scalar(
            select(func.count())
            .select_from(LearningOperation)
            .where(LearningOperation.user_id == user_id)
        )
        assert count <= 4
