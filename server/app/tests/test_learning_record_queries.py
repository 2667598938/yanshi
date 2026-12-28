"""Run on SQLite or in a disposable PostgreSQL schema via AI_WALLET_TEST_DATABASE_URL."""

import json

from test_ai_isolated_wallet import wallet_database

from app.database import Base, make_database
from app.models import LearningRecord, User
from app.routers.v3 import _task_records
from app.services.ai_agent import learning_summary
from app.services.ai_context import account_context, subject_catalog
from app.services.group import shared_records


def test_learning_queries_preserve_owner_kind_and_soft_delete(wallet_database):
    engine, sessions = make_database(wallet_database)
    try:
        Base.metadata.create_all(engine)
        with sessions() as db:
            owner, other = [
                User(email=f"{name}@example.org", nickname=name, password_hash="unused")
                for name in ("owner", "other")
            ]
            db.add_all([owner, other])
            db.flush()
            for user, key, kind, deleted in [
                (owner, "read", "task", 0),
                (owner, "gone", "task", 1),
                (other, "private", "task", 0),
                (owner, "math", "subject", 0),
                (owner, "review", "mistake", 0),
            ]:
                db.add(
                    LearningRecord(
                        user_id=user.id,
                        id=key,
                        deleted=deleted,
                        body=json.dumps({"id": key, "title": key, "name": key, "type": kind}),
                    )
                )
            db.flush()
            assert [row.id for row, _ in _task_records(db, owner.id)] == ["read"]
            assert [s["id"] for s in subject_catalog(db, owner.id)] == ["math", "other"]
            assert [t["title"] for t in account_context(db, owner.id)["tasks"]["pending"]] == [
                "read"
            ]
            summary = learning_summary(db, owner.id, 7)
            assert summary["open_tasks_total"] == summary["mistakes_total"] == 1
            shared = shared_records(db, owner, owner.id, kind="task")
            assert [item["id"] for item in shared["items"]] == ["read"]
    finally:
        engine.dispose()
