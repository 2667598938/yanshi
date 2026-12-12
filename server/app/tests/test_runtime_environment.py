"""Synthetic configuration construction. No database/cloud service is contacted."""
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app


@pytest.mark.parametrize("value", ["prodution", "prod", "", "Production"])
def test_unrecognized_environment_fails_before_app_construction(monkeypatch, value):
    monkeypatch.setenv("ENVIRONMENT", value)
    with pytest.raises(ValidationError) as err:
        Settings(_env_file=None)
    assert err.value.errors()[0]["loc"] == ("environment",)


@pytest.mark.parametrize("value", ["development", "test", "staging", "production"])
def test_supported_environment_names(value):
    assert Settings(_env_file=None, environment=value).environment == value


def test_production_requires_independent_secrets_without_cloud_access():
    cfg = dict(_env_file=None, environment="production", database_url="sqlite:///:memory:")
    with pytest.raises(RuntimeError, match="AI_KEY_ENC_SECRET"):
        create_app(Settings(**cfg, jwt_secret="fixture-a"*5, ai_key_enc_secret=""))
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        create_app(Settings(**cfg, jwt_secret="", ai_key_enc_secret="fixture-b"*5))
