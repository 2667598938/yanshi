"""Run explicitly against a disposable PostgreSQL database."""

import os
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command

BACKFILL = "d4f6a8b0c2e4"
PREVIOUS = "f0c3a7b9d2e4"
DATABASE = "yanshi_migrations_synthetic"


def test_postgres_room_capacity_preserves_legacy_memberships(monkeypatch):
    url = make_url(os.environ["YANSHI_TEST_POSTGRES_MIGRATION_URL"])
    assert url.drivername == "postgresql+psycopg"
    assert url.database == DATABASE
    assert url.host is None and url.query["host"].startswith("/tmp/yanshi-postgres-migration.")
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    server = Path(__file__).resolve().parents[2]
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    engine = create_engine(url)
    try:
        assert inspect(engine).get_table_names() == []
        command.upgrade(config, PREVIOUS)
        with engine.begin() as connection:
            connection.execute(
                text("""
                INSERT INTO users (id,email,password_hash,nickname,role,status,created_at)
                SELECT n, 'fixture-'||n||'@test.invalid', 'unused', 'Fixture',
                       'member', 'active', current_timestamp
                FROM generate_series(1,55) AS n
            """)
            )
            connection.execute(
                text("""
                INSERT INTO rooms (id,code,name,capacity,room_type,created_at) VALUES
                (100,'ROOMA','研时 · 四人自习室',4,'checkin_room',current_timestamp),
                (101,'ROOMB','Larger text room',4,'checkin_room',current_timestamp),
                (102,'ROOMC','Configured text room',70,'checkin_room',current_timestamp),
                (103,'ROOMD','Small media room',4,'video_small_room',current_timestamp),
                (104,'ROOME','Large media room',6,'video_small_room',current_timestamp),
                (105,'ROOMF','Small cloud room',4,'cloud_video_room',current_timestamp),
                (106,'ROOMG','Large cloud room',25,'cloud_video_room',current_timestamp)
            """)
            )
            connection.execute(
                text("""
                INSERT INTO room_members (room_id,user_id,joined_at)
                SELECT room_id,n,current_timestamp
                FROM (VALUES (100,4),(101,55),(102,2),(103,3),(104,9),(105,3),(106,30))
                     AS fixtures(room_id,size)
                CROSS JOIN LATERAL generate_series(1,size) AS n
            """)
            )

        projection = text("""
            SELECT id,room_type,media_mode,capacity,name FROM rooms
            WHERE id BETWEEN 100 AND 106 ORDER BY id
        """)
        memberships = text("""
            SELECT id,room_id,user_id FROM room_members
            WHERE room_id BETWEEN 100 AND 106 ORDER BY room_id,user_id,id
        """)
        expected = [
            (100, "text_room", "", 50, "研时 · 文字自习室"),
            (101, "text_room", "", 55, "Larger text room"),
            (102, "text_room", "", 70, "Configured text room"),
            (103, "av_room", "mesh", 6, "Small media room"),
            (104, "av_room", "mesh", 9, "Large media room"),
            (105, "av_room", "sfu", 25, "Small cloud room"),
            (106, "av_room", "sfu", 30, "Large cloud room"),
        ]
        with engine.connect() as connection:
            before = connection.execute(memberships).all()
        assert len(before) == 106

        command.upgrade(config, BACKFILL)
        with engine.connect() as connection:
            assert connection.execute(projection).all() == expected
            assert connection.execute(memberships).all() == before

        command.downgrade(config, PREVIOUS)
        assert "media_mode" not in {
            column["name"] for column in inspect(engine).get_columns("rooms")
        }
        from app.tests.test_migration_consistency import check_receipt_backfill

        check_receipt_backfill(config, engine)
        with engine.connect() as connection:
            assert connection.execute(projection).all() == expected
            assert connection.execute(memberships).all() == before
        _exercise_learning_queries(engine)
        _exercise_study_cycle(engine)
        _exercise_offline_resolution(engine)
    finally:
        engine.dispose()


def _exercise_learning_queries(engine):
    """Query real post-migration text JSON through each learner-facing code path."""
    from sqlalchemy.orm import Session

    from app.models import User
    from app.modules.ai.services.ai_agent import today_summary
    from app.modules.ai.services.ai_context import account_context, subject_catalog
    from app.modules.rooms.services.group import shared_records
    from app.modules.study.routes.overview import RolloverSelection, get_overview, rollover_tasks
    from app.modules.study.routes.study_records import _today, _tomorrow
    from app.modules.sync.services.sync import execute_commands

    today = _today()
    with Session(engine) as db:
        owner, peer = db.get(User, 1), db.get(User, 2)
        records = [
            {"type": "subject", "id": "math", "name": "数学"},
            {"type": "mistake", "id": "question", "content": "换元"},
            {
                "type": "task",
                "id": "scheduled",
                "title": "复习",
                "scheduledDay": today,
                "dueDate": _tomorrow(today),
            },
        ]
        execute_commands(
            db,
            owner.id,
            {
                "operationId": "first-day",
                "changes": [
                    {"id": row["id"], "expectedRevision": 0, "record": row} for row in records
                ],
            },
        )
        assert get_overview(owner, db)["data"]["tasks_total"] == 1
        assert get_overview(owner, db)["data"]["mistakes"] == 1
        assert get_overview(peer, db)["data"]["tasks_total"] == 0
        assert today_summary(db, owner.id)["tasks"]["pending"] == 1
        assert account_context(db, owner.id)["task_counts"]["today_pending"] == 1
        assert {"id": "math", "name": "数学"} in subject_catalog(db, owner.id)
        assert [r["id"] for r in shared_records(db, owner, owner.id, kind="task")["items"]] == [
            "scheduled"
        ]
        result = rollover_tasks(RolloverSelection(date=today, task_ids=["scheduled"]), owner, db)
        assert result["data"]["moved"] == 1
        assert today_summary(db, owner.id)["tasks"]["pending"] == 0


