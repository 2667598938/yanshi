"""Independent Owner authentication entry; legacy admin APIs are not migrated here."""
import json
import secrets
from fastapi import APIRouter, Depends, Request, Response, Query
from pydantic import BaseModel, Field, SecretStr, StrictBool
from sqlalchemy import select
from cryptography.exceptions import InvalidTag

from ..database import begin_development_transaction
from ..deps import get_db
from ..errors import ApiError, ok
from ..models import AdminPrincipal, AdminSession
from ..serializers import iso
from ..time import utcnow
from ..services import ai_key, owner_security as security
from ..services.security import verify_password
from ..services.transient import digest

router = APIRouter(prefix='/api/v1/owner/auth', tags=['owner-auth'])
COOKIE = 'yanshi_owner_challenge'
COOKIE_PATH = '/api/v1/owner/auth/mfa'


class PasswordInput(BaseModel):
    username: str = Field(min_length=3,max_length=80)
    password: SecretStr = Field(min_length=1,max_length=72)


class MFAInput(BaseModel):
    code: SecretStr = Field(min_length=6,max_length=6)


def enabled(request):
    if not request.app.state.settings.owner_auth_enabled:
        raise ApiError(404,40401,'入口未开放')
    # JSON + strict same-origin checks. No cross-site login/session changes.
    origin = request.headers.get('origin')
    if (origin and origin != request.app.state.settings.public_origin.rstrip('/')
            or request.headers.get('sec-fetch-site') == 'cross-site'):
        raise ApiError(403,40301,'请在本站完成 Owner 验证')


@router.post('/login')
def login(body: PasswordInput, request: Request, response: Response, db=Depends(get_db)):
    enabled(request)
    store = request.app.state.transient
    store.limit('owner-login-ip:'+request.client.host,20,300)
    try: username = security.normalized_username(body.username)
    except ValueError: raise ApiError(401,40101,'Owner 账号或密码错误') from None
    store.limit('owner-login-name:'+digest(username),5,300)
    principal = db.scalar(select(AdminPrincipal).where(AdminPrincipal.username == username))
    # Do the same password work even for an unknown identity.
    dummy = '$2b$12$hZYtX5vTZrTMdfFymSr4Eu4oWCDNsPJGwR7E2v6gzCC0PoyZ5mVJe'
    valid = verify_password(body.password.get_secret_value(), principal.password_hash if principal else dummy)
    if not principal or not valid or principal.status != 'active':
        raise ApiError(401,40101,'Owner 账号或密码错误')
    payload = {'id':principal.id,'ver':principal.credential_version}
    db.rollback()  # release database reads before independent challenge write
    old = request.cookies.get(COOKIE)
    if old: store.consume('owner-login:'+digest(old))
    ticket = secrets.token_urlsafe(32)
    store.set('owner-login:'+digest(ticket),json.dumps(payload),120)
    response.set_cookie(COOKIE,ticket,max_age=120,httponly=True,
                        secure=request.app.state.settings.environment=='production',
                        samesite='strict',path=COOKIE_PATH)
    response.headers['Cache-Control']='no-store'
    return ok({'mfa_required':True,'expires_in':120})


@router.post('/mfa')
def mfa(body: MFAInput, request: Request, response: Response, db=Depends(get_db)):
    enabled(request)
    store = request.app.state.transient
    store.limit('owner-mfa-ip:'+request.client.host,20,300)
    ticket = request.cookies.get(COOKIE,'')
    payload = store.consume('owner-login:'+digest(ticket)) if ticket else None
    if not payload: raise ApiError(401,40101,'验证已过期，请重新输入 Owner 密码')
    context = json.loads(payload)
    # One password challenge permits one TOTP attempt. Failure requires password again.
    begin_development_transaction(db)
    principal = db.scalar(select(AdminPrincipal).where(AdminPrincipal.id==context['id']).with_for_update())
    if not principal or principal.status!='active' or principal.credential_version!=context['ver']:
        raise ApiError(401,40101,'验证已失效，请重新输入 Owner 密码')
    try:
        secret = ai_key.decrypt(request.app.state.settings.owner_mfa_secret,
                                principal.totp_cipher,'owner-mfa:'+principal.id)
        counter = security.matching_counter(secret,body.code.get_secret_value())
    except (InvalidTag,ValueError,TypeError):
        counter = None
    if counter is None or counter <= principal.last_totp_counter:
        receipt = security.event(db,principal.id,'owner.mfa_failed')
        db.commit()
        raise ApiError(401,40101,'二次验证失败，请重新输入密码并使用新验证码',data={'receipt_id':receipt})
    principal.last_totp_counter = counter
    result = security.issue(request,db,principal)
    db.commit()
    response.delete_cookie(COOKIE,path=COOKIE_PATH)
    response.headers['Cache-Control']='no-store'
    return ok(result)


