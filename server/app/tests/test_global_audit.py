"""Global audit regressions: review assets and complete, private-safe search."""

import json

from app.models import Resource
from app.tests.test_attachment import register_friend, upload
from app.tests.test_group_v1 import headers


def test_admin_can_review_pending_inspiration_image_without_private_learning_bypass(
    client,
):
    admin = headers(client)
    owner = register_friend(client, admin, "review-photo@test.com", "投稿作者")
    other = register_friend(client, admin, "reader-photo@test.com", "普通读者")
    key = upload(client, "/api/v1/attachments/image", owner, "inspiration").json()["data"]["key"]
    post = client.post(
        "/api/v1/inspirations",
        headers=owner,
        json={"content": "坚持就是胜利", "image_key": key},
    )
    assert post.status_code == 200
    url = "/api/v1/attachments/view"
    assert client.get(url, headers=admin, params={"key": key}).status_code == 200
    assert client.get(url, headers=owner, params={"key": key}).status_code == 200
    assert client.get(url, headers=other, params={"key": key}).status_code == 404
    private = upload(client, "/api/v1/attachments/image", owner, "mistake").json()["data"]["key"]
    assert client.get(url, headers=admin, params={"key": private}).status_code == 404


def test_resource_search_filters_before_limit_and_uses_approved_version(client):
    admin = headers(client)
    peer = register_friend(client, admin, "search-reader@test.com", "检索同学")
    with client.app.state.session_factory() as db:
        for i in range(105):
            snapshot = {
                "title": "最早目标资料" if i == 0 else f"资料{i}",
                "intro": "原版Exam%_试题" if i == 0 else "检索测试",
                "category": "数学" if i == 0 else "英语",
                "url": "https://example.com/s/approved-file",
                "code": "A123",
            }
            db.add(
                Resource(
                    user_id=1,
                    title="未审核秘密" if i == 0 else snapshot["title"],
                    url=snapshot["url"],
                    intro="待审简介" if i == 0 else snapshot["intro"],
                    category="待审分类" if i == 0 else snapshot["category"],
                    personal_note="私人备注",
                    review_status="pending" if i == 0 else "approved",
                    approved_snapshot=json.dumps(snapshot),
                    revision=1,
                )
            )
        db.commit()

    def search(viewer, **params):
        response = client.get("/api/v1/resources", headers=viewer, params=params)
        assert response.status_code == 200, response.text
        return response.json()["data"]

    assert len(search(peer)) == 100
    [visible] = search(peer, q="最早目标")
    assert visible["title"] == "最早目标资料" and visible["category"] == "数学"
    assert visible["intro"] == "原版Exam%_试题"
    assert visible["masked"] and "******" in visible["url"] and visible["code"] == ""
    assert "personal_note" not in visible
    assert search(peer, category="数学") == [visible]
    assert search(peer, q=" exam ", category=" 数学 ") == [visible]
    assert search(peer, q="exam", category="英语") == []
    for term in ("%", "_"):
        assert search(peer, q=term) == [visible]
    for term in ("未审核秘密", "待审简介", "私人备注"):
        assert search(peer, q=term) == []
    assert search(peer, category="待审分类") == []
    assert search(peer, q="原版\x00") == []
    assert search(peer, category="数学\x00") == []
    [draft] = search(admin, q="待审简介", category="待审分类")
    assert draft["title"] == "未审核秘密" and draft["personal_note"] == "私人备注"
    assert search(admin, q="最早目标") == []