def _exercise_study_cycle(engine):
    import pytest
    from sqlalchemy.orm import Session

    from app.errors import ApiError
    from app.models import LearningRecord, User
    from app.modules.study.routes.review import (
        PaperInput,
        ReviewAnswer,
        create_paper,
        review_mistake,
    )
    from app.modules.study.routes.schedule import WeeklySelection, confirm_week, preview_week
    from app.modules.study.services.repetition import advance, now_ms
    from app.modules.sync.services.sync import execute_commands

    with Session(engine, expire_on_commit=False) as db:
        learner = db.get(User, 3)
        now = now_ms()
        records = [
            {
                "type": "preferences",
                "id": "learning-settings",
                "key": "learning-settings",
                "value": {
                    "planningBudgetMin": 90,
                    "examPlan": {"subjects": [{"id": "math", "total": 150, "target": 125}]},
                },
            },
            {
                "type": "mistake",
                "id": "question",
                "subjectId": "math",
                "chapter": "换元",
                "stage": 0,
                "nextReviewAt": now - 100,
                "history": [],
            },
            {
                "type": "session",
                "mode": "timer",
                "id": "exam",
                "subjectId": "math",
                "plannedMin": 180,
                "status": "done",
                "startedAt": now - 9300000,
                "endedAt": now,
            },
        ]
        execute_commands(
            db,
            learner.id,
            {
                "operationId": "exam-and-mistake",
                "changes": [{"id": r["id"], "expectedRevision": 0, "record": r} for r in records],
            },
        )
        score = PaperInput(
            year=2025, subject="数学", score=108, total_score=150, mock_session_id="exam"
        )
        assert create_paper(score, learner, db)["data"]["elapsed_min"] == 155
        answer = ReviewAnswer(
            mistake_id="question", expected_revision=1, operation_id="answer", remembered=False
        )
        reviewed = review_mistake(answer, learner, db)
        assert reviewed == review_mistake(answer, learner, db)
        # A second device retries its different answer against the latest revision.
        task = {"id": "offline", "type": "task", "title": "复习"}
        with pytest.raises(ApiError) as conflict:
            execute_commands(
                db,
                learner.id,
                {
                    "operationId": "rebased-answer",
                    "changes": [
                        {"id": task["id"], "expectedRevision": 0, "record": task},
                        {
                            "id": "question",
                            "expectedRevision": 2,
                            "record": advance(records[1], True, now),
                        },
                    ],
                },
            )
        assert conflict.value.code == 40902
        assert conflict.value.data == {"conflicts": [reviewed["data"]]}
        assert db.get(LearningRecord, (learner.id, task["id"])) is None
        draft = preview_week(learner, db)["data"]
        assert draft["subjects"][0]["gap"] == 17
        assert draft["subjects"][0]["forgotten"] == 1
        confirm = WeeklySelection(operation_id="write", snapshot=draft["snapshot"], indexes=[0])
        saved = confirm_week(confirm, learner, db)
        assert saved == confirm_week(confirm, learner, db)
        assert len(saved["data"]["changed"]) == 1


def _exercise_offline_resolution(engine):
    from sqlalchemy.orm import Session
    from starlette.requests import Request

    from app.models import User
    from app.modules.account.services.session_records import conflict_groups
    from app.modules.study.routes.timer import ResolveInput, resolve
    from app.modules.sync.services.sync import execute_commands, pull_records
    from app.tests.test_integrity_workflows import offline_overlap_records

    with Session(engine, expire_on_commit=False) as db:
        owner = db.get(User, 4)
        rows = offline_overlap_records()
        execute_commands(
            db,
            owner.id,
            {
                "operationId": "offline-group",
                "changes": [{"id": r["id"], "expectedRevision": 0, "record": r} for r in rows],
            },
        )
        (group,) = conflict_groups(db, owner.id)
        keep = [r["id"] for r in rows[:-1]]
        choice = ResolveInput(
            group_id=group["id"],
            keep_ids=keep,
            versions={i["id"]: i["revision"] for i in group["items"]},
            confirmed=True,
        )
        request = Request({"type": "http", "headers": [], "state": {"actor_id": owner.id}})
        assert resolve(choice, request, owner, db)["data"] == {"kept": keep, "deleted": 1}
        assert not conflict_groups(db, owner.id)
        records = {i["id"]: i["record"] for i in pull_records(db, owner.id)["records"]}
        assert records[rows[-1]["id"]] is None
        assert sum(records[key]["actualSec"] for key in keep) == 6000
