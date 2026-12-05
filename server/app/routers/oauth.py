"""第三方登录骨架：微信 / QQ / 手机号。

一期只开放 email；其余渠道代码完整保留，由 `AUTH_CHANNELS` 开关控制：
渠道未启用时统一返回 403「暂未开放」，前端按 /config/public 下发值灰显入口。
"""

import json
import secrets
import base64
import hashlib
from urllib.parse import quote, urlencode

import httpx
from fastapi import APIRouter, Depends, Path, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from ..deps import audit, clock, decode, get_current_user, get_db
from ..database import begin_development_transaction
from ..errors import ApiError, ok
from ..models import LoginLog, RefreshToken, User, UserAuth
from ..schemas.account import OAuthBindingInput, OAuthTicketInput, PhoneCodeInput, PhoneVerifyInput
from ..services.security import REFRESH_COOKIE, clear_refresh_cookie, hash_password, issue_session
from ..services.auth_binding import binding_actor, verify_retained_password
from ..services.session_security import require_active_session, revoke_all_user_sessions
from ..serializers import iso
from ..services.transient import digest
from ..services import google_oidc, microsoft_oidc
from .public import config_get

router = APIRouter(prefix="/api/v1/auth", tags=["oauth"])

PROVIDERS = {"wechat": "微信", "qq": "QQ", "phone": "手机号", "github": "GitHub", "google": "Google", "microsoft": "Microsoft"}
OIDC_PROVIDERS = {'google', 'microsoft'}
BINDABLE = {'github'} | OIDC_PROVIDERS
COMPLETION_COOKIE = 'yanshi_oauth_completion'
COMPLETION_PATH = '/api/v1/auth/oauth/complete'


def _provider_client_id(settings, provider):
    return getattr(settings, provider + '_client_id')


def _provider_authority(settings, provider):
    return settings.microsoft_tenant if provider == 'microsoft' else None


async def _provider_profile(request, provider, code, expected):
    if provider in OIDC_PROVIDERS:
        adapter = google_oidc if provider == 'google' else microsoft_oidc
        return await adapter.profile(request, code, _callback_url(request, provider),
                                         expected.get('pkce_verifier', ''), expected.get('nonce', ''))
    return await _github_profile(request.app.state.settings, code, _callback_url(request, provider), expected.get('pkce_verifier', ''))


def _require_channel(request: Request, provider: str):
    if provider not in PROVIDERS:
        raise ApiError(404, 40401, "未知的登录方式")
    if provider not in request.app.state.settings.enabled_auth_channels:
        raise ApiError(403, 40301, f"{PROVIDERS[provider]}登录暂未开放")


def _callback_url(request: Request, provider: str) -> str:
    origin = request.app.state.settings.public_origin.rstrip("/")
    return f"{origin}/api/v1/auth/oauth/{provider}/callback"


def _oauth_email(provider: str, uid: str) -> str:
    safe = "".join(ch for ch in uid if ch.isalnum())[:32] or secrets.token_hex(8)
    return f"{provider}_{safe}@oauth.local"


