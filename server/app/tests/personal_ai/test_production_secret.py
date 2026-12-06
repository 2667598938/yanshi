"""Independent startup controls: valid dedicated key succeeds, invalid separation fails specifically."""
import re
import pytest
from app.config import Settings
from app.main import create_app

SIGNING = "synthetic-signing-only-"+"x"*64


def settings(tmp_path, encryption):
    return Settings(
        _env_file=None, environment="production",
        database_url="sqlite:///"+str(tmp_path/"synthetic.sqlite"),
        jwt_secret=SIGNING, ai_key_enc_secret=encryption,
        admin_email="operator@example.invalid", admin_password="Synthetic2026!",
        smtp_host="", mail_console=False,
        image_directory=tmp_path/"uploads", mail_directory=tmp_path/"mail")


def test_SEC_valid_dedicated_key_constructs_application(tmp_path):
    app=create_app(settings(tmp_path,"synthetic-encryption-only-"+"y"*64))
    try:
        assert app.state.settings.ai_key_enc_secret != app.state.secret
    finally:
        app.state.engine.dispose()


@pytest.mark.parametrize("encryption", ["", SIGNING], ids=["missing-key","same-as-jwt"])
def test_SEC_production_requires_dedicated_encryption_secret(tmp_path,encryption):
    app=None
    try:
        try:
            app=create_app(settings(tmp_path,encryption))
        except RuntimeError as error:
            assert re.search(r"AI_KEY|encrypt|encryption|加密|密钥|JWT",str(error),re.I), (
                "unrelated initialization error is not proof of encryption rejection")
        else:
            pytest.fail("production accepted absent or JWT-identical AI encryption key")
    finally:
        if app is not None:
            app.state.engine.dispose()
