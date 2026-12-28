"""手机和第三方身份验证。首次验证只生成短期意图，确认后由本人再次登录。"""

import base64
import hashlib
import json
import secrets
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.database import begin_development_transaction
from app.deps import audit, clock, get_db
from app.errors import ApiError, ok
from app.infra.services.transient import digest
from app.models import LoginLog, User, UserAuth
from app.models.account import RegistrationProof
from app.modules.account import legal_text
from app.modules.account.routes.auth import CODE_TTL, new_proof, registration_receipt
from app.modules.account.schemas.account import (
    ChannelConfirmation,
    OAuthTicketInput,
    PhoneCodeInput,
    PhoneVerifyInput,
)
from app.modules.account.services.security import issue_session
from app.modules.operations.services.site_config import config_get

router = APIRouter(prefix="/api/v1/auth", tags=["oauth"])

PROVIDERS = {"wechat": "微信", "qq": "QQ", "phone": "手机号", "github": "GitHub"}


def _require_channel(request: Request, provider: str):
    if provider not in PROVIDERS:
        raise ApiError(404, 40401, "未知的登录方式")
    if provider not in request.app.state.settings.enabled_auth_channels:
        raise ApiError(403, 40301, f"{PROVIDERS[provider]}登录暂未开放")


def _callback_url(request: Request, provider: str) -> str:
    origin = request.app.state.settings.public_origin.rstrip("/")
    return f"{origin}/api/v1/auth/oauth/{provider}/callback"


def _bound_link(db, provider, uid):
    if not uid or len(uid) > 128:
        raise ApiError(400, 40001, "身份信息无效")
    row = db.scalar(
        select(UserAuth).where(UserAuth.provider == provider, UserAuth.provider_uid == uid)
    )
    return row


def _bound_user(db, provider, uid):
    row = _bound_link(db, provider, uid)
    if not row:
        return None
    user = db.get(User, row.user_id)
    if not user or user.status != "active" or (provider == "phone" and user.phone != uid):
        raise ApiError(403, 40302, "账号不可用")
    return user


def _check_available(db, provider, uid, email):
    if provider == "phone" and db.scalar(select(User.id).where(User.phone == uid)):
        raise ApiError(409, 40901, "手机号已有归属，请通过原账号核验")
    if email and db.scalar(select(User.id).where(func.lower(User.email) == email.casefold())):
        raise ApiError(409, 40901, "请先使用原账号登录并核验身份，不能自动关联")


def _binding(provider, uid):
    # 与邮箱证明分域。渠道确认不能用作已验证的邮箱恢复证明。
    return "channel\0" + provider + "\0" + uid


def _pending(db, request, provider, uid, nickname, accepted, avatar="", email=None):
    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请联系管理员创建账号")
    if not accepted:
        raise ApiError(400, 40001, "请先阅读并同意用户协议与隐私政策")
    _check_available(db, provider, uid, email)
    token = secrets.token_urlsafe(32)
    # 身份信息仅在现有加密临时存储内短期保存。客户端无权选择或替换身份。
    data = [provider, uid, (nickname or "").strip()[:40], (avatar or "")[:500], email]
    request.app.state.transient.set("channel-register:" + digest(token), json.dumps(data), CODE_TTL)
    proof = new_proof(db, _binding(provider, uid), token, clock(request))
    db.commit()
    return {
        "registration_required": True,
        "intent": token,
        "provider": provider,
        "legal_version": proof.legal_version,
    }


