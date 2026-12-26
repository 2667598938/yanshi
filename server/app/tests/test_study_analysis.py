import pytest

from app.models.v3 import PaperScore
from app.modules.study.services.repetition import now_ms
from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_preferences import write
from app.tests.test_room import session_record

PAPERS = "/api/v1/v3/paper-scores"
REPORT = "/api/v1/v3/study-analysis"


def test_mock_requires_own_nonconflicting_timer_and_uses_actual_duration(client):
    me = headers(client)
    other = register_friend(client, me, "mock-owner@test.com", "另一账号")
    paper = {
        "year": 2025,
        "subject": "数学",
        "score": 109,
        "total_score": 150,
        "elapsed_min": 1,
        "mock_session_id": "mock",
    }
    session = dict(session_record("mock", 9300), plannedMin=180, learningContent="2025 年真题模考")
    push(client, me, [session])
    assert client.post(PAPERS, headers=other, json=paper).status_code == 404
    assert client.post(PAPERS, headers=me, json=dict(paper, year=2024)).status_code == 400
    assert client.post(PAPERS, headers=me, json=dict(paper, subject="政治")).status_code == 400
    saved = client.post(PAPERS, headers=me, json=paper)
    assert saved.status_code == 200, saved.text
    assert saved.json()["data"]["elapsed_min"] == 155
    assert client.post(PAPERS, headers=me, json=dict(paper, attempt=2)).status_code == 409
    assert client.get(PAPERS, headers=me).json()["data"][0]["mock_session_id"] == "mock"
    push(client, other, [session, dict(session, id="overlap")])
    assert client.post(PAPERS, headers=other, json=paper).status_code == 409


def test_report_separates_scales_accounts_and_retired_weak_points(client):
    me = headers(client)
    other = register_friend(client, me, "analysis-owner@test.com", "第二账号")
    target = {"id": "math", "target": 125, "total": 150}
    assert write(client, me, "preferences", {"examPlan": {"subjects": [target]}}).status_code == 200
    paper = {"year": 2025, "subject": "数学", "score": 98, "total_score": 150, "weak_point": "换元"}
    for attempt in [
        paper,
        dict(paper, year=2024, score=93),
        dict(paper, attempt=2, score=110),
        dict(paper, attempt=3, score=77, total_score=100, weak_point=None),
        dict(paper, attempt=4, total_score=None, weak_point=None),
        dict(paper, subject="英语", score=50, total_score=100, weak_point="阅读"),
    ]:
        assert client.post(PAPERS, headers=me, json=attempt).status_code == 200
    row = {
        "type": "mistake",
        "id": "m1",
        "subjectId": "math",
        "chapter": "换元",
        "stage": 7,
        "nextReviewAt": now_ms() - 1000,
        "history": [{"remembered": False}],
    }
    push(client, me, [row])
    assert client.get(REPORT, headers=other).json()["data"]["scores"] == []
    assert client.get(REPORT, headers=other).json()["data"]["weak_points"] == []
    report = client.get(REPORT, headers=me).json()["data"]
    assert report["scores_total"] == 4
    groups = {(g["subject"], g["total_score"]): g for g in report["scores"]}
    maths = groups["数学", 150]
    assert maths["average_score"] == 100.33 and maths["attempts"] == 3
    assert (maths["retest_delta"], maths["gap"], maths["latest_percent"]) == (12, 15, 73.33)
    assert groups["数学", 100]["target"] is None
    assert groups["数学", None]["average_score"] is None
    assert groups["数学", None]["retest_delta"] is None
    point = report["weak_points"][0]
    assert (point["chapter"], point["due"], point["forgotten"], point["paper_count"]) == (
        "换元",
        1,
        1,
        3,
    )
    assert (
        client.post(
            "/api/v1/v3/mistakes/review",
            headers=me,
            json={
                "operation_id": "mastered",
                "mistake_id": "m1",
                "expected_revision": 1,
                "remembered": True,
            },
        ).status_code
        == 200
    )
    refreshed = client.get(REPORT, headers=me).json()["data"]
    assert [p["chapter"] for p in refreshed["weak_points"]] == ["阅读"]
    assert refreshed["scores_total"] == 4


def test_analysis_uses_all_attempts_but_never_guesses_duplicate_subject_ids(client):
    me = headers(client)
    push(client, me, [{"type": "subject", "name": "英语", "id": name} for name in ("a", "b")])
    assert (
        write(
            client,
            me,
            "preferences",
            {"examPlan": {"subjects": [{"id": "a", "target": 80, "total": 100}]}},
        ).status_code
        == 200
    )
    with client.app.state.session_factory.begin() as db:
        db.add_all(
            PaperScore(user_id=1, subject="英语", year=2025, attempt=i, score=70, total_score=100)
            for i in range(1, 503)
        )
    group = client.get(REPORT + "?limit=1", headers=me).json()["data"]["scores"][0]
    assert group["attempts"] == 502 and group["subject_id"] is None and group["gap"] is None
    assert client.get(REPORT + "?limit=1&offset=1", headers=me).json()["data"]["scores"] == []


