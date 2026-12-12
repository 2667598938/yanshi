"""The deployed SQLite schema must preserve successful owner logout evidence."""

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.models.owner import OwnerPrincipal


def test_sqlite_owner_logout_log_is_append_only_and_survives_downgrade():
    filename = (
        Path(__file__).resolve().parents[2] / "alembic/versions/c9d2e6ab0157_owner_logout_audit.py"
    )
    spec = importlib.util.spec_from_file_location("owner_logout_revision", filename)
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    engine = sa.create_engine("sqlite://")
    with engine.begin() as db, Operations.context(MigrationContext.configure(db)):
        OwnerPrincipal.__table__.create(db)
        revision.upgrade()
        revision.downgrade()
        revision.upgrade()
        db.execute(
            OwnerPrincipal.__table__.insert(),
            dict(
                id="disabled-fixture",
                issuer="fixture",
                subject="fixture",
                role="observer",
                active=False,
                auth_epoch=1,
            ),
        )
        db.exec_driver_sql(
            "INSERT INTO owner_session_audit(principal_id,action,result,occurred_at) VALUES ('disabled-fixture','session.logout','revoked',CURRENT_TIMESTAMP)"
        )
        for stmt in (
            "UPDATE owner_session_audit SET action=action",
            "DELETE FROM owner_session_audit",
            "INSERT OR REPLACE INTO owner_session_audit SELECT * FROM owner_session_audit",
        ):
            with pytest.raises(sa.exc.IntegrityError, match="append-only"):
                db.exec_driver_sql(stmt)
        with pytest.raises(RuntimeError, match="retain schema"):
            revision.downgrade()
        assert db.exec_driver_sql("SELECT COUNT(*) FROM owner_session_audit").scalar_one() == 1
