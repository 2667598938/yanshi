"""用户 AI Key 加密：AES-256-GCM，密文含随机 nonce，AAD 绑定用户 ID。"""
import base64
import hashlib
import hmac
import json
import re
from binascii import Error as Base64Error
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..errors import ApiError


def _key(secret: str) -> bytes:
    return hashlib.sha256((secret or '').encode('utf-8')).digest()


def encrypt(secret: str, plaintext: str, aad: str) -> str:
    nonce = os.urandom(12)
    cipher = AESGCM(_key(secret))
    data = cipher.encrypt(nonce, plaintext.encode('utf-8'), aad.encode('utf-8'))
    return base64.b64encode(nonce + data).decode('ascii')


def decrypt(secret: str, cipher_text: str, aad: str) -> str:
    raw = base64.b64decode(cipher_text.encode('ascii'))
    nonce, data = raw[:12], raw[12:]
    return AESGCM(_key(secret)).decrypt(nonce, data, aad.encode('utf-8')).decode('utf-8')


def mask(key: str) -> str:
    key = (key or '').strip()
    if len(key) <= 8:
        return '••••••'
    return key[:3] + '...' + key[-4:]

_VERSION = re.compile(r'[a-zA-Z0-9_-]{1,32}')


def _invalid_keyring():
    return ApiError(503, 50301, 'AI 凭据密钥配置不可用')


def _unreadable():
    return ApiError(503, 50301, 'AI 凭据不可用，请检查凭据配置')


def _keyring(settings, app_secret, scope):
    dedicated_platform = scope == 'platform' and (
        settings.ai_platform_key_enc_secret or settings.ai_platform_key_enc_previous
        or settings.ai_platform_key_enc_version != '1'
    )
    if dedicated_platform:
        version = settings.ai_platform_key_enc_version
        previous = settings.ai_platform_key_enc_previous
        active = settings.ai_platform_key_enc_secret
    else:
        version = settings.ai_key_enc_version
        previous = settings.ai_key_enc_previous
        active = settings.ai_key_enc_secret
    production = settings.environment == 'production'
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise _invalid_keyring()
    if not isinstance(previous, dict) or len(previous) > 32 or version in previous:
        raise _invalid_keyring()
    if not active and not production and not dedicated_platform:
        active = app_secret
    keys = {version: active, **previous}
    seen = set()
    for key_id, secret in keys.items():
        if not isinstance(key_id, str) or not _VERSION.fullmatch(key_id):
            raise _invalid_keyring()
        if not isinstance(secret, str) or not secret.strip() or secret in seen:
            raise _invalid_keyring()
        if production and (len(secret.encode('utf-8')) < 32 or secret == app_secret or secret == settings.jwt_secret):
            raise _invalid_keyring()
        seen.add(secret)
    return version, keys


def require_credential_keyring(settings, app_secret, *, scope='user'):
    """Validate deployment configuration before dispatching a credential-backed request."""
    _keyring(settings, app_secret, scope)


def _credential_aad(version, scope, connection_id, generation, user_id):
    if scope not in ('user', 'platform'):
        raise ValueError('无效的凭据作用域')
    if scope == 'user' and (type(user_id) is not int or user_id < 1):
        raise ValueError('无效的凭据所有者')
    if scope == 'platform' and user_id is not None:
        raise ValueError('无效的凭据所有者')
    if type(connection_id) is int and connection_id > 0:
        connection_id = str(connection_id)
    if not isinstance(connection_id, str) or not connection_id.strip() or len(connection_id) > 256:
        raise ValueError('无效的凭据连接')
    if type(generation) is not int or generation < 1:
        raise ValueError('无效的凭据代次')
    return json.dumps(['v2', version, scope, user_id, connection_id, generation],
                      separators=(',', ':')).encode('utf-8')


def _credential_subkey(secret, scope, purpose):
    info = f'yanshi/ai-credential/v2/{scope}/{purpose}'.encode('ascii')
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(secret.encode('utf-8'))


def credential_fingerprint(settings, app_secret, plaintext, *, scope, connection_id, generation, user_id=None):
    version, keys = _keyring(settings, app_secret, scope)
    aad = _credential_aad(version, scope, connection_id, generation, user_id)
    subkey = _credential_subkey(keys[version], scope, 'fingerprint')
    return hmac.new(subkey, aad + b'\0' + plaintext.encode('utf-8'), hashlib.sha256).hexdigest()[:24]


def encrypt_credential(settings, app_secret, plaintext, *, scope, connection_id, generation, user_id=None):
    version, keys = _keyring(settings, app_secret, scope)
    aad = _credential_aad(version, scope, connection_id, generation, user_id)
    nonce = os.urandom(12)
    cipher = AESGCM(_credential_subkey(keys[version], scope, 'aes-256-gcm'))
    data = cipher.encrypt(nonce, plaintext.encode('utf-8'), aad)
    return 'v2.' + version + '.' + base64.urlsafe_b64encode(nonce + data).decode('ascii')


def decrypt_credential(settings, app_secret, ciphertext, *, scope, connection_id, generation, user_id=None):
    _, keys = _keyring(settings, app_secret, scope)
    try:
        scheme, version, encoded = ciphertext.split('.')
        if scheme != 'v2' or version not in keys:
            raise _unreadable()
        aad = _credential_aad(version, scope, connection_id, generation, user_id)
        raw = base64.b64decode(encoded, altchars=b'-_', validate=True)
        if len(raw) < 28:
            raise _unreadable()
        cipher = AESGCM(_credential_subkey(keys[version], scope, 'aes-256-gcm'))
        return cipher.decrypt(raw[:12], raw[12:], aad).decode('utf-8')
    except (AttributeError, ValueError, TypeError, InvalidTag, Base64Error):
        raise _unreadable() from None


def decrypt_legacy_user_key(settings, app_secret, ciphertext, *, user_id):
    """Decode only an existing, owner-verified UserAIKey row during migration."""
    if type(user_id) is not int or user_id < 1 or not isinstance(ciphertext, str) or '.' in ciphertext:
        raise _unreadable()
    try:
        raw = base64.b64decode(ciphertext, validate=True)
    except (ValueError, Base64Error):
        raise _unreadable() from None
    if len(raw) < 28:
        raise _unreadable()
    # Legacy deployments used the current AI master or, when unset, the JWT secret.
    previous = settings.ai_key_enc_previous
    if not isinstance(previous, dict) or len(previous) > 32:
        raise _invalid_keyring()
    for secret in [settings.ai_key_enc_secret, *previous.values(), app_secret]:
        if not isinstance(secret, str) or not secret:
            continue
        try:
            return AESGCM(_key(secret)).decrypt(raw[:12], raw[12:], str(user_id).encode()).decode()
        except (InvalidTag, UnicodeDecodeError):
            continue
    raise _unreadable()
