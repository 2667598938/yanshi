"""Exercise the identical revision ID with its two historical parent chains."""

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from alembic import command


@pytest.mark.parametrize("source", ["modules", "supplier", "partial"])
def test_converge_existing_heads(tmp_path, monkeypatch, source):
    root = Path(__file__).resolve().parents[2]
    url = "sqlite:///" + str(tmp_path / "old.sqlite")
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    scripts = ScriptDirectory.from_config(cfg)
    assert len(scripts.get_heads()) == 1
    engine = create_engine(url)
    if source == "modules":
        command.upgrade(cfg, "ce46b8a31d72")
    else:
        # Build the original #299 graph, where the branch tables followed e3 directly.
        command.upgrade(cfg, "e3f4a5b6c7d8")
        with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
            scripts.get_revision("51db6b2c73a8").module.upgrade()
            if source == "partial":
                scripts.get_revision("adc0e2b6d419").module.upgrade()
        command.stamp(cfg, "51db6b2c73a8")
        command.upgrade(cfg, "b31a4d8e76c2")
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO ai_conversation_branches (conversation_id, request_id) VALUES (7,'original')"
            )
        )
    if source == "partial":
        with pytest.raises(RuntimeError, match="前置结构不完整"):
            command.upgrade(cfg, "head")
        with engine.connect() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "b31a4d8e76c2"
    else:
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        command.check(cfg)
        with engine.connect() as db:
            assert db.scalar(text("SELECT request_id FROM ai_conversation_branches")) == "original"
            assert (
                db.scalar(text("SELECT version_num FROM alembic_version"))
                == scripts.get_current_head()
            )
    engine.dispose()
