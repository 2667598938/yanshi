from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import delete, select

from app.models import DeletedBuiltinSchool, School, User
from app.tests.test_attachment import register_friend, upload
from app.tests.test_group_v1 import headers


def test_builtin_catalog_has_twelve_schools_with_five_pending(client):
    owner = headers(client)
    rows = client.get("/api/v1/schools", headers=owner).json()["data"]
    assert [r["key"] for r in rows] == [
        "tsinghua",
        "pku",
        "nju",
        "fudan",
        "sjtu",
        "ustc",
        "zju",
        "njust",
        "qqu",
        "csu",
        "seu",
        "buaa",
    ]
    pending = {r["key"] for r in rows if r["assets_pending"]}
    assert pending == {"njust", "qqu", "csu", "seu", "buaa"}
    by_key = {r["key"]: r for r in rows}
    # 原型简称“交大”，系统保留已存口径“上交”，不动已存数据。
    assert by_key["sjtu"]["short"] == "上交"
    assert by_key["njust"]["name"] == "南京理工大学"
    assert by_key["njust"]["short"] == "南理工"
    assert by_key["buaa"]["name"] == "北京航空航天大学"


def test_old_account_backfilled_but_deleted_builtin_stays_deleted(client):
    owner = headers(client)
    assert len(client.get("/api/v1/schools", headers=owner).json()["data"]) == 12
    session_factory = client.app.state.session_factory
    with session_factory() as db:
        user_id = db.scalar(select(User.id).where(User.email == "admin@test.com"))
        # 模拟“扩充前的老账号”：本人目录里没有 5 所新校，且没有删除登记。
        db.execute(
            delete(School).where(
                School.owner_id == user_id,
                School.key.in_(["njust", "qqu", "csu", "seu", "buaa"]),
            )
        )
        db.commit()
    rows = client.get("/api/v1/schools", headers=owner).json()["data"]
    assert len(rows) == 12  # 5 所新校补发回来
    assert client.delete("/api/v1/schools/fudan", headers=owner).status_code == 200
    with session_factory() as db:
        user_id = db.scalar(select(User.id).where(User.email == "admin@test.com"))
        assert db.get(DeletedBuiltinSchool, (user_id, "fudan")) is not None
    rows = client.get("/api/v1/schools", headers=owner).json()["data"]
    keys = {r["key"] for r in rows}
    assert "fudan" not in keys  # 主动删过的内置院校不复活
    assert len(rows) == 11


def test_custom_school_and_dream_choice_survive_backfill(client):
    owner = headers(client)
    created = client.post(
        "/api/v1/schools",
        headers=owner,
        json={
            "key": "my-uni",
            "name": "我的大学",
        },
    )
    assert created.status_code == 200, created.text
    rows = client.get("/api/v1/schools", headers=owner).json()["data"]
    assert {r["key"] for r in rows} >= {"my-uni", "fudan", "njust"}
    assert len(rows) == 13  # 12 内置 + 1 自建
    assert client.get("/api/v1/schools/my-uni", headers=owner).json()["data"]["name"] == "我的大学"


def test_album_appends_are_atomic_and_retries_do_not_duplicate(client):
    owner = headers(client)
    path = "/api/v1/schools/album-test"
    images = [
        upload(client, "/api/v1/attachments/image", owner, "school").json()["data"]["key"]
        for _ in range(3)
    ]
    created = client.post(
        "/api/v1/schools",
        headers=owner,
        json={
            "key": "album-test",
            "name": "相册学校",
            "album_keys": images[:1],
            "info": {"city": "上海"},
        },
    )
    assert created.status_code == 200, created.text
    barrier = Barrier(2, timeout=10)

    def append(image):
        barrier.wait()
        return client.post(f"{path}/album", headers=owner, json={"album_keys": [image]})

    with ThreadPoolExecutor(max_workers=2) as executor:
        for response in executor.map(append, images[1:]):
            assert response.status_code == 200, response.text

    saved = client.get(path, headers=owner).json()["data"]
    assert len(saved["album_keys"]) == 3
    assert saved["album_keys"][0] == images[0]
    assert set(saved["album_keys"]) == set(images)
    assert saved["info"] == {"city": "上海"}

    retried = client.post(
        f"{path}/album", headers=owner, json={"album_keys": [images[1], images[1]]}
    )
    assert retried.status_code == 200, retried.text
    assert retried.json()["data"] == saved

    stale = client.put(
        path,
        headers=owner,
        json={
            "album_keys": images[:1],
            "expected_updated_at": created.json()["data"]["updated_at"],
        },
    )
    assert stale.status_code == 409
    assert client.get(path, headers=owner).json()["data"] == saved

    edited = client.put(
        path,
        headers=owner,
        json={
            "album_keys": images[1:],
            "expected_updated_at": saved["updated_at"],
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["data"]["album_keys"] == images[1:]


def test_album_append_only_accepts_accessible_school_attachments(client):
    owner = headers(client)
    peer = register_friend(client, owner, "album-peer@test.com", "相册同学")
    school = client.post(
        "/api/v1/schools", headers=owner, json={"key": "album-test", "name": "本人院校"}
    )
    assert school.status_code == 200, school.text
    path = "/api/v1/schools/album-test/album"
    peer_image = upload(client, "/api/v1/attachments/image", peer, "school").json()["data"]["key"]
    wrong_type = upload(client, "/api/v1/attachments/image", owner, "mistake").json()["data"]["key"]

    assert client.post(path, headers=peer, json={"album_keys": [peer_image]}).status_code == 404
    assert client.post(path, headers=owner, json={"album_keys": [peer_image]}).status_code == 400
    assert client.post(path, headers=owner, json={"album_keys": [wrong_type]}).status_code == 400
    assert (
        client.get("/api/v1/schools/album-test", headers=owner).json()["data"]["album_keys"] == []
    )