def _get_or_create_user(
    db, request, provider, uid, nickname, avatar="", phone=None, accepted_terms=False, verified_email=None
):
    row = db.scalar(
        select(UserAuth).where(
            UserAuth.provider == provider, UserAuth.provider_uid == uid
        )
    )
    if row:
        user = db.get(User, row.user_id)
        if not user or user.status in ("banned", "deleted"):
            raise ApiError(403, 40302, "账号不可用", "请联系管理员")
        if provider in OIDC_PROVIDERS and user.role == 'admin':
            raise ApiError(403, 40301, '后台身份请使用独立的安全管理流程')
        return user, False
    if provider in OIDC_PROVIDERS:
        raise ApiError(409, 40901, '请先使用原账号登录，再在账号设置中绑定 '+PROVIDERS[provider])
    # 邮箱是供应商提供的联系方式，不是原平台账号对新增登录方式的绑定授权。
    if provider == "github" and verified_email:
        existing = db.scalar(select(User).where(func.lower(User.email) == verified_email.casefold()))
        if existing:
            raise ApiError(409, 40901, "请先登录原账号，再绑定此登录方式")
    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请联系管理员创建账号")

    if not accepted_terms:
        raise ApiError(400, 40001, "新账号请先同意用户协议与隐私政策")
    name = (nickname or "").strip()[:40] or f"{PROVIDERS[provider]}用户"
    if len(name) < 2:
        name = "研友"
    from ..services.admission import check_capacity

    check_capacity(db, request.app.state.settings)
    user = User(
        email=verified_email or _oauth_email(provider, uid),
        phone=phone,
        nickname=name,
        password_hash=hash_password(secrets.token_urlsafe(18)),
        daily_goal_min=300,
        # 同 auth.py：第三方自动注册的新用户 exam_date / exam_year 留空，
        # 等引导里用户自己设，否则守卫永不自动弹出引导。
        exam_year=None,
        exam_date=None,
    )
    try:
        db.add(user)
        db.flush()
    except IntegrityError:
        raise ApiError(409, 40901, "该第三方账号已绑定其他用户") from None
    # 同 auth.py：INSERT 时的 None 会被列默认值覆盖，flush 后显式置空才写 NULL。
    user.exam_date = None
    user.exam_year = None
    db.flush()
    db.add(
        UserAuth(
            user_id=user.id,
            provider=provider,
            provider_uid=uid,
            nickname=nickname or "",
            avatar_url=avatar or "",
        )
    )
    return user, True


def _finish_login(db, request, user, provider, response):
    now = clock(request)
    user.last_login_at = now
    db.add(
        LoginLog(
            user_id=user.id,
            email=user.email,
            result="success",
            ip=request.client.host,
            user_agent=request.headers.get("user-agent", ""),
        )
    )
    audit(db, request, f"auth.oauth_{provider}", user_id=user.id)
    db.commit()
    result = issue_session(request, db, user, response, now)
    db.commit()
    return result


def _oauth_login_response(db, request, response, user, provider):
    if request.query_params.get('format') == 'json':
        return ok(_finish_login(db, request, user, provider, response))
    ticket = secrets.token_urlsafe(24)
    origin = request.app.state.settings.public_origin.rstrip('/')
    redirect = RedirectResponse(f'{origin}/login?oauth_complete=1')
    redirect.delete_cookie('yanshi_oauth_state', path='/api/v1/auth/oauth')
    result = _finish_login(db, request, user, provider, redirect)
    claims = decode(request, result['access_token'], 'access')
    context = {field: claims[field] for field in ('sub', 'sid', 'ver')}
    request.app.state.transient.set('oauth-completion:' + digest(ticket),
                                     json.dumps({'result': result, 'session': context}), 120)
    redirect.set_cookie(COMPLETION_COOKIE, ticket, max_age=120, httponly=True,
                        secure=request.app.state.settings.environment == 'production',
                        samesite='lax', path=COMPLETION_PATH)
    redirect.headers['Referrer-Policy'] = 'no-referrer'
    return redirect


# ---------------------------------------------------------------- 授权入口
@router.get("/oauth/{provider}/authorize")
def authorize(
    provider: str, request: Request, response: Response, accepted_terms: bool = False
):
    return _start_authorization(provider, request, response, accepted_terms)


