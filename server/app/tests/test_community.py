"""社区：动态、二级评论、励志区审核。"""

from app.tests.conftest import login
from app.tests.member_fixtures import synthetic_member

ADMIN = {"email": "admin@test.com", "password": "Admin2028"}


def h(token):
    return {"Authorization": "Bearer " + token}


def make_member(client, ah, email, name):
    r = synthetic_member(
        client,
        {"email": email, "nickname": name, "password": "Friend2028"},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


def test_post_and_comment_rate_limit(client):
    """开放注册后必须限流：单账号不能无限发帖或刷评论。"""
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "spam@test.com", "刷屏者")
    ph = h(login(client, "spam@test.com", "Friend2028")["access_token"])

    for i in range(5):
        r = client.post("/api/v1/posts", headers=ph, json={"content": f"第{i}条动态"})
        assert r.status_code == 200, r.text
    assert (
        client.post("/api/v1/posts", headers=ph, json={"content": "第六条动态"}).status_code == 429
    )

    pid = client.get("/api/v1/posts", headers=ph).json()["data"][0]["id"]
    for i in range(20):
        r = client.post(f"/api/v1/posts/{pid}/comments", headers=ph, json={"content": f"评论{i}"})
        assert r.status_code == 200, r.text
    assert (
        client.post(
            f"/api/v1/posts/{pid}/comments", headers=ph, json={"content": "第21条评论"}
        ).status_code
        == 429
    )


def test_posts_and_nested_comments(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "post1@test.com", "帖主")
    make_member(client, ah, "post2@test.com", "回复者")
    p1 = h(login(client, "post1@test.com", "Friend2028")["access_token"])
    p2 = h(login(client, "post2@test.com", "Friend2028")["access_token"])

    post = client.post(
        "/api/v1/posts", headers=p1, json={"content": "今天线代终于通了，记录一下。"}
    )
    assert post.status_code == 200, post.text
    pid = post.json()["data"]["id"]

    feed = client.get("/api/v1/posts", headers=p2).json()["data"]
    assert any(x["id"] == pid for x in feed)

    c1 = client.post(
        f"/api/v1/posts/{pid}/comments", headers=p2, json={"content": "恭喜，求笔记"}
    ).json()["data"]
    # 回复一级评论
    c2 = client.post(
        f"/api/v1/posts/{pid}/comments",
        headers=p1,
        json={"content": "发你了", "parent_id": c1["id"]},
    ).json()["data"]
    assert c2["parent_id"] == c1["id"]
    # 回复二级评论：仍挂在父级下，最多两层
    c3 = client.post(
        f"/api/v1/posts/{pid}/comments",
        headers=p2,
        json={"content": "收到，谢谢", "parent_id": c2["id"]},
    ).json()["data"]
    assert c3["parent_id"] == c1["id"]
    assert c3["reply_to"] == "帖主"

    comments = client.get(f"/api/v1/posts/{pid}/comments", headers=p1).json()["data"]
    assert len(comments) == 3

    # 删除父评论 → 子回复一并隐藏
    assert client.delete(f"/api/v1/comments/{c1['id']}", headers=p2).status_code == 200
    left = client.get(f"/api/v1/posts/{pid}/comments", headers=p1).json()["data"]
    assert all(x["id"] != c1["id"] and x["parent_id"] != c1["id"] for x in left)

    # 管理员删除帖子 → 作者收到消息
    assert (
        client.delete(
            f"/api/v1/posts/{pid}", headers=ah, params={"reason": "内容违规删除"}
        ).status_code
        == 200
    )
    msgs = client.get("/api/v1/messages", headers=p1).json()["data"]
    assert any("帖子" in m["title"] for m in msgs)
    assert client.get(f"/api/v1/posts/{pid}", headers=p1).status_code == 404


