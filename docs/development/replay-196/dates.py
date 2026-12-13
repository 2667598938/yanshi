"""Replay both initialization orders in a temporary server export, using its own fixtures."""

import json
from pathlib import Path

import pytest

from app.tests.test_group_v1 import push
from app.tests.test_onboarding_register import _register


@pytest.mark.parametrize("first", ["nodes", "profile"])
def test_date_order(client, first):
    assert client.app.state.engine.url.get_backend_name() == "sqlite"
    data = _register(client, f"date-{first}@test.com")
    assert data["user"]["exam_date"] is None
    headers = {"Authorization": "Bearer " + data["access_token"]}

    def get(route):
        response = client.get("/api/v1/" + route, headers=headers)
        assert response.status_code == 200
        return response.json()["data"]

    custom = dict(node_name="模拟考", target_date="2028-05-01", show_on_home=True, custom_msg="保留")
    push(client, headers, [{"type": "timeNode", "id": "custom-node", "value": custom}])
    before = get("time-nodes") if first == "nodes" else None
    assert get("auth/me")["exam_date"] is None
    personal = "2028-12-23"
    push(client, headers, [{"type": "profile", "id": "profile", "key": "profile", "value": {"exam_date": personal}}])
    assert get("auth/me")["exam_date"] == personal
    rows = get("time-nodes")
    by_id = {row["id"]: row for row in rows}
    assert len(rows) == len(by_id) == 3
    assert by_id["custom-node"] == {"id": "custom-node", "_rev": 1, **custom}
    if before is not None:
        assert by_id == {row["id"]: row for row in before}
    exam, score = ("2027-12-25", "2028-02-20") if before else (personal, "2029-02-20")
    assert by_id["time-node-exam"]["target_date"] == exam
    assert by_id["time-node-score"]["target_date"] == score
    with Path(f"{first}-first.json").open("x", encoding="utf-8") as out:
        json.dump({"personal": personal, "rows": rows}, out)