def _start_authorization(provider, request, response, accepted_terms=False, *, binding=None):
    _require_channel(request, provider)
    settings = request.app.state.settings
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    context = {"provider": provider, "accepted_terms": accepted_terms, "pkce_verifier": verifier}
    if provider in OIDC_PROVIDERS:
        request.app.state.transient.limit(provider+'-authorize:' + request.client.host, 20, 300)
        context['nonce'] = secrets.token_urlsafe(32)
        context['client_id'] = _provider_client_id(settings, provider)
        context['redirect_uri'] = _callback_url(request, provider)
        context['authority'] = _provider_authority(settings, provider)
    if binding is not None:
        context['binding'] = binding
    request.app.state.transient.set(
        "oauth-state:" + digest(state),
        json.dumps(context),
        600,
    )
    redirect_uri = _callback_url(request, provider)

    if provider in OIDC_PROVIDERS:
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        endpoint = google_oidc.AUTHORIZATION_URL if provider == 'google' else microsoft_oidc.authorization_url(settings.microsoft_tenant)
        url = endpoint + '?' + urlencode({
            'client_id': _provider_client_id(settings, provider), 'redirect_uri': redirect_uri,
            'response_type': 'code', 'scope': 'openid email profile', 'state': state,
            'nonce': context['nonce'], 'code_challenge': challenge, 'code_challenge_method': 'S256',
            'prompt': 'select_account'})
    elif provider == "github":
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        url = ("https://github.com/login/oauth/authorize"
               f"?client_id={quote(settings.github_client_id,safe='')}&redirect_uri={quote(redirect_uri,safe='')}"
               f"&scope=read%3Auser%20user%3Aemail&state={state}&code_challenge={challenge}&code_challenge_method=S256")
    elif provider == "wechat":
        if not settings.wechat_app_id:
            raise ApiError(503, 50301, "微信登录未配置 AppID")
        url = (
            "https://open.weixin.qq.com/connect/qrconnect"
            f"?appid={settings.wechat_app_id}&redirect_uri={quote(redirect_uri, safe='')}"
            f"&response_type=code&scope=snsapi_login&state={state}#wechat_redirect"
        )
    elif provider == "qq":
        if not settings.qq_app_id:
            raise ApiError(503, 50301, "QQ 登录未配置 AppID")
        url = (
            "https://graph.qq.com/oauth2.0/authorize"
            f"?response_type=code&client_id={settings.qq_app_id}"
            f"&redirect_uri={quote(redirect_uri, safe='')}&state={state}"
        )
    else:
        raise ApiError(400, 40001, "手机号登录请使用短信接口")
    response.set_cookie(
        "yanshi_oauth_state",
        state,
        max_age=600,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        path="/api/v1/auth/oauth",
    )
    return ok({"url": url, "state": state})


@router.get('/bindings')
def list_bindings(request: Request, user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(select(UserAuth).where(UserAuth.user_id == user.id).order_by(UserAuth.id)).all()
    enabled = request.app.state.settings.enabled_auth_channels
    return ok({'items': [{'id': row.id, 'provider': row.provider,
                         'label': PROVIDERS.get(row.provider, '已绑定登录方式'),
                         'nickname': row.nickname or '', 'linked_at': iso(row.created_at),
                         'available': row.provider in enabled} for row in rows],
               'can_bind_github': user.role != 'admin' and 'github' in enabled,
               'can_bind_google': user.role != 'admin' and 'google' in enabled,
               'can_bind_microsoft': user.role != 'admin' and 'microsoft' in enabled,
               'requires_password_verification': True})


@router.post('/bindings/{provider}/authorize')
def authorize_provider_binding(provider: str, body: OAuthBindingInput, request: Request, response: Response,
                             user=Depends(get_current_user), db=Depends(get_db)):
    if provider not in BINDABLE:
        raise ApiError(404, 40401, '此登录方式暂不支持绑定')
    _require_channel(request, provider)
    request.app.state.transient.limit(f'oauth-binding:{user.id}', 5, 300)
    db.rollback()
    begin_development_transaction(db)
    actor, claims = binding_actor(request, db, require_access=True)
    verify_retained_password(actor, body.password)
    context = {'user_id': actor.id, 'sid': claims['sid'], 'ver': claims['ver'],
               'client_id': _provider_client_id(request.app.state.settings, provider),
               'redirect_uri': _callback_url(request, provider),
               'authority': _provider_authority(request.app.state.settings, provider)}
    # Do not hold the account lock while the independent transient-state store writes.
    db.rollback()
    result = _start_authorization(provider, request, response, binding=context)
    audit(db, request, 'auth.oauth_bind_started', user_id=context['user_id'], detail=provider)
    db.commit()
    return result


def _check_binding_context(request, db, provider, context):
    if (provider not in BINDABLE or not isinstance(context, dict)
            or context.get('client_id') != _provider_client_id(request.app.state.settings, provider)
            or context.get('authority') != _provider_authority(request.app.state.settings, provider)
            or context.get('redirect_uri') != _callback_url(request, provider)):
        raise ApiError(400, 40001, '绑定配置已变化，请重新发起')
    return binding_actor(request, db, context)[0]


def _complete_binding(request, response, db, provider, uid, nickname, avatar, context):
    begin_development_transaction(db)
    user = _check_binding_context(request, db, provider, context)
    if not isinstance(uid, str) or not uid or len(uid) > 128:
        raise ApiError(502, 50201, '第三方身份校验失败')
    row = db.scalar(select(UserAuth).where(UserAuth.provider == provider, UserAuth.provider_uid == uid).with_for_update())
    already_bound = row is not None
    if row is not None and row.user_id != user.id:
        raise ApiError(409, 40901, '此登录方式无法绑定，请使用原有方式登录')
    try:
        if row is None:
            row = UserAuth(user_id=user.id, provider=provider, provider_uid=uid,
                           nickname=(nickname or '')[:40], avatar_url=(avatar or '')[:500])
            db.add(row)
            db.flush()
        result = {'bound': True, 'provider': provider, 'binding_id': row.id, 'already_bound': already_bound}
        audit(db, request, 'auth.oauth_bind', user_id=user.id,
              detail=json.dumps({'provider': provider, 'binding_id': row.id, 'already_bound': already_bound}))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, '登录方式已变化，请重新验证后绑定') from None
    if request.query_params.get('format') == 'json':
        response.delete_cookie('yanshi_oauth_state', path='/api/v1/auth/oauth')
        return ok(result)
    redirect = RedirectResponse(request.app.state.settings.public_origin.rstrip('/')+'/me/account?binding='+provider, status_code=303)
    redirect.delete_cookie('yanshi_oauth_state', path='/api/v1/auth/oauth')
    return redirect


