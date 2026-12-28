"""已删除错因的编号不应在重启或换机后分配给新类型。"""

from pathlib import Path

from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.config import Settings
from app.database import make_database
from app.infra.services.backup import create_backup, verify_and_restore
from app.models import User, UserErrorType


def test_error_type_upgrade_and_backup_keep_deleted_id_reserved(tmp_path, monkeypatch):
    server = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + (tmp_path / "old.sqlite").as_posix()
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(server / "alembic.ini"))
    config.set_main_option("script_location", str(server / "alembic"))
    command.upgrade(config, "c5f0312de7b9")
    engine, sessions = make_database(url)
    with sessions.begin() as db:
        db.add(User(id=1, email="fixture@test.invalid", password_hash="unused", nickname="验收"))
        db.flush()
        db.add(UserErrorType(id=18, user_id=1, name="旧类型"))
    engine.dispose()
    command.upgrade(config, "head")
    command.check(config)
    with sessions.begin() as db:
        old = db.get(UserErrorType, 18)
        assert (old.name, old.user_id) == ("旧类型", 1)
        db.delete(old)
    engine.dispose()
    settings = Settings(_env_file=None, database_url=url, image_directory=tmp_path / "uploads")
    archive = create_backup(settings, tmp_path / "backups")
    target = tmp_path / "restored"
    verify_and_restore(archive, target)
    restored, sessions = make_database("sqlite:///" + (target / "database.sqlite").as_posix())
    try:
        with sessions.begin() as db:
            assert db.execute(text("PRAGMA foreign_key_check")).all() == []
            new = UserErrorType(user_id=1, name="换机后")
            db.add(new)
            db.flush()
            assert new.id == 19
    finally:
        restored.dispose()
