"""EXM-D02 纸笔答题稿。所有角色与时间均为合成数据。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

from app.tests.test_room_grants import pair
from app.tests.test_sync import headers

API = "/api/v1/v3/strict-exams"
START = {"attempt_id": "strict_exam_case_01", "year": 2026, "subject": "数学", "confirmed": True}
CMD = {"revision": 1, "action": "save", "command_id": "answer_saved_01", "answer": "第一题 A"}


def test_strict_deadline_isolation_and_freeze(client, monkeypatch):
    first, other, _ = pair(client)
    assert client.post(API, headers=first, json=START).is_success
    from app.modules.study.services import exam

    start = client.post(API, headers=first, json=START).json()["data"]
    path = API + "/" + START["attempt_id"]
    assert start["deadline"] - start["started_at"] == 10800000
    assert start["mode"] == "strict" and start["revision"] == 1
    assert client.post(API, headers=first, json={**START, "subject": "英语"}).status_code == 409
    assert client.get(API + "/latest", headers=other).json()["data"] is None
    assert client.post(path, headers=other, json=CMD).status_code == 404
    assert client.post(path, headers=first, json={**CMD, "action": "pause"}).status_code == 400
    payload = {"session_id": "ordinary", "device_id": "phone", "started_at": start["started_at"]}
    assert client.post("/api/v1/timer/start", headers=first, json=payload).status_code == 409
    assert client.post(path, headers=first, json=CMD).json()["data"]["revision"] == 2
    assert client.post(path, headers=first, json=CMD).json()["data"]["revision"] == 2
    assert client.post(path, headers=first, json={**CMD, "answer": "另一题"}).status_code == 409
    client.app.state.settings.ai_isolated_wallet_enabled = True
    for endpoint in ("quotes", "runs"):
        r = client.post(
            "/api/v1/ai/" + endpoint,
            headers=first,
            json={"model_id": str(uuid4()), "content": "解释这道题"},
        )
        assert r.status_code == 409 and r.json()["code"] == 40948
    now = exam.utcnow()
    monkeypatch.setattr(exam, "utcnow", lambda: now + timedelta(hours=3))
    from app.modules.study.routes import timer

    monkeypatch.setattr(timer, "utcnow", exam.utcnow)
    late = {
        **CMD,
        "command_id": "late_answer_01",
        "revision": 2,
        "action": "submit",
        "answer": "迟到内容",
    }
    assert client.post(path, headers=first, json=late).status_code == 409
    frozen = client.get(API + "/latest", headers=first).json()["data"]
    assert frozen["sealed_at"] == start["deadline"] and frozen["state"] == "expired"
    assert frozen["answer"] == CMD["answer"] and frozen["revision"] == 3
    assert client.post(API, headers=first, json=START).json()["data"]["revision"] == 3
    assert client.post("/api/v1/timer/start", headers=first, json=payload).is_success
    assert (
        client.post(
            API, headers=first, json={**START, "attempt_id": "strict_exam_case_02"}
        ).status_code
        == 409
    )


def test_strict_session_transfer_and_concurrent_submit(client):
    first = headers(client)
    assert client.post(API, headers=first, json=START).is_success
    path = API + "/" + START["attempt_id"]
    second = headers(client)
    assert client.get(API + "/latest", headers=second).json()["data"]["writable"] is False
    assert client.post(path, headers=second, json=CMD).status_code == 409
    transfer = {"action": "takeover", "command_id": "transfer_case_01", "revision": 1}
    assert client.post(path, headers=second, json=transfer).json()["data"]["revision"] == 2
    assert client.post(path, headers=first, json={**CMD, "revision": 2}).status_code == 409

    def submit(i):
        body = {
            **CMD,
            "command_id": f"submission_{i:03}",
            "action": "submit",
            "revision": 2,
            "answer": str(i),
        }
        return body, client.post(path, headers=second, json=body)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [1, 2]))
    assert sorted(res.status_code for _, res in results) == [200, 409]
    winner = next(body for body, res in results if res.is_success)
    sealed = client.post(path, headers=second, json=winner).json()["data"]
    assert sealed["state"] == "submitted" and sealed["revision"] == 3
    assert sealed["answer"] == winner["answer"] and sealed["sealed_at"] <= sealed["deadline"]


def test_sealed_history_cannot_bypass_current_attempt(client, monkeypatch):
    from app.modules.study.services import exam

    me, other, _ = pair(client)
    now = exam.utcnow()
    monkeypatch.setattr(exam, "utcnow", lambda: now)
    first = START["attempt_id"]
    submit = {**CMD, "action": "submit"}
    assert client.post(API, headers=me, json=START).is_success
    assert client.post(API + "/" + first, headers=me, json=submit).is_success
    now -= timedelta(seconds=30)
    second = {**START, "attempt_id": first + "_2"}
    assert client.post(API, headers=me, json=second).is_success
    assert (
        client.get(API + "/latest", headers=me).json()["data"]["attempt_id"] == second["attempt_id"]
    )
    assert (
        client.post(API, headers=me, json={**START, "attempt_id": first + "_3"}).status_code == 409
    )
    path = API + "/history"
    for url in (path, path + "/" + first):
        assert client.get(url, headers=me).status_code == 409
    assert client.post(API, headers=me, json=START).status_code == 409
    assert client.post(API + "/" + first, headers=me, json=submit).status_code == 409
    now += timedelta(hours=3)
    history = client.get(path, headers=me)
    assert history.headers["cache-control"] == "no-store"
    entries = history.json()["data"]
    assert [x["state"] for x in entries] == ["expired", "submitted"]
    assert all("answer" not in x and "writer" not in x for x in entries)
    detail = client.get(path + "/" + first, headers=me)
    assert detail.headers["cache-control"] == "no-store"
    assert detail.json()["data"]["answer"] == CMD["answer"]
    assert not detail.json()["data"]["writable"]
    assert client.get(path, headers=other).json()["data"] == []
    assert client.get(path + "/" + first, headers=other).status_code == 404


def test_long_answer_exact_cutoff_after_relogin(client, monkeypatch):
    """受控服务时钟覆盖截止等号。没有真实等待三小时。"""
    from app.modules.study.services import exam

    now = exam.utcnow()
    monkeypatch.setattr(exam, "utcnow", lambda: now)
    me = headers(client)
    start = client.post(API, headers=me, json=START).json()["data"]
    path = API + "/" + start["attempt_id"]
    text = "1." + "甲乙丙丁" * 2304
    assert len(text) == 9218
    assert client.post(path, headers=me, json=CMD | {"answer": text}).is_success
    now += timedelta(minutes=178)
    second = headers(client)
    restored = client.get(API + "/latest", headers=second).json()["data"]
    assert restored["deadline"] == start["deadline"] == restored["server_now"] + 120000
    assert restored["answer"] == text and restored["revision"] == 2 and not restored["writable"]
    transfer = {"action": "takeover", "command_id": "long_transfer_01", "revision": 2}
    resumed = client.post(path, headers=second, json=transfer).json()["data"]
    assert resumed["answer"] == text and resumed["revision"] == 3 and resumed["writable"]
    assert resumed["deadline"] == start["deadline"]
    now += timedelta(minutes=2)
    for action in ("save", "submit"):
        late = dict(CMD, action=action, revision=3, command_id=uuid4().hex, answer="迟交内容")
        assert client.post(path, headers=second, json=late).status_code == 409
    frozen = client.get(API + "/latest", headers=second).json()["data"]
    assert frozen["state"] == "expired" and not frozen["writable"]
    assert frozen["server_now"] == frozen["sealed_at"] == start["deadline"]
    assert frozen["answer"] == text and frozen["revision"] == 4
    assert client.get(API + "/latest", headers=me).json()["data"] == frozen
