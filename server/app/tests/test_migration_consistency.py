from pathlib import Path

from alembic.config import Config
from sqlalchemy import select, text

from alembic import command
from app.config import Settings
from app.database import make_database
from app.models import User
from app.seed import seed
from app.time import utcnow


def test_upgrade_legacy_null_mask_preserves_ciphertext_and_schema_matches(tmp_path, monkeypatch):
    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "migration.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    with sessions() as db:
        seed(
            db,
            Settings(
                _env_file=None,
                database_url=url,
                admin_email="migration@test.com",
                admin_password="Migration2028",
            ),
            echo=lambda *args: None,
        )
        db.commit()
    command.downgrade(config, "d7f9b1c3e5a7")
    with sessions() as db:
        uid = db.scalar(select(User.id).where(User.email == "migration@test.com"))
        db.execute(
            text(
                "INSERT INTO user_ai_keys (user_id,provider,base_url,model,key_cipher,key_mask,updated_at) "
                "VALUES (:uid,:provider,:base,:model,:cipher,NULL,:now)"
            ),
            {
                "uid": uid,
                "provider": "deepseek",
                "base": "https://api.deepseek.com/v1",
                "model": "test-model",
                "cipher": "unchanged-ciphertext-fixture",
                "now": utcnow(),
            },
        )
        db.execute(text("UPDATE users SET privacy_mode=1 WHERE id=:uid"), {"uid": uid})
        db.commit()
    command.upgrade(config, "head")
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT key_mask,key_cipher FROM user_ai_keys WHERE user_id=:uid"),
            {"uid": uid},
        ).one()
        assert row == ("", "unchanged-ciphertext-fixture")
        assert (
            connection.execute(
                text("SELECT is_private_mode FROM users WHERE id=:uid"), {"uid": uid}
            ).scalar()
            == 1
        )
        assert connection.execute(text("PRAGMA foreign_key_check")).all() == []
    command.check(config)
    command.downgrade(config, "d7f9b1c3e5a7")
    command.upgrade(config, "head")
    command.check(config)
    engine.dispose()


def test_room_upgrade_preserves_history_and_members_but_requires_new_sharing_consent(
    tmp_path, monkeypatch
):
    import json

    from app.models import LearningRecord, Room, RoomMember, SessionFact

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "room-migration.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    with sessions() as db:
        seed(
            db,
            Settings(
                _env_file=None,
                database_url=url,
                admin_email="migration@test.com",
                admin_password="Migration2028",
            ),
            echo=lambda *args: None,
        )
        assert db.scalars(select(Room)).all() == []
        r = Room(
            name="既有多人房",
            code="OLD001",
            owner_id=1,
            capacity=4,
            visibility="public",
        )
        db.add(r)
        db.flush()
        db.add(RoomMember(room_id=r.id, user_id=1, role="owner", sharing_confirmed=True))
        db.add(
            LearningRecord(
                user_id=1,
                id="history",
                body=json.dumps({"type": "task", "id": "history", "title": "既有学习记录"}),
            )
        )
        db.add(
            LearningRecord(
                user_id=1,
                id="validated",
                body=json.dumps(
                    {
                        "id": "validated",
                        "type": "session",
                        "startedAt": 1767225600000,
                        "endedAt": 1767225660000,
                        "actualSec": 60,
                        "mode": "timer",
                        "plannedMin": 1,
                        "status": "done",
                        "date": "2026-01-01",
                    }
                ),
            )
        )
        db.add(
            SessionFact(
                user_id=1,
                record_id="validated",
                started_at=1767225600000,
                ended_at=1767225660000,
                actual_sec=60,
                study_date="2026-01-01",
            )
        )
        db.commit()
    import pytest

    with pytest.raises(RuntimeError, match="旧版本会扩大共享权限"):
        command.downgrade(config, "d61c7a930ef2")
    # Construct the same pre-grant membership on the old schema. Never
    # downgrade a populated real room to a version without consent checks.
    with engine.begin() as conn:
        original = (
            conn.execute(
                text("SELECT id,room_id,user_id,role,sharing_confirmed,joined_at FROM room_members")
            )
            .mappings()
            .one()
        )
        conn.execute(text("DELETE FROM room_members WHERE id=:id"), {"id": original.id})
    command.downgrade(config, "d61c7a930ef2")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO room_members(id,room_id,user_id,role,sharing_confirmed,joined_at) VALUES (:id,:room_id,:user_id,:role,:sharing_confirmed,:joined_at)"
            ),
            dict(original),
        )
    command.downgrade(config, "c2e4f6a8b0d2")
    command.upgrade(config, "head")
    with sessions() as db:
        assert db.scalar(select(Room)).capacity == 50
        assert db.scalar(select(Room)).code != "OLD001"
        assert db.scalar(select(Room)).visibility == "public"  # Existing visibility is preserved.
        assert db.scalar(select(RoomMember)).sharing_confirmed is False
        assert db.scalar(select(RoomMember)).share_grant is None
        assert db.get(LearningRecord, (1, "history")).share_origin_at is None
        assert json.loads(db.get(LearningRecord, (1, "history")).body)["title"] == "既有学习记录"
        assert db.get(SessionFact, (1, "validated")).actual_sec == 60
        assert db.execute(text("PRAGMA foreign_key_check")).all() == []
    command.check(config)
    engine.dispose()