def test_resource_search_quarantines_invalid_snapshots(client):
    admin = headers(client)
    peer = register_friend(client, admin, "snapshot-reader@test.com", "历史读者")
    snapshot = {
        "title": "目标资料",
        "intro": "原版简介",
        "category": "数学",
        "url": "https://example.com/s/approved",
        "code": "ABC",
    }
    with client.app.state.session_factory() as db:

        def resource(raw):
            return Resource(
                user_id=1,
                title="驳回新版",
                url="https://example.com/s/rejected",
                code="draft",
                intro="不能公开",
                category="新版分类",
                review_status="rejected",
                review_note="内部意见",
                approved_snapshot=raw,
            )

        good = resource(json.dumps(snapshot))
        db.add(good)
        db.flush()
        good_id = good.id
        # A whole page of partial snapshots must not hide the one valid match.
        partial = json.dumps({"title": "目标资料", "category": "数学"})
        db.add_all(resource(partial) for _ in range(101))
        invalid = [
            resource(raw)
            for raw in (
                None,
                "",
                "{",
                "[]",
                "null",
                "42",
                '"string"',
                json.dumps({**snapshot, "url": []}),
                json.dumps({**snapshot, "url": "https://[bad"}),
                json.dumps({**snapshot, "url": "https://private@example.com/file"}),
                json.dumps({**snapshot, "category": " 数学 "}),
                json.dumps({**snapshot, "id": good_id}),
                json.dumps({**snapshot, "personal_note": "私密"}),
                json.dumps({**snapshot, "intro": "a\x00b"}),
                json.dumps({**snapshot, "intro": "\ud800"}),
                "[" * 2000 + "]" * 2000,
                '{"category":"隐藏分类",' + json.dumps(snapshot)[1:],
                r'{"co\u0064e":"备用",' + json.dumps(snapshot)[1:],
            )
        ]
        db.add_all(invalid)
        db.flush()
        invalid_ids = [r.id for r in invalid]
        db.commit()

    url = "/api/v1/resources"
    for params in ({}, {"q": "目标"}, {"category": "数学"}, {"q": "原版", "category": "数学"}):
        [result] = client.get(url, headers=peer, params=params).json()["data"]
        assert result["id"] == good_id and result["title"] == "目标资料"
        assert result["review_note"] == "" and result["review_status"] == "approved"
        assert "rejected" not in result["url"] and result["code"] == ""
    assert client.get(url, headers=peer, params={"q": "驳回新版"}).json()["data"] == []
    for rid in invalid_ids:
        assert client.get(f"{url}/{rid}", headers=peer).status_code == 404
    for action in ("like", "favorite"):
        assert client.post(f"{url}/{invalid_ids[2]}/{action}", headers=peer).status_code == 404
    assert (
        client.get(f"{url}/{invalid_ids[2]}", headers=admin).json()["data"]["title"] == "驳回新版"
    )


def test_resource_search_excludes_ambiguous_snapshot_from_favorites(client):
    admin = headers(client)
    peer = register_friend(client, admin, "duplicate-reader@test.com", "历史收藏")
    snapshot = {
        "title": "公开旧版",
        "intro": "简介",
        "category": "数学",
        "url": "https://example.com/s/approved",
        "code": "ABC",
    }
    with client.app.state.session_factory() as db:
        row = Resource(
            user_id=1,
            title="作者新版",
            url="https://example.com/s/rejected",
            approved_snapshot=json.dumps(snapshot),
        )
        db.add(row)
        db.flush()
        rid = row.id
        db.commit()

    url = "/api/v1/resources"
    item = f"{url}/{rid}"
    assert client.post(f"{item}/favorite", headers=peer).json()["data"]["favorited"]
    [visible] = client.get(f"{url}/favorites", headers=peer).json()["data"]
    assert visible["title"] == "公开旧版" and visible["masked"]
    with client.app.state.session_factory() as db:
        # SQLite extracts the first title, PostgreSQL JSONB keeps the last.
        db.get(Resource, rid).approved_snapshot = '{"title":"被覆盖值",' + json.dumps(snapshot)[1:]
        db.commit()

    for term in ("被覆盖值", "公开旧版", "作者新版", ""):
        assert client.get(url, headers=peer, params={"q": term}).json()["data"] == []
    assert client.get(item, headers=peer).status_code == 404
    assert client.get(f"{url}/favorites", headers=peer).json()["data"] == []
    [state] = client.get(f"{url}/favorite-mirror", headers=peer).json()["data"]["items"]
    assert state["resourceId"] == rid and state["resource"] is None and not state["favorited"]
    assert client.put(f"{item}/favorite", headers=peer, json={"favorited": True}).status_code == 404
    assert client.post(f"{item}/like", headers=peer).status_code == 404
    assert client.get(item, headers=admin).json()["data"]["title"] == "作者新版"
