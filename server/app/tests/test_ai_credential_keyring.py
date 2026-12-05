import pytest

from app.config import Settings
from app.errors import ApiError
from app.services import ai_key


JWT = 'fixture-jwt-secret-' * 3
FIRST = 'fixture-first-master-' * 3
SECOND = 'fixture-second-master-' * 3
USER = dict(scope='user', connection_id='byok:4', generation=1, user_id=4)
PLATFORM = dict(scope='platform', connection_id='provider:1', generation=1)


def settings(**changes):
    values = dict(environment='production', jwt_secret=JWT, ai_key_enc_secret=FIRST,
                  ai_key_enc_version='k1', ai_key_enc_previous={})
    return Settings(_env_file=None, **(values | changes))


@pytest.mark.parametrize('context', [USER, PLATFORM])
def test_rotate_and_retire(context):
    old = ai_key.encrypt_credential(settings(), JWT, 'provider-fixture', **context)
    rotated = settings(ai_key_enc_version='k2', ai_key_enc_secret=SECOND, ai_key_enc_previous={'k1': FIRST})
    assert ai_key.decrypt_credential(rotated, JWT, old, **context) == 'provider-fixture'
    fresh = ai_key.encrypt_credential(rotated, JWT, 'replacement', **context)
    assert fresh.startswith('v2.k2.')
    assert fresh != ai_key.encrypt_credential(rotated, JWT, 'replacement', **context)
    retired = settings(ai_key_enc_version='k2', ai_key_enc_secret=SECOND)
    assert ai_key.decrypt_credential(retired, JWT, fresh, **context) == 'replacement'
    with pytest.raises(ApiError):
        ai_key.decrypt_credential(retired, JWT, old, **context)


@pytest.mark.parametrize('changed', [
    {'scope': 'platform', 'user_id': None}, {'user_id': 5},
    {'connection_id': 'byok:other'}, {'generation': 2},
])
def test_envelope_bound_to_context(changed):
    encrypted = ai_key.encrypt_credential(settings(), JWT, 'fixture-value', **USER)
    with pytest.raises(ApiError) as error:
        ai_key.decrypt_credential(settings(), JWT, encrypted, **(USER | changed))
    assert error.value.status == 503
    assert 'fixture-value' not in str(error.value)


@pytest.mark.parametrize('changes', [
    {'ai_key_enc_secret': ''}, {'ai_key_enc_secret': JWT}, {'ai_key_enc_secret': 'short'},
    {'ai_key_enc_previous': {'k1': SECOND}}, {'ai_key_enc_previous': {'k2': FIRST}},
    {'ai_key_enc_previous': {'k2': JWT}}, {'ai_key_enc_previous': {'': SECOND}},
])
def test_production_keyring_validation(changes):
    with pytest.raises(ApiError) as error:
        ai_key.require_credential_keyring(settings(**changes), JWT)
    assert error.value.status == 503
    assert FIRST not in str(error.value) and SECOND not in str(error.value) and JWT not in str(error.value)


def test_legacy_decode_is_explicit_and_owner_bound():
    legacy = ai_key.encrypt(JWT, 'legacy-fixture', '4')
    cfg = settings()
    assert ai_key.decrypt_legacy_user_key(cfg, JWT, legacy, user_id=4) == 'legacy-fixture'
    with pytest.raises(ApiError):
        ai_key.decrypt_legacy_user_key(cfg, JWT, legacy, user_id=5)
    with pytest.raises(ApiError):
        ai_key.decrypt_credential(cfg, JWT, legacy, **USER)
    fresh = ai_key.encrypt_credential(cfg, JWT, 'legacy-fixture', **USER)
    with pytest.raises(ApiError):
        ai_key.decrypt_legacy_user_key(cfg, JWT, fresh, user_id=4)


def test_platform_master_can_be_configured_without_changing_legacy_user_setting():
    legacy = ai_key.encrypt(JWT, 'legacy-fixture', '4')
    cfg = settings(ai_key_enc_secret='', ai_platform_key_enc_secret=FIRST)
    fresh = ai_key.encrypt_credential(cfg, JWT, 'platform-fixture', **PLATFORM)
    assert ai_key.decrypt_credential(cfg, JWT, fresh, **PLATFORM) == 'platform-fixture'
    assert ai_key.decrypt_legacy_user_key(cfg, JWT, legacy, user_id=4) == 'legacy-fixture'
    with pytest.raises(ApiError):
        ai_key.require_credential_keyring(cfg, JWT, scope='user')


def test_switching_to_platform_master_can_preserve_preexisting_platform_rows():
    old = ai_key.encrypt_credential(settings(), JWT, 'platform-fixture', **PLATFORM)
    cfg = settings(ai_platform_key_enc_secret=SECOND, ai_platform_key_enc_version='platform-2',
                   ai_platform_key_enc_previous={'k1': FIRST})
    assert ai_key.decrypt_credential(cfg, JWT, old, **PLATFORM) == 'platform-fixture'
    assert ai_key.encrypt_credential(cfg, JWT, 'platform-fixture', **PLATFORM).startswith('v2.platform-2.')
    assert ai_key.encrypt_credential(cfg, JWT, 'user-fixture', **USER).startswith('v2.k1.')


def test_secrets_excluded_from_normal_setting_output():
    cfg = settings(ai_key_enc_previous={'old': SECOND}, ai_platform_key_enc_secret=SECOND)
    assert FIRST not in repr(cfg) and SECOND not in repr(cfg)
    assert 'ai_key_enc_secret' not in cfg.model_dump()
    assert 'ai_key_enc_previous' not in cfg.model_dump()
    assert 'ai_platform_key_enc_secret' not in cfg.model_dump()
    assert 'ai_platform_key_enc_previous' not in cfg.model_dump()
