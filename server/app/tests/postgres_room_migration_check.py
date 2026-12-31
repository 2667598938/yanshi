"""Run explicitly against a disposable PostgreSQL database."""

import os
from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from alembic import command
from app.tests.test_mistake_pending import verify_pending_migration
from app.tests.test_mistake_reasons import verify_reason_migration

BACKFILL = "d4f6a8b0c2e4"
PREVIOUS = "f0c3a7b9d2e4"
SCOPES_BASE = "e75bac8149df"
SCOPES = "0be9d199cb37"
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
        command.upgrade(config, SCOPES_BASE)
        with engine.begin() as connection:
            connection.execute(text("UPDATE room_members SET sharing_confirmed = true"))
            connection.execute(
                text("""
                INSERT INTO room_join_applies (room_id,user_id,created_at,accept_sharing)
                VALUES (100,55,current_timestamp,true)
                """)
            )
        pending = text("SELECT accept_sharing FROM room_join_applies WHERE status = 'pending'")
        defaults = text("""
            SELECT count(*) FROM room_members
            WHERE share_revision = '' AND share_options = '{}' AND share_until IS NULL
        """)
        command.upgrade(config, SCOPES)
        with engine.begin() as connection:
            assert connection.execute(memberships).all() == before
            assert connection.scalar(defaults) == len(before)
            assert connection.scalar(pending) is False
            # Simulate a fresh confirmation and application on the new version.
            connection.execute(
                text("""
                UPDATE room_members SET share_revision = repeat('a', 32),
                    share_options = '{"fields":["ranking"]}', share_until = now() + interval '1 day'
                WHERE room_id = 100 AND user_id = 1
                """)
            )
            connection.execute(text("UPDATE room_join_applies SET accept_sharing = true"))
        command.downgrade(config, SCOPES_BASE)
        with engine.connect() as connection:
            assert connection.execute(memberships).all() == before
            assert (
                connection.scalar(text("SELECT bool_or(sharing_confirmed) FROM room_members"))
                is False
            )
            assert connection.scalar(pending) is False
        command.upgrade(config, "head")
        with engine.begin() as connection:
            # Upgrade must not turn an old membership or device into a visit.
            assert connection.scalar(text("SELECT count(*) FROM room_positions")) == 0
            connection.execute(
                text("""
                INSERT INTO room_positions(user_id, room_id, device_id, epoch, last_seq)
                VALUES (1, 100, 'fixture', 3, 15)
            """)
            )
        command.downgrade(config, SCOPES)
        assert "room_positions" not in inspect(engine).get_table_names()
        with engine.connect() as connection:
            assert connection.execute(memberships).all() == before
            assert connection.scalar(defaults) == len(before)
        verify_reason_migration(config, engine)
        verify_pending_migration(config, engine)
        command.upgrade(config, "head")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT count(*) FROM room_positions")) == 0
            assert connection.scalar(defaults) == len(before)
            assert connection.scalar(pending) is False
            assert connection.execute(projection).all() == expected
            assert connection.execute(memberships).all() == before
    finally:
        engine.dispose()