def test_paper_history_survives_upgrade_and_protects_feedback(tmp_path, monkeypatch):
    import pytest

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "papers.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "adc0e2b6d419")
    engine, _ = make_database(url)
    try:
        with engine.begin() as db:
            db.execute(
                text(
                    "INSERT INTO users(id,email,password_hash,nickname,role,status,created_at) "
                    "VALUES(1,'old@test.invalid','unused','old','member','active',CURRENT_TIMESTAMP)"
                )
            )
            db.execute(
                text(
                    "INSERT INTO v3_paper_scores(user_id,subject,year,score,attempt,created_at) "
                    "VALUES(1,'数学',2024,120.5,1,CURRENT_TIMESTAMP)"
                )
            )
        command.upgrade(config, "head")
        with engine.begin() as db:
            assert db.execute(
                text("SELECT score,total_score,weak_point FROM v3_paper_scores")
            ).one() == (120.5, None, None)
        with engine.begin() as db:
            assert db.scalar(text("SELECT mock_session_id FROM v3_paper_scores")) is None
            db.execute(text("UPDATE v3_paper_scores SET mock_session_id='session'"))
        with pytest.raises(RuntimeError, match="Mock link exists"):
            command.downgrade(config, "d14e9c238af6")
        with engine.begin() as db:
            assert db.scalar(text("SELECT mock_session_id FROM v3_paper_scores")) == "session"
            db.execute(text("UPDATE v3_paper_scores SET mock_session_id=NULL"))
        command.downgrade(config, "adc0e2b6d419")
        command.upgrade(config, "head")
        with engine.begin() as db:
            db.execute(text("UPDATE v3_paper_scores SET weak_point='极限'"))
        with pytest.raises(RuntimeError, match="Paper feedback exists"):
            command.downgrade(config, "adc0e2b6d419")
        with engine.connect() as db:
            assert db.execute(text("SELECT score,weak_point FROM v3_paper_scores")).one() == (
                120.5,
                "极限",
            )
    finally:
        engine.dispose()


def test_vip_receipt_must_survive_rollback(tmp_path, monkeypatch):
    import pytest

    from app.models.account import VipAdjustmentReceipt

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "vip-retry.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    with sessions() as db:
        seed(
            db,
            Settings(
                _env_file=None,
                database_url=url,
                admin_email="vip@test.invalid",
                admin_password="Migration2028",
            ),
            echo=lambda *args: None,
        )
        db.flush()
        uid = db.scalar(select(User.id))
        db.add(
            VipAdjustmentReceipt(actor_id=uid, user_id=uid, operation="a" * 64, signature="b" * 64)
        )
        db.commit()
    with pytest.raises(RuntimeError, match="会员调整回执"):
        command.downgrade(config, "f9a2c807d145")
    with sessions() as db:
        assert db.get(VipAdjustmentReceipt, "a" * 64).signature == "b" * 64
    engine.dispose()


def check_receipt_backfill(config, engine):
    """跨过两页和账号边界，正文保持逐字节一致，空墓碑不建立引用。"""
    import json

    command.upgrade(config, "b085f1fc2c41")
    with engine.begin() as conn:
        users = conn.scalars(text("SELECT id FROM users ORDER BY id LIMIT 2")).all()
        assert users
        rows = []
        for uid in users:
            for i in range(35):
                changes = [
                    {"id": "中文_%", "record": {"title": "原文"}, "revision": 1},
                    {"id": "gone", "record": None, "revision": 2},
                    {"id": "legacy-revision-only", "revision": 1},
                ]
                rows.append(
                    {
                        "uid": uid,
                        "oid": f"migrate-{i:03}",
                        "txt": json.dumps({"changed": changes}, ensure_ascii=i % 2 == 0),
                    }
                )
        conn.execute(
            text(
                "INSERT INTO learning_operations (user_id,operation_id,result,signature,created_at) VALUES (:uid,:oid,:txt,'synthetic',CURRENT_TIMESTAMP)"
            ),
            rows,
        )
    command.upgrade(config, "head")
    with engine.connect() as conn:
        assert conn.execute(
            text("""SELECT a.user_id,a.operation_id,a.result,b.record_id FROM learning_operations a JOIN learning_operation_refs b
         ON a.user_id=b.user_id AND a.operation_id=b.operation_id
         WHERE a.refs_indexed=1 AND a.operation_id LIKE 'migrate-%' ORDER BY a.user_id,a.operation_id""")
        ).all() == [(r["uid"], r["oid"], r["txt"], "中文_%") for r in rows]


