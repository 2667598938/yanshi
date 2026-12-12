"""Weekly maintenance never uses legacy user credentials, even for eligible accounts."""

from datetime import timedelta
from unittest.mock import Mock

import pytest

from app.models import AIModelCache, Config, User, UserAIKey
from app.services import ai, ai_key, maintenance
from app.services.features import grant_feature, has_feature
from app.time import utcnow


@pytest.mark.parametrize("previous_marker", [False, True])
def test_weekly_job_never_reads_legacy_credentials(client, monkeypatch, previous_marker):
    state = client.app.state
    factory = state.session_factory
    old = utcnow() - timedelta(days=8)
    marker = "ai:model-catalog-weekly"
    with factory() as db:
        user = db.get(User, 1)
        grant_feature(db, user.id, "ai")
        assert user.status == "active" and has_feature(db, user, "ai")
        db.add(UserAIKey(user_id=user.id, key_cipher="not-a-credential"))
        db.add(AIModelCache(user_id=user.id, cache_key="stale", fetched_at=old))
        if previous_marker:
            db.add(Config(config_key=marker, config_value="prior", updated_at=old))
        db.commit()

    decrypt = Mock(side_effect=AssertionError("no decryption"))
    fetch = Mock(side_effect=AssertionError("no upstream request"))
    monkeypatch.setattr(ai_key, "decrypt", decrypt)
    monkeypatch.setattr(ai, "fetch_models", fetch)
    maintenance.run_maintenance(factory, state.settings, "synthetic-only")
    decrypt.assert_not_called()
    fetch.assert_not_called()
    with factory() as db:
        claim = db.get(Config, marker).config_value
        assert claim and claim != "prior"
        assert db.get(AIModelCache, "stale").fetched_at == old
    maintenance.run_maintenance(factory, state.settings, "synthetic-only")
    with factory() as db:
        assert db.get(Config, marker).config_value == claim
    decrypt.assert_not_called()
    fetch.assert_not_called()
