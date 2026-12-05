"""Independent production encryption startup requirement; no lifespan or real services."""
import pytest
from app.config import Settings
from app.main import create_app


def test_SEC_production_requires_dedicated_encryption_secret(tmp_path):
    settings = Settings(
        _env_file=None, environment="production",
        database_url="sqlite:///"+str(tmp_path/"synthetic.sqlite"),
        jwt_secret="synthetic-signing-only-"+"x"*64,
        ai_key_enc_secret="",
        admin_email="operator@example.invalid", admin_password="Synthetic2026!",
        smtp_host="", mail_console=False,
        image_directory=tmp_path/"uploads", mail_directory=tmp_path/"mail",
    )
    app = None
    rejected = False
    try:
        app = create_app(settings)
    except RuntimeError:
        rejected = True
    finally:
        if app is not None:
            app.state.engine.dispose()
    assert rejected, "production accepted JWT fallback instead of a dedicated AI encryption key"
