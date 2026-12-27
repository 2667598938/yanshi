"""错题与当前版本卡片共享到期时间线，不改变任一轮次。"""

from app.modules.study.services import repetition
from app.tests.test_cloze_review import BASE, SOURCE, setup_card
from app.tests.test_group_v1 import push

QUEUE = "/api/v1/v3/reviews/due"


def test_mixed_due_queue_is_scoped_current_and_stable(client, monkeypatch):
    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h, peer, url, stamp, body = setup_card(client)
    first = client.post(
        url + "/enroll", headers=h, json=stamp | {"confirmed": True, "rule": "all_independent"}
    ).json()["data"]
    question = {
        "type": "mistake",
        "subjectId": "math",
        "content": "到期问题",
        "analysis": "私人解析",
        "stage": 0,
        "nextReviewAt": first["due_at"],
        "mastered": 0,
        "history": [],
    }
    push(
        client,
        h,
        [
            question | {"id": "mix"},
            question | {"id": "future", "nextReviewAt": first["due_at"] + 100},
        ],
    )
    assert client.get(QUEUE).status_code == 401
    assert client.get(QUEUE, headers=h).json()["data"]["total"] == 0
    now = first["due_at"]
    assert client.get(QUEUE, headers=peer).json()["data"]["total"] == 0

    def read(params):
        res = client.get(QUEUE, headers=h, params=params)
        assert res.is_success and "私人解析" not in res.text and "甲" not in res.text
        assert res.headers.get("cache-control") == "no-store"
        return res.json()["data"]

    first_page = read({"limit": 1})
    assert first_page["total"] == 2 and first_page["server_time"] == now
    (card,) = first_page["items"]
    assert card["kind"] == "cloze" and card["occurrence"] == first["occurrence"]
    assert card["version"] == 1 and card["created_at"] == stamp["created_at"]
    assert "answer" not in card
    next_page = read({"limit": 1, "after": first_page["next"]})
    (item,) = next_page["items"]
    assert item["kind"] == "mistake" and item["id"] == "mix" and item["revision"] == 1
    assert next_page["next"] is None
    assert client.get(QUEUE, headers=h, params={"after": "bad"}).status_code == 400
    assert read({"limit": 1}) == first_page
    assert client.put(
        f"{BASE}/{card['id']}/blanks", headers=h, json=SOURCE | {"expected": 1}
    ).is_success
    assert read({})["items"] == [item]
    assert (
        client.post(
            url, headers=h, json=body | {"mode": "scheduled", "occurrence": card["occurrence"]}
        ).status_code
        == 409
    )


def test_queue_excludes_future_numeric_rows_before_decoding(client, monkeypatch):
    import json

    from sqlalchemy import insert

    from app.models import LearningRecord
    from app.tests.test_sync import headers

    now = 1780000000000
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    h = headers(client)
    original = repetition.due_ms
    seen = []

    def track(row):
        seen.append(row.get("nextReviewAt"))
        return original(row)

    monkeypatch.setattr(repetition, "due_ms", track)
    stamps = ["2024-01-01"] + [now - 30] * 130 + [now + 1] * 500
    with client.app.state.session_factory.begin() as db:
        db.execute(
            insert(LearningRecord),
            [
                {
                    "user_id": 1,
                    "id": f"q{i:04d}",
                    "body": json.dumps(
                        dict(
                            type="mistake",
                            stage=0,
                            content="复习",
                            nextReviewAt=stamp,
                            mastered=0,
                            reviewPaused=i == 2,
                        )
                    ),
                }
                for i, stamp in enumerate(stamps)
            ],
        )
    ids = []
    params = {"limit": 50}
    for _ in range(3):
        row = client.get(QUEUE, params=params, headers=h).json()["data"]
        assert row["total"] == 130
        ids.extend(x["id"] for x in row["items"])
        params["after"] = row["next"]
    assert params["after"] is None
    assert ids == [f"q{i:04d}" for i in range(131) if i != 2]
    assert now + 1 not in seen
    assert seen.count("2024-01-01") == 3
