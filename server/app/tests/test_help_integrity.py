"""公开帮助可见性、管理员事务及真实检索分页。"""

import csv
import io
import runpy
from functools import partial
from pathlib import Path

import pytest
from sqlalchemy import event, insert, select

from app.models import (
    Audit,
    HelpArticle,
    HelpArticleRevision,
    HelpCategory,
    HelpFeedback,
    HelpFeedbackEvent,
    User,
)
from app.modules.support.routes import help as routes
from app.tests.test_help import admin_headers, member, seed
from app.tests.test_refund_integrity import race

ADMIN = "/api/v1/admin/help"
PUBLIC = "/api/v1/help/articles"


def setup_article(client):
    admin = admin_headers(client)
    category, article = seed(client, admin)
    reader = member(client, admin, "reader@example.invalid")
    path = ADMIN + "/articles/" + str(article["id"])
    return (
        admin,
        reader,
        ADMIN + "/categories/" + str(category["id"]),
        path,
        PUBLIC + "/" + article["slug"],
    )


def test_enabled_help_only(client):
    admin, reader, category, path, public = setup_article(client)
    client.post(path + "/publish", headers=admin).raise_for_status()
    for enabled in (True, False):
        client.patch(category, headers=admin, json={"enabled": enabled}).raise_for_status()
        for params in ({}, {"category": "billing"}, {"q": "人工订单"}, {"featured": True}):
            result = client.get(PUBLIC, headers=reader, params=params)
            assert result.status_code == 200 and len(result.json()["data"]) == int(enabled)
        assert client.get(PUBLIC, headers=reader, params={"featured": False}).json()["data"] == []
        assert client.get(public, headers=reader).status_code == (200 if enabled else 404)
    assert (
        client.post(public + "/feedback", headers=reader, json={"helpful": True}).status_code == 404
    )
    assert client.get(path, headers=admin).json()["data"]["views"] == 1
    assert client.get(ADMIN + "/feedback", headers=admin).json()["data"] == []


def test_help_rolls_back_with_audit(client, monkeypatch):
    admin, reader, category, path, public = setup_article(client)

    def fail(*args, **kwargs):
        raise RuntimeError("audit failure")

    with monkeypatch.context() as m:
        m.setattr(routes, "audit", fail)
        with pytest.raises(RuntimeError, match="audit failure"):
            client.post(path + "/publish", headers=admin)
        with pytest.raises(RuntimeError, match="audit failure"):
            client.patch(path, headers=admin, json={"title": "未成功的修改"})
        with pytest.raises(RuntimeError, match="audit failure"):
            client.patch(category, headers=admin, json={"enabled": False})
    with client.app.state.session_factory() as db:
        article = db.scalars(select(HelpArticle)).one()
        assert article.status == "draft" and article.version == 1
        assert db.scalars(select(HelpArticleRevision)).one().version == 1
        assert db.get(HelpCategory, article.category_id).enabled == 1
        assert sorted(
            db.scalars(select(Audit.action).where(Audit.action.like("admin.help.%")))
        ) == ["admin.help.article.create", "admin.help.category.create"]
    client.post(path + "/publish", headers=admin).raise_for_status()
    client.post(public + "/feedback", headers=reader, json={"helpful": False}).raise_for_status()
    row = client.get(ADMIN + "/feedback", headers=admin).json()["data"][0]
    monkeypatch.setattr(routes, "audit", fail)
    with pytest.raises(RuntimeError, match="audit failure"):
        client.post(
            ADMIN + "/feedback/bulk", headers=admin, json={"ids": [row["id"]], "status": "handled"}
        )
    with client.app.state.session_factory() as db:
        assert db.get(HelpFeedback, row["id"]).status == "open"
        assert not db.scalar(select(HelpFeedbackEvent.id))


def test_concurrent_help_feedback_and_edits(client):
    admin, reader, _, path, public = setup_article(client)
    client.post(path + "/publish", headers=admin).raise_for_status()

    def submit():
        return client.post(
            public + "/feedback", headers=reader, json={"helpful": False, "comment": "需要帮助"}
        )

    assert [r.status_code for r in race(submit)] == [200, 200]
    rows = client.get(ADMIN + "/feedback", headers=admin).json()["data"]
    assert len(rows) == 1
    history = ADMIN + "/feedback/" + str(rows[0]["id"]) + "/history"
    assert client.get(history, headers=admin).json()["data"] == []
    for _ in range(3):
        assert all(r.status_code == 200 for r in race(lambda: client.get(public, headers=reader)))
    edits = race(lambda: client.patch(path, headers=admin, json={"summary": "核对步骤"}))
    assert sorted(r.json()["data"]["version"] for r in edits) == [2, 3]
    revisions = client.get(path + "/revisions", headers=admin).json()["data"]
    assert [r["version"] for r in revisions] == [3, 2, 1]
    summary = client.get(ADMIN + "/summary", headers=admin).json()["data"]
    assert summary["views"] == 6 and summary["feedback_negative_open"] == 1