@router.post('/bindings/{binding_id}/revoke')
def revoke_binding(body: OAuthBindingInput, request: Request, response: Response,
                   binding_id: int = Path(ge=1, le=2**63-1),
                   user=Depends(get_current_user), db=Depends(get_db)):
    request.app.state.transient.limit(f'oauth-binding:{user.id}', 5, 300)
    begin_development_transaction(db)
    actor, _ = binding_actor(request, db, require_access=True)
    verify_retained_password(actor, body.password)
    if 'email' not in request.app.state.settings.enabled_auth_channels:
        raise ApiError(409, 40901, '请先保留并验证其他可用登录方式')
    row = db.scalar(select(UserAuth).where(UserAuth.id == binding_id, UserAuth.user_id == actor.id).with_for_update())
    if row is None:
        raise ApiError(404, 40401, '绑定记录不存在')
    if row.provider not in BINDABLE:
        raise ApiError(400, 40001, '请使用对应登录方式的安全解绑流程')
    db.delete(row)
    revoke_all_user_sessions(db, actor, clock(request))
    audit(db, request, 'auth.oauth_unbind', user_id=actor.id, detail=json.dumps({'provider': row.provider, 'binding_id': binding_id}))
    db.commit()
    clear_refresh_cookie(response)
    return ok({'unbound': True, 'reauthenticate': True})


async def _binding_callback(request, response, db, provider, expected, code):
    """Browser failures return to a fixed local page without provider details."""
    reason = 'failed'
    try:
        _require_channel(request, provider)
        _check_binding_context(request, db, provider, expected['binding'])
        db.rollback()
        if request.query_params.get('error') == 'access_denied':
            reason = 'cancelled'
            raise ApiError(400, 40001, '已取消绑定')
        if not code:
            raise ApiError(400, 40001, '缺少授权码')
        uid, nickname, avatar, _ = await _provider_profile(request, provider, code, expected)
        return _complete_binding(request, response, db, provider, uid, nickname, avatar, expected['binding'])
    except ApiError as error:
        db.rollback()
        if request.query_params.get('format') == 'json':
            raise
        if error.status == 401:
            reason = 'session_changed'
        elif error.status == 409:
            reason = 'conflict'
        elif error.status in (403, 502, 503):
            reason = 'unavailable'
        origin = request.app.state.settings.public_origin.rstrip('/')
        redirect = RedirectResponse(origin + '/me/account?binding_error=' + reason, status_code=303)
        redirect.delete_cookie('yanshi_oauth_state', path='/api/v1/auth/oauth')
        return redirect