@router.get('/me')
def me(response: Response, owner=Depends(security.require_owner)):
    principal,session = owner
    response.headers['Cache-Control']='no-store'
    return ok({'id':principal.id,'username':principal.username,'mfa':True,
               'session_id':session.id,'expires_at':iso(session.expires_at)})


@router.get('/sessions')
def sessions(response: Response, page: int = Query(default=1,ge=1,le=10000), owner=Depends(security.require_owner),db=Depends(get_db)):
    principal,current = owner
    rows = db.scalars(select(AdminSession).where(AdminSession.principal_id==principal.id,
        AdminSession.revoked_at.is_(None),AdminSession.expires_at>utcnow(),
        AdminSession.credential_version==principal.credential_version)
        .order_by(AdminSession.created_at.desc(),AdminSession.id).offset((page-1)*20).limit(21)).all()
    response.headers['Cache-Control']='no-store'
    return ok({'page':page,'has_more':len(rows)>20,'items':[{'id':row.id,'current':row.id==current.id,'device_label':row.device_label,
                        'created_at':iso(row.created_at),'expires_at':iso(row.expires_at)} for row in rows[:20]]})


@router.post('/sessions/{session_id}/revoke')
def revoke(session_id: str, request: Request, response: Response,
           owner=Depends(security.require_owner),db=Depends(get_db)):
    enabled(request)
    principal,current = owner
    if (utcnow()-current.mfa_at).total_seconds()>300:
        raise ApiError(403,40301,'请在当前页面重新验证 Owner 身份')
    # Restart under a write transaction and revalidate the actor after acquiring its lock.
    principal_id, actor_id, version = principal.id, current.id, current.credential_version
    db.rollback()
    begin_development_transaction(db)
    locked = db.scalar(select(AdminPrincipal).where(AdminPrincipal.id==principal_id).with_for_update())
    actor = db.get(AdminSession,actor_id,populate_existing=True)
    if (not locked or locked.status!='active' or locked.credential_version!=version
            or not actor or actor.revoked_at or actor.expires_at<=utcnow()):
        raise ApiError(401,40101,'请重新登录 Owner')
    target = db.scalar(select(AdminSession).where(AdminSession.id==session_id,
                                                 AdminSession.principal_id==locked.id).with_for_update())
    if not target: raise ApiError(404,40401,'会话不存在')
    if not target.revoked_at: target.revoked_at=utcnow()
    receipt = security.event(db,locked.id,'owner.session_revoked',target.id)
    db.commit()
    response.headers['Cache-Control']='no-store'
    return ok({'receipt_id':receipt,'current':target.id==actor.id,'revoked':True})


class ReauthenticationInput(BaseModel):
    password: SecretStr = Field(min_length=1,max_length=72)
    code: SecretStr = Field(min_length=6,max_length=6)


@router.post('/reauthenticate')
def reauthenticate(body: ReauthenticationInput,request: Request,response: Response,
                   owner=Depends(security.require_owner),db=Depends(get_db)):
    enabled(request)
    principal,current=owner
    principal_id,session_id,version=principal.id,current.id,current.credential_version
    token_digest=current.token_digest
    db.rollback()
    store=request.app.state.transient
    store.limit('owner-reauth-ip:'+request.client.host,20,300)
    store.limit('owner-reauth-principal:'+principal_id,5,300)
    begin_development_transaction(db)
    principal=db.scalar(select(AdminPrincipal).where(AdminPrincipal.id==principal_id).with_for_update())
    current=db.get(AdminSession,session_id,populate_existing=True)
    now=utcnow()
    if (not principal or principal.status!='active' or principal.credential_version!=version
            or not current or current.principal_id!=principal_id or current.revoked_at
            or current.expires_at<=now or current.credential_version!=version
            or current.token_digest!=token_digest):
        raise ApiError(401,40101,'Owner 会话已失效，请重新登录')
    valid_password=verify_password(body.password.get_secret_value(),principal.password_hash)
    try:
        secret=ai_key.decrypt(request.app.state.settings.owner_mfa_secret,
                              principal.totp_cipher,'owner-mfa:'+principal_id)
        counter=security.matching_counter(secret,body.code.get_secret_value())
    except (InvalidTag,ValueError,TypeError):
        counter=None
    if not valid_password or counter is None or counter<=principal.last_totp_counter:
        receipt=security.event(db,principal_id,'owner.reauth_failed',session_id)
        db.commit()
        raise ApiError(403,40312,'验证未通过，请核对密码并使用未用过的新验证码',data={'receipt_id':receipt})
    principal.last_totp_counter=counter
    current.mfa_at=now
    receipt=security.event(db,principal_id,'owner.reauthenticated',session_id)
    db.commit()
    response.headers['Cache-Control']='no-store'
    return ok({'receipt_id':receipt,'session_id':session_id,'mfa_at':iso(now),
               'expires_at':iso(current.expires_at)})