def test_inspiration_author_withdraw_and_admin_takedown_leave_public_pool(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "insp-withdraw@test.com", "励志作者")
    user = h(login(client, "insp-withdraw@test.com", "Friend2028")["access_token"])

    first = client.post(
        "/api/v1/inspirations", headers=user, json={"content": "撤回测试文案", "image_key": ""}
    )
    assert first.status_code == 200, first.text
    iid = first.json()["data"]["id"]
    assert (
        client.post(
            f"/api/v1/admin/inspirations/{iid}/review",
            headers=ah,
            json={"action": "approve", "note": ""},
        ).status_code
        == 200
    )
    assert any(x["id"] == iid for x in client.get("/api/v1/inspirations").json()["data"])
    assert any(x["id"] == iid for x in client.get("/api/v1/inspirations/bullets").json()["data"])

    assert (
        client.post(
            f"/api/v1/inspirations/{iid}/withdraw", headers=user, json={"note": "发错了"}
        ).status_code
        == 200
    )
    assert not any(x["id"] == iid for x in client.get("/api/v1/inspirations").json()["data"])
    assert not any(
        x["id"] == iid for x in client.get("/api/v1/inspirations/bullets").json()["data"]
    )
    mine = client.get("/api/v1/inspirations/mine", headers=user).json()["data"]
    assert next(x for x in mine if x["id"] == iid)["status"] == "withdrawn"

    second = client.post(
        "/api/v1/inspirations", headers=user, json={"content": "下架测试文案", "image_key": ""}
    ).json()["data"]
    assert (
        client.post(
            f"/api/v1/admin/inspirations/{second['id']}/review",
            headers=ah,
            json={"action": "approve", "note": ""},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/admin/inspirations/{second['id']}/takedown", headers=ah, json={"note": "短"}
        ).status_code
        == 400
    )
    taken = client.post(
        f"/api/v1/admin/inspirations/{second['id']}/takedown",
        headers=ah,
        json={"note": "内容不再适合公开展示"},
    )
    assert taken.status_code == 200, taken.text
    assert taken.json()["data"]["status"] == "taken_down"
    assert not any(
        x["id"] == second["id"] for x in client.get("/api/v1/inspirations").json()["data"]
    )
    assert not any(
        x["id"] == second["id"] for x in client.get("/api/v1/inspirations/bullets").json()["data"]
    )
    msgs = client.get("/api/v1/messages", headers=user).json()["data"]
    assert any("下架" in m["title"] for m in msgs)

    # 其他成员不能撤回；管理员也不能对未通过内容下架
    make_member(client, ah, "insp-other@test.com", "路人")
    other = h(login(client, "insp-other@test.com", "Friend2028")["access_token"])
    assert (
        client.post(
            f"/api/v1/inspirations/{second['id']}/withdraw", headers=other, json={"note": ""}
        ).status_code
        == 404
    )


def test_admin_delete_requires_reason(client):
    """管理员删除他人内容必须填写原因；作者自删不受限。"""
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "reason1@test.com", "被删作者")
    make_member(client, ah, "reason2@test.com", "评论作者")
    p1 = h(login(client, "reason1@test.com", "Friend2028")["access_token"])
    p2 = h(login(client, "reason2@test.com", "Friend2028")["access_token"])

    pid = client.post("/api/v1/posts", headers=p1, json={"content": "先留着"}).json()["data"]["id"]
    cid = client.post(
        f"/api/v1/posts/{pid}/comments", headers=p2, json={"content": "一条评论"}
    ).json()["data"]["id"]

    # 管理员无原因删帖 / 删评论都被拒，内容仍在
    r = client.delete(f"/api/v1/posts/{pid}", headers=ah)
    assert r.status_code == 400 and r.json()["code"] == 40001
    assert client.get(f"/api/v1/posts/{pid}", headers=p1).status_code == 200
    r = client.delete(f"/api/v1/comments/{cid}", headers=ah)
    assert r.status_code == 400 and r.json()["code"] == 40001

    # 填原因后删除成功，作者收到含原因的站内消息
    assert (
        client.delete(
            f"/api/v1/comments/{cid}", headers=ah, params={"reason": "评论含广告"}
        ).status_code
        == 200
    )
    msgs = client.get("/api/v1/messages", headers=p2).json()["data"]
    assert any("评论" in m["title"] and "评论含广告" in m["content"] for m in msgs)
    assert (
        client.delete(
            f"/api/v1/posts/{pid}", headers=ah, params={"reason": "内容违规删除"}
        ).status_code
        == 200
    )
    msgs = client.get("/api/v1/messages", headers=p1).json()["data"]
    assert any("帖子" in m["title"] and "内容违规" in m["content"] for m in msgs)

    # 作者自删不需要原因
    own = client.post("/api/v1/posts", headers=p1, json={"content": "自己删"}).json()["data"]["id"]
    assert client.delete(f"/api/v1/posts/{own}", headers=p1).status_code == 200