@router.get("/oauth/{provider}/callback")
async def callback(
    request: Request,
    response: Response,
    provider: str,
    code: str = "",
    state: str = "",
    db=Depends(get_db),
):
    if provider == "phone":
        _require_channel(request, provider)
        raise ApiError(400, 40001, "手机号登录请使用短信接口")

    # Preserve closed-channel errors for unsolicited callbacks. A valid stored
    # binding intent may instead return its browser to the fixed account page.
    if provider not in request.app.state.settings.enabled_auth_channels and (
        not state or not secrets.compare_digest(request.cookies.get('yanshi_oauth_state', ''), state)
    ):
        _require_channel(request, provider)

    store = request.app.state.transient
    if not state or not secrets.compare_digest(
        request.cookies.get("yanshi_oauth_state", ""), state
    ):
        raise ApiError(400, 40001, "授权状态校验失败，请重新发起登录")
    raw_state = store.consume("oauth-state:" + digest(state))
    try:
        expected = json.loads(raw_state or "{}")
    except ValueError:
        expected = {}
    if not isinstance(expected, dict) or expected.get("provider") != provider:
        raise ApiError(400, 40001, "授权状态校验失败，请重新发起登录")

    settings = request.app.state.settings
    binding = expected.get('binding')
    if binding is not None:
        return await _binding_callback(request, response, db, provider, expected, code)
    if provider in OIDC_PROVIDERS:
        try:
            _require_channel(request, provider)
            if not code:
                raise ApiError(400,40001,'授权未完成，请重新发起')
            if (expected.get('client_id') != _provider_client_id(settings, provider)
                    or expected.get('authority') != _provider_authority(settings, provider)
                    or expected.get('redirect_uri') != _callback_url(request, provider)):
                raise ApiError(400,40001,'授权配置已变化，请重新发起')
            uid, nickname, avatar, _ = await _provider_profile(request, provider, code, expected)
            if (expected.get('client_id') != _provider_client_id(settings, provider)
                    or expected.get('authority') != _provider_authority(settings, provider)):
                raise ApiError(400,40001,'授权配置已变化，请重新发起')
            user, _ = _get_or_create_user(db, request, provider, uid, nickname, avatar)
        except ApiError as error:
            if request.query_params.get('format') == 'json': raise
            reason = provider + ('_bind_required' if error.status == 409 else '_unavailable')
            redirect = RedirectResponse(settings.public_origin.rstrip('/')+'/login?oauth_error='+reason, status_code=303)
            redirect.delete_cookie('yanshi_oauth_state', path='/api/v1/auth/oauth')
            return redirect
        # A verified, explicitly bound identity continues through normal session issuance.
        return _oauth_login_response(db, request, response, user, provider)
    _require_channel(request, provider)
    if not code:
        raise ApiError(400, 40001, "缺少授权码")
    verified_email = None
    if provider == "github":
        uid, nickname, avatar, verified_email = await _github_profile(settings, code, _callback_url(request,provider), expected.get("pkce_verifier", ""))
    elif provider == "wechat":
        uid, nickname, avatar = await _wechat_profile(settings, code)
    else:
        uid, nickname, avatar = await _qq_profile(
            settings, code, _callback_url(request, provider)
        )

    user, _ = _get_or_create_user(
        db,
        request,
        provider,
        uid,
        nickname,
        avatar,
        accepted_terms=bool(expected.get("accepted_terms")),
        verified_email=verified_email,
    )
    return _oauth_login_response(db, request, response, user, provider)


