"""Custom mistake labels may not mask preset reasons or cross user boundaries."""


def test_error_type_preset_collisions_and_foreign_edits(client):
    from app.tests.test_room_sharing import account, admin

    owner = admin(client)
    _, one = account(client, owner, 1)
    _, two = account(client, owner, 2)
    base = "/api/v1/mistake/error-types"
    for name in [" 计算失误 ", "concept"]:
        assert client.post(base, headers=one, json={"name": name}).status_code == 409
    name = {"name": "量纲分析"}
    first = client.post(base, headers=one, json=name).json()["data"]
    url = f"{base}/{first['id']}"
    assert client.post(base, headers=two, json=name).status_code == 200
    assert client.put(url, headers=two, json={"name": "外部修改"}).status_code == 404
    assert client.delete(url, headers=two).status_code == 404
    assert client.put(url, headers=one, json={"name": "calc"}).status_code == 409
    assert client.get(base, headers=one).json()["data"]["custom"] == [first]


def test_concurrent_creations_share_the_last_slot(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.models import UserErrorType
    from app.tests.test_room_sharing import account, admin

    uid, headers = account(client, admin(client), 1)
    base = "/api/v1/mistake/error-types"
    with client.app.state.session_factory() as db:
        db.add_all(UserErrorType(user_id=uid, name=f"已有{i}") for i in range(29))
        db.commit()
    start = Barrier(2)

    def add(name):
        start.wait(timeout=10)
        return client.post(base, headers=headers, json={"name": name})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(add, ["末项甲", "末项乙"]))
    assert sorted(response.status_code for response in results) == [200, 400]
    items = client.get(base, headers=headers).json()["data"]["custom"]
    assert len(items) == 30
    assert items[-1] == next(r.json()["data"] for r in results if r.is_success)


def test_old_version_cannot_rename_or_remove_new_label(client):
    from app.tests.test_room_sharing import account, admin

    owner = admin(client)
    _, one = account(client, owner, 1)
    _, two = account(client, owner, 2)
    base = "/api/v1/mistake/error-types"
    original = client.post(base, headers=one, json={"name": "忘记进位"}).json()["data"]
    assert client.get(base, headers=one).json()["data"]["custom"] == [original]
    url = f"{base}/{original['id']}"
    stale = {"expected_version": original["version"]}
    updated = client.put(url, headers=one, params=stale, json={"name": "遗漏进位"})
    assert updated.is_success
    latest = updated.json()["data"]
    assert latest["version"] != original["version"]
    assert client.delete(url, headers=two, params=stale).status_code == 404
    assert client.delete(url, headers=one, params=stale).status_code == 409
    assert client.put(url, headers=one, params=stale, json={"name": "旧稿"}).status_code == 409
    assert client.get(base, headers=one).json()["data"]["custom"] == [latest]
    assert client.delete(
        url, headers=one, params={"expected_version": latest["version"]}
    ).is_success


def test_concurrent_renames_only_update_the_displayed_version(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.tests.test_room_sharing import account, admin

    _, headers = account(client, admin(client), 1)
    base = "/api/v1/mistake/error-types"
    original = client.post(base, headers=headers, json={"name": "原名称"}).json()["data"]
    start = Barrier(2)

    def rename(name):
        start.wait(timeout=10)
        return client.put(
            f"{base}/{original['id']}",
            headers=headers,
            params={"expected_version": original["version"]},
            json={"name": name},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(rename, ["新名甲", "新名乙"]))
    assert sorted(response.status_code for response in results) == [200, 409]
    items = client.get(base, headers=headers).json()["data"]["custom"]
    assert items == [next(r.json()["data"] for r in results if r.is_success)]