@router.post("/channel-register")
def confirm_channel(
    body: ChannelConfirmation, request: Request, response: Response, db=Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    store = request.app.state.transient
    store.limit("register-ip:" + request.client.host, 10, 3600)
    if not body.confirmed or not body.accepted_terms:
        raise ApiError(400, 40001, "请本人明确确认注册并同意协议")
    key = digest(body.intent)
    raw = store.get("channel-register:" + key)
    invalid = ApiError(400, 40001, "注册验证已失效，请重新验证")
    if not raw:
        raise invalid
    provider, uid, nickname, avatar, email = json.loads(raw)
    _require_channel(request, provider)
    begin_development_transaction(db)
    proof = db.get(RegistrationProof, key, with_for_update=True)
    now = clock(request)
    if not proof or proof.email_hash != digest(_binding(provider, uid)) or proof.expires_at <= now:
        raise invalid
    if proof.legal_version != body.legal_version or body.legal_version != legal_text.LEGAL_VERSION:
        raise ApiError(409, 40902, "协议版本已更新，请重新验证并确认")
    if proof.confirmed_at:
        return registration_receipt(proof)
    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请联系管理员创建账号")
    if _bound_user(db, provider, uid):
        raise ApiError(409, 40901, "已有绑定，请重新登录")
    _check_available(db, provider, uid, email)
    from app.modules.account.services.admission import check_capacity

    check_capacity(db, request.app.state.settings)
    # 旧表要求唯一非空标识。没有邮箱时仅保存不可投递的内部键，不生成邮箱或登录密码。
    user = User(
        email=email or "external:" + secrets.token_hex(16),
        password_hash="!",
        nickname=nickname if len(nickname) >= 2 else PROVIDERS[provider] + "用户",
        phone=uid if provider == "phone" else None,
        daily_goal_min=300,
    )
    try:
        db.add(user)
        db.flush()
        user.exam_date = user.exam_year = None
        db.add(
            UserAuth(
                user_id=user.id,
                provider=provider,
                provider_uid=uid,
                nickname=nickname,
                avatar_url=avatar,
            )
        )
        proof.user_id = user.id
        proof.confirmed_at = now
        audit(
            db,
            request,
            "auth.register",
            user_id=user.id,
            detail=f"provider={provider} legal_version={proof.legal_version}",
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "渠道绑定已变化，请重新验证") from None
    return registration_receipt(proof)


def _finish_login(db, request, user, provider, response):
    now = clock(request)
    user.last_login_at = now
    db.add(
        LoginLog(
            user_id=user.id,
            email=user.contact_email,
            result="success",
            ip=request.client.host,
            user_agent=request.headers.get("user-agent", ""),
        )
    )
    audit(db, request, f"auth.oauth_{provider}", user_id=user.id)
    result = issue_session(request, db, user, response, now)
    db.commit()
    return result


# ---------------------------------------------------------------- 授权入口
@router.get("/oauth/{provider}/authorize")
def authorize(provider: str, request: Request, response: Response, accepted_terms: bool = False):
    _require_channel(request, provider)
    settings = request.app.state.settings
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    request.app.state.transient.set(
        "oauth-state:" + digest(state),
        json.dumps(
            {"provider": provider, "accepted_terms": accepted_terms, "pkce_verifier": verifier}
        ),
        600,
    )
    redirect_uri = _callback_url(request, provider)

    if provider == "github":
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .rstrip(b"=")
            .decode()
        )
        url = (
            "https://github.com/login/oauth/authorize"
            f"?client_id={quote(settings.github_client_id, safe='')}&redirect_uri={quote(redirect_uri, safe='')}"
            f"&scope=read%3Auser%20user%3Aemail&state={state}&code_challenge={challenge}&code_challenge_method=S256"
        )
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


@router.get("/oauth/{provider}/callback")
async def callback(
    request: Request,
    response: Response,
    provider: str,
    code: str = "",
    state: str = "",
    db=Depends(get_db),
):
    _require_channel(request, provider)
    if provider == "phone":
        raise ApiError(400, 40001, "手机号登录请使用短信接口")
    if not code:
        raise ApiError(400, 40001, "缺少授权码")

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
    if expected.get("provider") != provider:
        raise ApiError(400, 40001, "授权状态校验失败，请重新发起登录")

    settings = request.app.state.settings
    verified_email = None
    if provider == "github":
        uid, nickname, avatar, verified_email = await _github_profile(
            settings, code, _callback_url(request, provider), expected.get("pkce_verifier", "")
        )
    elif provider == "wechat":
        uid, nickname, avatar = await _wechat_profile(settings, code)
    else:
        uid, nickname, avatar = await _qq_profile(settings, code, _callback_url(request, provider))

    link = _bound_link(db, provider, uid)
    if link:
        begin_development_transaction(db)
    user = db.get(User, link.user_id, with_for_update=True) if link else None
    if link and (
        not user
        or user.status != "active"
        or not db.scalar(
            select(UserAuth.id)
            .where(
                UserAuth.id == link.id,
                UserAuth.user_id == user.id,
                UserAuth.provider == provider,
                UserAuth.provider_uid == uid,
                UserAuth.created_at == link.created_at,
            )
            .with_for_update()
        )
    ):
        raise ApiError(403, 40302, "账号不可用")
    pending = (
        None
        if user
        else _pending(
            db,
            request,
            provider,
            uid,
            nickname,
            bool(expected.get("accepted_terms")),
            avatar,
            verified_email,
        )
    )
    if request.query_params.get("format") == "json":
        response.headers["Cache-Control"] = "no-store"
        return ok(pending or _finish_login(db, request, user, provider, response))
    # 浏览器只带一次性换票码。未确认的首次登录不写 refresh Cookie。
    ticket = secrets.token_urlsafe(24)
    origin = request.app.state.settings.public_origin.rstrip("/")
    redirect = RedirectResponse(f"{origin}/login?oauth_ticket={ticket}")
    redirect.delete_cookie("yanshi_oauth_state", path="/api/v1/auth/oauth")
    redirect.headers["Cache-Control"] = "no-store"
    redirect.headers["Referrer-Policy"] = "no-referrer"
    # 回调与换票之间可能解绑、冻结或轮换。票中不保存个人资料或预签发会话。
    result = pending or {
        "provider": provider,
        "uid": uid,
        "user_id": user.id,
        "version": user.token_version,
        "binding": link.created_at.isoformat(),
    }
    db.commit()  # 释放账号锁后再写独立的临时票据，消费时重新核验。
    request.app.state.transient.set("oauth-ticket:" + digest(ticket), json.dumps(result), 120)
    return redirect


