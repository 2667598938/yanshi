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
