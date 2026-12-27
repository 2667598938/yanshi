"""An account on a replacement device must recover both progress and retry receipts."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta

from fastapi.testclient import TestClient

from app.infra.services.backup import create_backup, verify_and_restore
from app.main import create_app
from app.modules.study.services import repetition
from app.tests.conftest import login
from app.tests.postgres_recovery import restored_postgres_url
from app.tests.test_attachment import register_friend
from app.tests.test_group_v1 import headers, push
from app.tests.test_preferences import write
from app.tests.test_room import session_record
from app.tests.test_weekly_plan import NOW, TODAY, plan

ROOT = "/api/v1/v3/"
WEEK = ROOT + "weekly-plan"
CONFIRM = WEEK + "/confirm"
REVIEW = ROOT + "mistakes/review"
REPORT = ROOT + "study-analysis"
SYNC = "/api/v1/sync/records"


def test_replace_device_after_offline_study_and_restore(client, tmp_path, monkeypatch):
    now = int(NOW.timestamp() * 1000)
    monkeypatch.setattr(repetition, "now_ms", lambda: now)
    monkeypatch.setattr(
        "app.modules.account.schemas.session.utcnow",
        lambda: NOW.replace(tzinfo=None) - timedelta(hours=8),
    )
    admin = headers(client)
    learner = register_friend(client, admin, "cycle@test.invalid", "复验账号")
    peer = register_friend(client, admin, "cycle-b@test.invalid", "另一账号")

    def read(path, *, api=client, account=None):
        response = api.get(path, headers=learner if account is None else account)
        assert response.status_code == 200
        return response.json()["data"]

    def save(path, payload, *, api=client):
        response = api.post(path, headers=learner, json=payload)
        assert response.status_code == 200
        return response.json()["data"]

    assert write(client, learner, "preferences", plan()).status_code == 200
    assert len(read(WEEK)["days"]) == 7
    assert write(client, learner, "profile", {"target_school": "tsinghua"}).status_code == 200
    assert client.get(WEEK, headers=learner).status_code == 409
    assert write(client, learner, "preferences", plan("tsinghua"), 1).status_code == 200
    original = read(WEEK)
    assert original["school_key"] == "tsinghua"

    mock = session_record("exam", 9000, ended_at=NOW - timedelta(days=1))
    push(
        client,
        learner,
        [
            {
                "id": "one",
                "type": "task",
                "title": "复习",
                "scheduledDay": TODAY,
                "estimatedMin": 35,
                "subjectId": "english",
            },
            {**mock, "plannedMin": 180},
            session_record("focus", 600, ended_at=NOW),
            {
                "type": "mistake",
                "id": "q",
                "subjectId": "math",
                "chapter": "极限",
                "stage": 0,
                "history": [],
                "nextReviewAt": now - 1,
            },
        ],
    )
    stale = {"operation_id": "stale", "snapshot": original["snapshot"], "indexes": [0]}
    assert client.post(CONFIRM, headers=learner, json=stale).status_code == 409
    assert read(ROOT + "mistakes/due")["total"] == 1
    answer = {"mistake_id": "q", "operation_id": "ans", "expected_revision": 1, "remembered": False}
    reviewed = save(REVIEW, answer)
    assert read(ROOT + "mistakes/due")["total"] == 0
    score = save(
        ROOT + "paper-scores",
        {
            "year": 2025,
            "subject": "数学",
            "score": 102,
            "total_score": 150,
            "weak_point": "极限",
            "mock_session_id": "exam",
        },
    )
    assert score["elapsed_min"] == 150
    report = read(REPORT)
    assert report["scores"][0]["gap"] == 23
    assert report["weak_points"][0]["latest_paper_id"] == score["id"]
    assert report["weak_points"][0]["forgotten"] == 1
    draft = read(WEEK)
    first = draft["days"][0]
    assert (draft["spent"], first["reserved"], first["free"]) == (10, 35, 15)
    assert first["items"][0]["estimatedMin"] == 15
    assert "极限" in first["items"][0]["acceptCriteria"]
    selection = {"operation_id": "confirm-test", "snapshot": draft["snapshot"], "indexes": [0, 2]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda _: save(CONFIRM, selection), range(8)))
    assert len(receipts[0]["changed"]) == 2 and all(r == receipts[0] for r in receipts)
    before = read(SYNC)
    assert sum(r["record"]["type"] == "task" for r in before["records"]) == 3

    with restored_settings(client.app.state.settings, tmp_path) as restored:
        app = create_app(restored)
        try:
            source = client.app.state.engine
            assert app.state.engine.dialect.name == source.dialect.name
            assert app.state.engine.url.database != source.url.database
            with TestClient(app) as recovered:
                if restored.is_sqlite:
                    for previous in (learner, peer):
                        assert recovered.get(SYNC, headers=previous).status_code == 401

                    def relogin(email):
                        token = login(recovered, email, "Friend2028")["access_token"]
                        return {"Authorization": "Bearer " + token}

                    learner = relogin("cycle@test.invalid")
                    peer = relogin("cycle-b@test.invalid")
                assert read(SYNC, api=recovered)["records"] == before["records"]
                assert read(REPORT, api=recovered) == report
                assert read(REPORT, api=recovered, account=peer)["scores_total"] == 0
                assert save(CONFIRM, selection, api=recovered) == receipts[0]
                assert save(REVIEW, answer, api=recovered) == reviewed
                assert read(SYNC, api=recovered)["cursor"] == before["cursor"]
        finally:
            app.state.engine.dispose()


@contextmanager
def restored_settings(settings, tmp_path):
    if not settings.is_sqlite:
        with restored_postgres_url(settings.database_url) as url:
            yield settings.model_copy(
                update={"database_url": url, "image_directory": tmp_path / "restored-uploads"}
            )
        return

    backup = create_backup(settings, tmp_path / "backup")
    out = tmp_path / "recovered"
    verify_and_restore(backup, out)
    yield settings.model_copy(
        update={
            "database_url": "sqlite:///" + str(out / "database.sqlite"),
            "image_directory": out / "uploads",
        }
    )