class OwnerPasswordChangeInput(BaseModel):
    current_password: SecretStr = Field(min_length=1,max_length=72)
    new_password: SecretStr = Field(min_length=1,max_length=72)


class RevokeAllInput(BaseModel):
    password: SecretStr = Field(min_length=1,max_length=72)
    confirm_all: StrictBool


def sensitive_owner(request,db,owner,purpose):
    enabled(request)
    principal,current=owner
    principal_id,session_id,version,token_digest=principal.id,current.id,current.credential_version,current.token_digest
    db.rollback()
    store=request.app.state.transient
    store.limit('owner-'+purpose+'-ip:'+request.client.host,20,300)
    store.limit('owner-'+purpose+'-principal:'+principal_id,5,300)
    begin_development_transaction(db)
    principal=db.scalar(select(AdminPrincipal).where(AdminPrincipal.id==principal_id).with_for_update())
    current=db.get(AdminSession,session_id,populate_existing=True)
    now=utcnow()
    if (not principal or principal.status!='active' or principal.credential_version!=version
            or not current or current.principal_id!=principal_id or current.revoked_at
            or current.expires_at<=now or current.credential_version!=version
            or current.token_digest!=token_digest):
        raise ApiError(401,40101,'Owner 会话已失效，请重新登录')
    if (now-current.mfa_at).total_seconds()>300:
        raise ApiError(403,40301,'请先在当前页面重新验证 Owner 身份')
    return principal,current,now


def revoke_principal_sessions(db,principal,now):
    from sqlalchemy import update
    principal.credential_version+=1
    return db.execute(update(AdminSession).where(AdminSession.principal_id==principal.id,
        AdminSession.revoked_at.is_(None)).values(revoked_at=now)).rowcount


def password_proof(db,principal,current,password,action):
    if not verify_password(password,principal.password_hash):
        receipt=security.event(db,principal.id,action+'.failed',current.id)
        db.commit()
        raise ApiError(403,40312,'当前 Owner 密码验证失败',data={'receipt_id':receipt})


@router.post('/password')
def change_owner_password(body: OwnerPasswordChangeInput,request: Request,response: Response,
                          owner=Depends(security.require_owner),db=Depends(get_db)):
    new_password=body.new_password.get_secret_value()
    if not 12<=len(new_password.encode())<=72:
        raise ApiError(400,40001,'Owner 新密码须为 12–72 字节')
    principal,current,now=sensitive_owner(request,db,owner,'password-change')
    password_proof(db,principal,current,body.current_password.get_secret_value(),'owner.password_change')
    if secrets.compare_digest(new_password.encode(),body.current_password.get_secret_value().encode()):
        raise ApiError(400,40001,'新密码不能与当前密码相同')
    from ..services.security import hash_password
    principal.password_hash=hash_password(new_password)
    count=revoke_principal_sessions(db,principal,now)
    receipt=security.event(db,principal.id,'owner.password_changed',current.id)
    db.commit()
    response.headers['Cache-Control']='no-store'
    return ok({'receipt_id':receipt,'revoked_sessions':count,'reauthentication_required':True})


@router.post('/sessions/revoke-all')
def revoke_all_owner_sessions(body: RevokeAllInput,request: Request,response: Response,
                              owner=Depends(security.require_owner),db=Depends(get_db)):
    if body.confirm_all is not True:
        raise ApiError(400,40001,'请明确确认退出全部 Owner 会话（包含当前会话）')
    principal,current,now=sensitive_owner(request,db,owner,'revoke-all')
    password_proof(db,principal,current,body.password.get_secret_value(),'owner.revoke_all')
    count=revoke_principal_sessions(db,principal,now)
    receipt=security.event(db,principal.id,'owner.sessions_revoked',current.id)
    db.commit()
    response.headers['Cache-Control']='no-store'
    return ok({'receipt_id':receipt,'revoked_sessions':count,'reauthentication_required':True})