def test_offline_post_client_id_is_idempotent(client):
    """离线发帖重试：同一 client_id 只落一条。"""
    admin = login(client, **ADMIN)
    make_member(client, h(admin["access_token"]), "offline1@test.com", "离线发帖")
    ph = h(login(client, "offline1@test.com", "Friend2028")["access_token"])

    payload = {"content": "离线写的动态，联网后自动上传。", "client_id": "p-offline-001"}
    first = client.post("/api/v1/posts", headers=ph, json=payload)
    assert first.status_code == 200, first.text
    pid = first.json()["data"]["id"]
    again = client.post("/api/v1/posts", headers=ph, json=payload)
    assert again.json()["data"]["id"] == pid

    feed = client.get("/api/v1/posts", headers=ph).json()["data"]
    assert [x["id"] for x in feed].count(pid) == 1


def test_inspiration_submit_and_review(client):
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "insp@test.com", "投稿者")
    sh = h(login(client, "insp@test.com", "Friend2028")["access_token"])

    created = client.post(
        "/api/v1/inspirations", headers=sh, json={"content": "大雪深埋，静候春来。"}
    )
    assert created.status_code == 200, created.text
    iid = created.json()["data"]["id"]

    # 审核前公开列表看不到
    public = client.get("/api/v1/inspirations").json()["data"]
    assert all(x["id"] != iid for x in public)

    pending = client.get("/api/v1/admin/inspirations", headers=ah).json()["data"]
    assert any(x["id"] == iid for x in pending)

    reviewed = client.post(
        f"/api/v1/admin/inspirations/{iid}/review",
        headers=ah,
        json={"action": "approve", "note": ""},
    )
    assert reviewed.status_code == 200, reviewed.text

    public2 = client.get("/api/v1/inspirations").json()["data"]
    assert any(x["id"] == iid for x in public2)
    msgs = client.get("/api/v1/messages", headers=sh).json()["data"]
    assert any("励志" in m["title"] for m in msgs)


def test_admin_delete_with_literal_undefined_revision_is_rejected(client):
    """前端曾把未传的 revision 拼成字符串 "undefined" 发出，后端 int 校验失败 → 400。
    后端拒绝垃圾值是对的；前端修完后不应再发出该参数（见 web/tests/http-query.test.js）。"""
    admin = login(client, **ADMIN)
    ah = h(admin["access_token"])
    make_member(client, ah, "undef1@test.com", "被删作者")
    p1 = h(login(client, "undef1@test.com", "Friend2028")["access_token"])
    pid = client.post("/api/v1/posts", headers=p1, json={"content": "先留着"}).json()["data"]["id"]
    r = client.delete(
        f"/api/v1/posts/{pid}",
        headers=ah,
        params={"reason": "内容违规删除", "expected_revision": "undefined"},
    )
    assert r.status_code == 400 and r.json()["code"] == 40001
    assert client.get(f"/api/v1/posts/{pid}", headers=p1).status_code == 200
