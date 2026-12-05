"""Owner-only authentication primitives; never issue ordinary user sessions."""
import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from datetime import timedelta

import jwt
from fastapi import Depends, Request
from sqlalchemy import select

from ..deps import get_db
from ..errors import ApiError
from ..models import AdminPrincipal, AdminSession, AdminSecurityEvent
from ..time import utcnow
from . import ai_key
from .security import hash_password
from .transient import digest


def normalized_username(value):
    result = value.strip().lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.@+-]{2,79}', result):
        raise ValueError('Owner 用户名须为 3–80 位 ASCII 字符')
    return result


def totp_code(secret, counter, digits=6):
    key = base64.b32decode(secret.upper(), casefold=True)
    mac = hmac.new(key, struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = mac[-1] & 15
    number = struct.unpack('>I', mac[offset:offset+4])[0] & 0x7fffffff
    return str(number % (10**digits)).zfill(digits)


def matching_counter(secret, code, now=None):
    if not isinstance(code, str) or not re.fullmatch(r'[0-9]{6}', code):
        return None
    counter = int((time.time() if now is None else now) // 30)
    for step in (counter, counter-1, counter+1):
        if step >= 0 and hmac.compare_digest(totp_code(secret, step), code):
            return step
    return None


def event(db, principal_id, action, session_id=None):
    row = AdminSecurityEvent(id=secrets.token_hex(16), principal_id=principal_id,
                             action=action, session_id=session_id)
    db.add(row)
    return row.id


def provision(db, settings, username, password, secret, code):
    """Explicit offline enrollment only; no HTTP registration or default Owner."""
    username = normalized_username(username)
    if not 12 <= len(password.encode()) <= 72:
        raise ValueError('Owner 密码须为 12–72 字节')
    secret = secret.strip().upper()
    if not re.fullmatch(r'[A-Z2-7]{32}', secret):
        raise ValueError('TOTP 密钥须为 32 位 Base32（160 bit）')
    counter = matching_counter(secret, code)
    if counter is None:
        raise ValueError('TOTP 验证失败')
    if (len(settings.owner_mfa_secret) < 48
            or settings.owner_mfa_secret in (settings.jwt_secret,settings.owner_jwt_secret)):
        raise ValueError('必须配置独立的 OWNER_MFA_SECRET')
    if db.scalar(select(AdminPrincipal.id).where(AdminPrincipal.username == username)):
        raise ValueError('Owner 身份已存在，不覆盖原凭据')
    principal_id = secrets.token_hex(16)
    principal = AdminPrincipal(id=principal_id, username=username,
        password_hash=hash_password(password),
        totp_cipher=ai_key.encrypt(settings.owner_mfa_secret, secret, 'owner-mfa:'+principal_id),
        last_totp_counter=counter)
    db.add(principal); db.flush()
    event(db, principal_id, 'owner.enrolled')
    return principal


def issue(request, db, principal):
    now = utcnow()
    expires = now + timedelta(seconds=request.app.state.settings.owner_session_seconds)
    token_id = secrets.token_hex(32)
    session_id = secrets.token_hex(16)
    session = AdminSession(id=session_id, principal_id=principal.id,
        token_digest=digest(token_id), credential_version=principal.credential_version,
        created_at=now, mfa_at=now, expires_at=expires,
        device_label=request.headers.get('user-agent', '')[:120])
    db.add(session)
    settings = request.app.state.settings
    token = jwt.encode({'iss':settings.jwt_issuer+':owner','aud':settings.jwt_audience+':owner',
        'sub':principal.id,'kind':'owner_access','sid':session_id,'jti':token_id,
        'ver':principal.credential_version,'amr':['pwd','otp'],'iat':now,'exp':expires},
        settings.owner_jwt_secret, algorithm='HS256')
    receipt = event(db, principal.id, 'owner.login', session_id)
    return {'access_token':token, 'expires_in':settings.owner_session_seconds,
            'principal':{'id':principal.id,'username':principal.username},'receipt_id':receipt}


def require_owner(request: Request, db=Depends(get_db)):
    settings = request.app.state.settings
    if not settings.owner_auth_enabled:
        raise ApiError(404,40401,'入口未开放')
    header = request.headers.get('authorization','')
    try:
        if not header.startswith('Bearer '): raise ValueError('Missing owner token')
        claims = jwt.decode(header[7:], settings.owner_jwt_secret, algorithms=['HS256'],
            issuer=settings.jwt_issuer+':owner', audience=settings.jwt_audience+':owner',
            options={'require':['exp','iat','iss','aud','sub','kind','sid','jti','ver','amr']})
        if (claims['kind'] != 'owner_access' or claims['amr'] != ['pwd','otp']
                or not all(isinstance(claims[k],str) for k in ('sub','sid','jti'))
                or type(claims['ver']) is not int): raise ValueError('Invalid owner claims')
        principal = db.get(AdminPrincipal, claims['sub'])
        session = db.get(AdminSession, claims['sid'])
        if (not principal or principal.status != 'active' or not session
                or principal.credential_version != claims['ver']
                or session.principal_id != principal.id or session.revoked_at
                or session.expires_at <= utcnow() or not session.mfa_at
                or session.mfa_at < session.created_at or session.mfa_at > utcnow()
                or session.credential_version != claims['ver']
                or not hmac.compare_digest(session.token_digest, digest(claims['jti']))):
            raise ValueError('Inactive owner session')
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise ApiError(401,40101,'请重新进行 Owner 密码和二次验证') from None
    request.state.owner_principal_id = principal.id
    request.state.owner_session_id = session.id
    return principal, session