@pytest.mark.parametrize("keep", ["original-mock", "second-timer"])
def test_late_overlap_does_not_rewrite_paper_snapshot(client, keep):
    admin = headers(client)
    me = register_friend(client, admin, "retake@test.invalid", "模考复验")
    paper = {
        "year": 2025,
        "subject": "数学",
        "score": 109,
        "total_score": 150,
        "elapsed_min": 1,
        "mock_session_id": "original-mock",
    }
    session = dict(
        session_record("original-mock", 9300), plannedMin=180, learningContent="2025 年真题模考"
    )
    push(client, me, [session])
    assert client.post(PAPERS, headers=me, json=paper).status_code == 200
    before = client.get(PAPERS, headers=me).json()["data"]
    assert len(before) == 1 and before[0]["elapsed_min"] == 155
    assert before[0]["mock_session_id"] == session["id"]

    push(client, me, [dict(session, id="second-timer")])
    groups = client.get("/api/v1/timer/conflicts", headers=me).json()["data"]["groups"]
    assert len(groups) == 1 and len(groups[0]["items"]) == 2
    assert client.get(PAPERS, headers=me).json()["data"] == before
    retake = dict(paper, attempt=2, mock_session_id="second-timer")
    assert client.post(PAPERS, headers=me, json=retake).status_code == 409
    body = {
        "group_id": groups[0]["id"],
        "confirmed": True,
        "keep_ids": [keep],
        "versions": {item["id"]: item["revision"] for item in groups[0]["items"]},
    }
    assert client.post("/api/v1/timer/resolve", headers=me, json=body).status_code == 200
    assert client.post("/api/v1/timer/resolve", headers=me, json=body).status_code == 409
    assert client.get("/api/v1/timer/conflicts", headers=me).json()["data"]["groups"] == []
    assert client.get(PAPERS, headers=admin).json()["data"] == []
    # The original session is either already used or tombstoned. Neither permits a new link.
    again = client.post(PAPERS, headers=me, json=dict(paper, attempt=2))
    assert again.status_code == (409 if keep == "original-mock" else 404)
    assert client.get(PAPERS, headers=me).json()["data"] == before


def test_retest_explains_missing_or_incompatible_history(client):
    me = headers(client)
    other = register_friend(client, me, "unrelated@test.invalid", "其他账号")
    assert client.get(REPORT, headers=me).json()["data"]["scores"] == []
    row = dict(subject="数学", year=2025, total_score=150, attempt=1, score=100)
    assert client.post(PAPERS, headers=other, json=row).status_code == 200

    def add(reason, **patch):
        saved = client.post(PAPERS, headers=me, json=row | patch)
        assert saved.status_code == 200, saved.text
        group = client.get(REPORT + "?limit=1", headers=me).json()["data"]["scores"][0]
        assert group["latest_id"] == saved.json()["data"]["id"]
        assert group["retest_delta"] is None and group["previous_attempt"] is None
        assert group["retest"] == {
            "available": False,
            "reason": reason,
            "previous_id": None,
            "comparable_attempts": 0,
        }
        return group

    add("single_attempt", subject="英语", total_score=100, score=78)
    add("single_attempt", attempt=2)
    add("different_year", year=2024)
    add("different_scale", attempt=3, total_score=100, score=78)
    unknown = add("missing_total_score", attempt=4, total_score=None)
    assert unknown["average_score"] is None and unknown["latest_percent"] is None
    # Backfilling attempt one last must not compare with a later attempt.
    add("no_lower_attempt", attempt=1)


def test_retest_uses_nearest_lower_attempt_id_and_preserves_zero_delta(client):
    me = headers(client)
    ids = {}
    for index, score in [(3, 101), (1, 89), (5, 101)]:
        item = dict(year=2025, subject="数学", score=score, total_score=150, attempt=index)
        response = client.post(PAPERS, headers=me, json=item)
        assert response.status_code == 200
        ids[index] = response.json()["data"]["id"]

    def latest():
        return client.get(REPORT, headers=me).json()["data"]["scores"][0]

    group = latest()
    assert group["retest"] == {
        "available": True,
        "reason": "available",
        "previous_id": ids[3],
        "comparable_attempts": 2,
    }
    assert (group["previous_attempt"], group["retest_delta"]) == (3, 0)
    assert client.delete(f"{PAPERS}/{ids[3]}", headers=me).status_code == 200
    group = latest()
    assert group["retest"]["previous_id"] == ids[1] and group["retest"]["comparable_attempts"] == 1
    assert group["retest_delta"] == 12