@router.post('/oauth/complete')
def complete_oauth(request: Request, response: Response, db=Depends(get_db)):
    if request.app.state.settings.auth_password_only:
        raise ApiError(403,40301,'内测期间仅支持账号密码登录')
    ticket = request.cookies.get(COMPLETION_COOKIE, '')
    if not ticket or len(ticket) > 128:
        raise ApiError(400,40001,'登录凭据已失效，请重新发起')
    raw = request.app.state.transient.consume('oauth-completion:' + digest(ticket))
    try: payload = json.loads(raw or '{}')
    except ValueError: payload = {}
    if not isinstance(payload, dict) or not isinstance(payload.get('session'), dict) or not isinstance(payload.get('result'), dict):
        raise ApiError(400,40001,'登录凭据已失效，请重新发起')
    _validate_login_completion(request, db, payload['result'], payload['session'])
    response.delete_cookie(COMPLETION_COOKIE, path=COMPLETION_PATH)
    return ok(payload['result'])


def _validate_login_completion(request, db, result, context=None):
    if context is None:
        context = decode(request, result.get('access_token', ''), 'access')
    claims = decode(request, request.cookies.get(REFRESH_COOKIE, ''), 'refresh')
    require_active_session(request, db, claims)
    if any(claims.get(field) != context.get(field) for field in ('sub', 'sid', 'ver')):
        raise ApiError(401,40101,'登录会话已变化，请重新发起')
    user = db.get(User, int(claims['sub']))
    row = db.get(RefreshToken, digest(claims['jti']))
    if (not user or user.status != 'active' or user.token_version != claims['ver']
            or not row or row.user_id != user.id or row.revoked_at is not None or row.expires_at <= clock(request)):
        raise ApiError(401,40101,'登录会话已失效，请重新发起')


@router.post("/oauth/exchange")
def exchange_ticket(body: OAuthTicketInput, request: Request, db=Depends(get_db)):
    if request.app.state.settings.auth_password_only:
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录")
    key = "oauth-ticket:" + digest(body.ticket)
    store = request.app.state.transient
    raw = store.consume(key)
    if not raw:
        raise ApiError(400, 40001, "登录票据无效或已过期")
    try:
        result = json.loads(raw)
    except ValueError:
        raise ApiError(400, 40001, "登录票据无效") from None
    if not isinstance(result, dict):
        raise ApiError(400,40001,'登录票据无效')
    _validate_login_completion(request, db, result)
    return ok(result)


# ---------------------------------------------------------------- 手机号
@router.post("/phone/send-code")
def phone_send_code(body: PhoneCodeInput, request: Request):
    _require_channel(request, "phone")
    store = request.app.state.transient
    store.limit("phone-minute:" + digest(body.phone), 1, 60)
    store.limit("phone-day:" + digest(body.phone), 10, 86400)
    store.limit("phone-ip:" + request.client.host, 20, 3600)
    code = f"{secrets.randbelow(1000000):06}"
    _send_sms(request.app.state.settings, body.phone, code)
    store.set("phone-code:" + digest(body.phone), digest(code), 300)
    return ok({"sent": True})


@router.post("/phone/verify-code")
def phone_verify_code(
    body: PhoneVerifyInput, request: Request, response: Response, db=Depends(get_db)
):
    _require_channel(request, "phone")
    store = request.app.state.transient
    if not store.verify("phone-code:" + digest(body.phone), digest(body.code), 5):
        raise ApiError(400, 40001, "验证码错误或过期")

    row = db.scalar(
        select(UserAuth).where(
            UserAuth.provider == "phone", UserAuth.provider_uid == body.phone
        )
    )
    if row:
        user = db.get(User, row.user_id)
        if not user or user.status in ("banned", "deleted"):
            raise ApiError(403, 40302, "账号不可用", "请联系管理员")
    else:
        user = db.scalar(
            select(User).where(User.phone == body.phone, User.status != "deleted")
        )
        if user is None:
            user, _ = _get_or_create_user(
                db,
                request,
                "phone",
                body.phone,
                f"研友{body.phone[-4:]}",
                phone=body.phone,
                accepted_terms=body.accepted_terms,
            )
        else:
            db.add(UserAuth(user_id=user.id, provider="phone", provider_uid=body.phone))
    return ok(_finish_login(db, request, user, "phone", response))


