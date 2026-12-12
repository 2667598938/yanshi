import secrets
import pytest
from sqlalchemy import select
from app.config import Settings
from app.database import Base, make_database
from app.models import User
from app.seed import seed
from app.services.security import verify_password


@pytest.mark.parametrize("quiet", [False, True])
def test_configured_admin_is_created_without_echoing_identity_or_secret(tmp_path, quiet, capsys):
    # Synthetic, random, test-only values; do not print captured text on failures.
    supplied = secrets.token_urlsafe(24)
    address = f"{secrets.token_hex(8)}@example.invalid"
    cfg = Settings(_env_file=None, environment="test",
                   database_url=f"sqlite:///{tmp_path / 'synthetic.sqlite'}",
                   admin_email=address, admin_password=supplied)
    engine, sessions = make_database(cfg.database_url)
    try:
        Base.metadata.create_all(engine)
        with sessions() as db:
            def invoke():
                if quiet:
                    seed(db, cfg, echo=lambda *_: None)
                else:
                    seed(db, cfg)
            invoke()
            output = capsys.readouterr().out
            leaked = any(value in output for value in (address, supplied))
            assert not leaked, "Configured identity or secret appeared in seed output"
            assert ("初始管理员已创建" in output) is (not quiet)
            user = db.scalar(select(User).where(User.email == address))
            assert user.role == "admin"
            assert verify_password(supplied, user.password_hash)
            saved = user.password_hash
            cfg.admin_password = secrets.token_urlsafe(24)
            invoke()
            db.refresh(user)
            assert user.password_hash == saved
    finally:
        engine.dispose()