def test_help_feedback_complete_search(client):
    admin = admin_headers(client)
    _, article = seed(client, admin)
    engine = client.app.state.engine
    with client.app.state.session_factory() as db:
        if engine.dialect.name == "sqlite":
            migration = (
                Path(__file__).resolve().parents[2]
                / "alembic/versions/e3f4a5b6c7d8_richtext_shifts_fts.py"
            )
            for sql in runpy.run_path(str(migration))["_fts_sql"]():
                db.connection().exec_driver_sql(sql)
        db.execute(
            insert(User),
            [
                dict(email=f"help{i}@example.invalid", nickname=f"考生{i}", password_hash="unused")
                for i in range(321)
            ],
        )
        ids = db.scalars(
            select(User.id).where(User.email.like("help%@example.invalid")).order_by(User.id)
        ).all()
        db.execute(
            insert(HelpFeedback),
            [
                dict(article_id=article["id"], user_id=user_id, helpful=0, comment=f"合成关键词{i}")
                for i, user_id in enumerate(ids)
            ],
        )
        db.commit()

    query = {"q": "合成关键词", "helpful": False, "status": "open"}

    def page(limit, offset=0):
        selects = []

        def record(conn, cursor, sql, *args):
            if sql.lstrip().upper().startswith("SELECT"):
                selects.append(sql)

        event.listen(engine, "before_cursor_execute", record)
        try:
            response = client.get(
                ADMIN + "/feedback",
                headers=admin,
                params=dict(query, limit=limit, offset=offset, paged=True),
            )
        finally:
            event.remove(engine, "before_cursor_execute", record)
        response.raise_for_status()
        data = response.json()["data"]
        assert data["total"] == 321 and data["has_more"] == (offset + limit < 321)
        return data["items"], len(selects)

    _, small = page(1)
    first, large = page(100)
    assert large <= small + 1
    assert first[0]["comment"] == "合成关键词320" and first[0]["user_nickname"] == "考生320"
    last, _ = page(100, 300)
    assert len(last) == 21 and last[-1]["comment"] == "合成关键词0"
    response = client.get(ADMIN + "/feedback/export", headers=admin, params=query)
    rows = list(csv.reader(io.StringIO(response.text)))
    assert len(rows) == 322 and rows[-1][4] == "合成关键词0"


def test_help_duplicate_slug_race(client):
    admin = admin_headers(client)
    category, _ = seed(client, admin)
    for resource, body in [
        ("categories", {"slug": "race-cat", "name": "分类"}),
        (
            "articles",
            {
                "slug": "race-article",
                "category_id": category["id"],
                "title": "新文章",
                "content": "帮助文章",
            },
        ),
    ]:
        responses = race(partial(client.post, f"{ADMIN}/{resource}", headers=admin, json=body))
        assert sorted(r.status_code for r in responses) == [200, 409]


def test_feedback_admin_boundary(client):
    """T216: distinguish missing identity, missing role and missing resource."""
    admin, reader, _, path, public = setup_article(client)
    client.post(path + "/publish", headers=admin).raise_for_status()
    comment = "请补充付款步骤"
    client.post(
        public + "/feedback", headers=reader, json={"helpful": False, "comment": comment}
    ).raise_for_status()
    root = ADMIN + "/feedback"
    query = root + "?status=open&helpful=false"
    (row,) = client.get(query, headers=admin).json()["data"]
    assert (row["article_title"], row["user_nickname"], row["comment"]) == (
        "人工订单怎么付款",
        "帮助中心用户",
        comment,
    )
    current = row["id"]
    missing = current + 1
    change = {"status": "handled", "note": "处置备注"}

    def requests_for(feedback_id):
        item = f"{root}/{feedback_id}"
        return [
            ("GET", item + "/history", None),
            ("PATCH", item, change),
            ("POST", root + "/bulk", {**change, "ids": [feedback_id]}),
        ]

    def denied(call, headers, status, code):
        method, url, body = call
        response = client.request(method, url, headers=headers, json=body)
        assert response.status_code == status
        error = response.json()
        assert error["code"] == code and error["data"] is None and not error["detail"]
        assert "content-disposition" not in response.headers
        assert all(
            value not in response.text
            for value in (comment, row["user_nickname"], row["article_title"])
        )
        return error

    # 另一个登录仅用于注销测试，不能用第二个后台 Cookie 覆盖首个管理员会话。
    other = client.post(
        "/api/v1/auth/login", json={"email": "admin@test.com", "password": "Admin2028"}
    )
    other.raise_for_status()
    revoked = {"Authorization": "Bearer " + other.json()["data"]["access_token"]}
    assert client.get(query, headers=revoked).status_code == 403
    client.post("/api/v1/auth/logout", headers=revoked).raise_for_status()
    for headers, status, code in (
        ({}, 401, 40101),
        ({"Authorization": "Bearer invalid"}, 401, 40101),
        (revoked, 401, 40101),
        (reader, 403, 40301),
    ):
        for url in (query, root + "/export", ADMIN + "/summary"):
            denied(("GET", url, None), headers, status, code)
        # Existence is checked only after the role gate, including writes.
        for present, absent in zip(requests_for(current), requests_for(missing), strict=True):
            assert denied(present, headers, status, code) == denied(absent, headers, status, code)

    for call in requests_for(missing):
        denied(call, admin, 404, 40401)
    assert client.get(query, headers=admin).json()["data"] == [row]
    assert client.get(f"{root}/{current}/history", headers=admin).json()["data"] == []
    with client.app.state.session_factory() as db:
        assert not db.scalar(select(Audit.id).where(Audit.action.like("admin.help.feedback.%")))
    assert client.patch(f"{root}/{current}", headers=admin, json=change).status_code == 200
    history = client.get(f"{root}/{current}/history", headers=admin).json()["data"]
    assert [item["note"] for item in history] == [change["note"]]