# ---------------------------------------------------------------- 提供商适配
async def _wechat_profile(settings, code):
    if not (settings.wechat_app_id and settings.wechat_app_secret):
        raise ApiError(503, 50301, "微信登录未配置 AppID / Secret")
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            token = await client.get(
                "https://api.weixin.qq.com/sns/oauth2/access_token",
                params={
                    "appid": settings.wechat_app_id,
                    "secret": settings.wechat_app_secret,
                    "code": code,
                    "grant_type": "authorization_code",
                },
            )
            data = token.json()
            if data.get("errcode") or not data.get("access_token"):
                raise ApiError(502, 50201, "微信授权失败，请重试")
            info = await client.get(
                "https://api.weixin.qq.com/sns/userinfo",
                params={
                    "access_token": data["access_token"],
                    "openid": data["openid"],
                    "lang": "zh_CN",
                },
            )
            profile = info.json()
            if profile.get("errcode"):
                raise ApiError(502, 50201, "微信用户信息获取失败")
            return (
                data.get("unionid") or data["openid"],
                profile.get("nickname", ""),
                profile.get("headimgurl", ""),
            )
    except httpx.HTTPError:
        raise ApiError(502, 50201, "微信服务连接失败，请稍后重试") from None


async def _qq_profile(settings, code, redirect_uri):
    if not (settings.qq_app_id and settings.qq_app_secret):
        raise ApiError(503, 50301, "QQ 登录未配置 AppID / Secret")
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            token = await client.get(
                "https://graph.qq.com/oauth2.0/token",
                params={
                    "grant_type": "authorization_code",
                    "client_id": settings.qq_app_id,
                    "client_secret": settings.qq_app_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "fmt": "json",
                },
            )
            data = token.json()
            if not data.get("access_token"):
                raise ApiError(502, 50201, "QQ 授权失败，请重试")
            me = await client.get(
                "https://graph.qq.com/oauth2.0/me",
                params={"access_token": data["access_token"], "fmt": "json"},
            )
            openid = (me.json() or {}).get("openid")
            if not openid:
                raise ApiError(502, 50201, "QQ 用户标识获取失败")
            info = await client.get(
                "https://graph.qq.com/user/get_user_info",
                params={
                    "access_token": data["access_token"],
                    "oauth_consumer_key": settings.qq_app_id,
                    "openid": openid,
                },
            )
            profile = info.json()
            if profile.get("ret") not in (0, None):
                raise ApiError(502, 50201, "QQ 用户信息获取失败")
            return (
                openid,
                profile.get("nickname", ""),
                profile.get("figureurl_qq_2", ""),
            )
    except httpx.HTTPError:
        raise ApiError(502, 50201, "QQ 服务连接失败，请稍后重试") from None


def _send_sms(settings, phone, code):
    from ..services.sms import send_sms

    return send_sms(settings, phone, code)


async def _github_profile(settings, code, redirect_uri, verifier):
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post("https://github.com/login/oauth/access_token",
                headers={"Accept":"application/json"}, data={"client_id":settings.github_client_id,
                "client_secret":settings.github_client_secret,"code":code,"redirect_uri":redirect_uri,
                "code_verifier":verifier})
            response.raise_for_status()
            token = response.json().get("access_token")
            if not token: raise ValueError("OAuth token unavailable")
            headers={"Authorization":"Bearer "+token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}
            response=await client.get("https://api.github.com/user",headers=headers)
            response.raise_for_status(); profile=response.json()
            response=await client.get("https://api.github.com/user/emails",headers=headers)
            response.raise_for_status(); emails=response.json()
            verified=[row for row in emails if row.get("verified") is True and isinstance(row.get("email"),str) and "@" in row["email"]]
            if not verified: raise ApiError(403,40301,"请先在 GitHub 验证邮箱后再登录")
            email=next((row["email"] for row in verified if row.get("primary") is True),verified[0]["email"]).strip().casefold()
            uid=str(int(profile["id"]))
            if int(uid)<=0: raise ValueError("Invalid GitHub user ID")
            return uid,profile.get("name") or profile.get("login") or "GitHub研友",profile.get("avatar_url") or "",email
    except ApiError:
        raise
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        raise ApiError(502,50201,"GitHub 登录暂时不可用，请稍后重试") from None