def test_receipt_backfill_and_rebuild(tmp_path, monkeypatch):
    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "receipts.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "b085f1fc2c41")
    engine, _ = make_database(url)
    with engine.begin() as db:
        for i in range(2):
            db.execute(
                text(
                    """INSERT INTO users (email,password_hash,nickname,role,status,created_at) VALUES (:email,'unused','Fixture','member','active',CURRENT_TIMESTAMP)"""
                ),
                {"email": f"test-{i}@example.invalid"},
            )
    check_receipt_backfill(config, engine)
    command.check(config)
    command.downgrade(config, "b085f1fc2c41")
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM learning_operations")) == 70
    command.upgrade(config, "head")
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM learning_operation_refs")) == 70
    engine.dispose()


def test_active_policy_blocks_unsafe_downgrade(tmp_path, monkeypatch):
    import pytest

    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "protected.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "head")
    engine, _ = make_database(url)
    with engine.begin() as db:
        db.execute(
            text("INSERT INTO privileged_policy (id,revision,fingerprint) VALUES(1, 2, 'fixture')")
        )
    with pytest.raises(RuntimeError, match="跨实例保护"):
        command.downgrade(config, "c8d2e31f9a06")
    with engine.connect() as db:
        assert db.scalar(text("SELECT revision FROM privileged_policy")) == 2
    engine.dispose()


def test_strict_score_migration_preserves_seal_and_refuses_loss(tmp_path, monkeypatch):
    import pytest

    from app.models.session import StrictExam, StrictExamScore

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "score.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "e20d61a0c594")
    engine, sessions = make_database(url)
    with sessions() as db:
        seed(
            db,
            Settings(
                _env_file=None,
                database_url=url,
                admin_email="migration@example.invalid",
                admin_password="Migration2028",
            ),
            echo=lambda *args: None,
        )
        db.commit()
        uid = db.scalar(select(User.id).where(User.email == "migration@example.invalid"))
        now = utcnow()
        db.add(
            StrictExam(
                user_id=uid,
                attempt_id="preserved_exam",
                year=2025,
                subject="数学",
                started_at=now,
                deadline=now,
                sealed_at=now,
                writer="fixture",
                revision=3,
                answer="原封卷",
                receipts="{}",
            )
        )
        db.commit()
    command.upgrade(config, "head")
    command.downgrade(config, "e20d61a0c594")
    command.upgrade(config, "head")
    with sessions() as db:
        assert db.scalar(select(StrictExamScore)) is None
        assert db.get(StrictExam, (uid, "preserved_exam")).answer == "原封卷"
        db.add(
            StrictExamScore(
                user_id=uid,
                attempt_id="preserved_exam",
                version=1,
                command_id="confirmed_score",
                signature="fixture",
                receipt="{}",
            )
        )
        db.commit()
    with pytest.raises(RuntimeError, match="封卷自评"):
        command.downgrade(config, "e20d61a0c594")
    with sessions() as db:
        assert db.scalar(select(StrictExamScore.version)) == 1
    engine.dispose()


def test_passage_pdf_upgrade_preserves_old_text_and_protects_pages(tmp_path, monkeypatch):
    import pytest
    from sqlalchemy.exc import IntegrityError

    from app.models.v3 import Passage, PassagePDF

    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "passage-pdf.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "91eb2c8493d7")
    engine, sessions = make_database(url)
    with sessions.begin() as db:
        db.add(User(id=1, email="legacy@test.invalid", password_hash="!", nickname="学员"))
        db.flush()
        db.add(Passage(user_id=1, key="text", version=1, title="旧资料", content="保留原文"))
    command.upgrade(config, "head")
    command.downgrade(config, "91eb2c8493d7")
    command.upgrade(config, "head")
    with sessions.begin() as db:
        assert db.get(Passage, (1, "text", 1)).content == "保留原文"
        assert not db.scalar(select(PassagePDF))
        db.add(Passage(user_id=1, key="pdf", version=1, title="新资料", content="正文"))
    data = dict(
        user_id=1,
        key="pdf",
        version=1,
        source_hash="a" * 64,
        pages='[{"page":1,"start":0,"end":2}]',
    )
    with sessions.begin() as db:
        db.add(PassagePDF(**data))
    for invalid in (data, data | {"version": 2}, data | {"user_id": 2}):
        with pytest.raises(IntegrityError), sessions.begin() as db:
            db.add(PassagePDF(**invalid))
    with pytest.raises(RuntimeError, match="已有 PDF"):
        command.downgrade(config, "91eb2c8493d7")
    with sessions() as db:
        assert db.get(PassagePDF, (1, "pdf", 1)).pages == data["pages"]
    engine.dispose()