@router.post("/oauth/exchange")
def exchange_ticket(
    body: OAuthTicketInput, request: Request, response: Response, db=Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    if request.app.state.settings.auth_password_only:
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录")
    key = "oauth-ticket:" + digest(body.ticket)
    store = request.app.state.transient
    raw = store.consume(key)
    if not raw:
        raise ApiError(400, 40001, "登录票据无效或已过期")
    try:
        ticket = json.loads(raw)
        provider = ticket["provider"]
        _require_channel(request, provider)
        if ticket.get("registration_required"):
            return ok(ticket)
        begin_development_transaction(db)
        user = db.get(User, ticket["user_id"], with_for_update=True)
        link = db.scalar(
            select(UserAuth)
            .where(
                UserAuth.provider == provider,
                UserAuth.provider_uid == ticket["uid"],
                UserAuth.user_id == ticket["user_id"],
            )
            .with_for_update()
        )
        if (
            not link
            or not user
            or user.status != "active"
            or user.token_version != ticket["version"]
            or link.created_at.isoformat() != ticket["binding"]
        ):
            raise ApiError(403, 40302, "身份已变化，请重新登录")
    except (ValueError, KeyError, TypeError):
        raise ApiError(400, 40001, "登录票据无效") from None
    return ok(_finish_login(db, request, user, provider, response))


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

    response.headers["Cache-Control"] = "no-store"
    begin_development_transaction(db)
    # 与登录后换绑保持相同锁序。资料中的号码本身不能证明曾同意用它登录。
    user = db.scalar(select(User).where(User.phone == body.phone).with_for_update())
    link = db.scalar(
        select(UserAuth)
        .where(UserAuth.provider == "phone", UserAuth.provider_uid == body.phone)
        .with_for_update()
    )
    if not user and not link:
        db.rollback()
        return ok(
            _pending(
                db, request, "phone", body.phone, "研友" + body.phone[-4:], body.accepted_terms
            )
        )
    if not user or user.status != "active" or (link and link.user_id != user.id):
        raise ApiError(403, 40302, "账号不可用")
    if not link:
        raise ApiError(409, 40901, "缺少有效绑定。请用原登录方式进入账号后重新验证，或联系支持核验")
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
    from app.modules.account.services.sms import send_sms

    return send_sms(settings, phone, code)


async def _github_profile(settings, code, redirect_uri, verifier):
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://github.com/login/oauth/access_token",
                headers={"Accept": "application/json"},
                data={
                    "client_id": settings.github_client_id,
                    "client_secret": settings.github_client_secret,
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": verifier,
                },
            )
            response.raise_for_status()
            token = response.json().get("access_token")
            if not token:
                raise ValueError("OAuth token unavailable")
            headers = {
                "Authorization": "Bearer " + token,
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            response = await client.get("https://api.github.com/user", headers=headers)
            response.raise_for_status()
            profile = response.json()
            response = await client.get("https://api.github.com/user/emails", headers=headers)
            response.raise_for_status()
            emails = response.json()
            verified = [
                row
                for row in emails
                if row.get("verified") is True
                and isinstance(row.get("email"), str)
                and "@" in row["email"]
            ]
            if not verified:
                raise ApiError(403, 40301, "请先在 GitHub 验证邮箱后再登录")
            email = (
                next(
                    (row["email"] for row in verified if row.get("primary") is True),
                    verified[0]["email"],
                )
                .strip()
                .casefold()
            )
            uid = str(int(profile["id"]))
            if int(uid) <= 0:
                raise ValueError("Invalid GitHub user ID")
            return (
                uid,
                profile.get("name") or profile.get("login") or "GitHub研友",
                profile.get("avatar_url") or "",
                email,
            )
    except ApiError:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise ApiError(502, 50201, "GitHub 登录暂时不可用，请稍后重试") from None
