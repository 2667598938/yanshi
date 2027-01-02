from app.tests.test_onboarding_register import _register


def test_time_nodes_only_decode_live_nodes_for_current_user(client, monkeypatch):
    import json
    from types import SimpleNamespace

    from app.routers import time_nodes
    from app.tests.test_group_v1 import push

    def register(name):
        result = _register(client, name + "@test.com")
        return {"Authorization": "Bearer " + result["access_token"]}

    owner = register("node-owner")
    other = register("node-other")
    value = dict(node_name="复习", target_date="2030-01-01", show_on_home=True, custom_msg="")
    node = dict(id="keep", type="timeNode", value=value)
    push(client, other, [node])
    push(client, owner, [node, dict(node, id="remove")])
    push(client, owner, [dict(id=f"task-{i}", type="task", title="数学") for i in range(40)])
    assert client.post(
        "/api/v1/sync/commands",
        headers=owner,
        json={
            "operationId": "remove-one-node",
            "changes": [{"id": "remove", "expectedRevision": 1, "record": None}],
        },
    ).is_success

    decoded = []

    def decode(body):
        record = json.loads(body)
        decoded.append(record["id"])
        return record

    monkeypatch.setattr(time_nodes, "json", SimpleNamespace(loads=decode))
    result = client.get("/api/v1/time-nodes", headers=owner).json()["data"]
    assert result == [dict(id="keep", _rev=1, **value)]
    assert decoded == ["keep"]
