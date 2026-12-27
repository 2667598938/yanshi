import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.database import begin_development_transaction
from app.deps import audit, clock, decode, get_current_user, get_db
from app.errors import ApiError, ok
from app.infra.services.transient import deliver, digest
from app.models import Invite, LoginLog, RefreshToken, User
from app.models.account import RegistrationProof
from app.modules.account import legal_text
from app.modules.account.routes import recovery
from app.modules.account.schemas.account import (
    ChangePasswordInput,
    EmailCodeInput,
    EmailLoginInput,
    LoginInput,
    ProfileUpdate,
    RegisterInput,
    ResetVerifyInput,
    TokenInput,
)
from app.modules.account.services.profile import profile_write
from app.modules.account.services.security import (
    REFRESH_COOKIE,
    clear_refresh_cookie,
    hash_password,
    issue_session,
    user_payload,
    verify_password,
)
from app.modules.operations.services.site_config import config_get

router = APIRouter(prefix="/api/v1", tags=["auth"])

CODE_TTL = 300  # 验证码 5 分钟有效
CODE_MAX_ATTEMPTS = 5  # 输错 5 次作废


def ensure_email_domain(request: Request, email: str) -> None:
    """按配置限制邮箱域名（一期为 QQ 邮箱；留空则不限制）。"""
    raw = request.app.state.settings.auth_email_domains
    allowed = {x.strip().lower() for x in raw.split(",") if x.strip()}
    if allowed and email.rsplit("@", 1)[-1].lower() not in allowed:
        raise ApiError(400, 40001, "仅支持 QQ 邮箱登录")
    if (
        allowed == {"qq.com"}
        and request.app.state.settings.auth_qq_numeric_only
        and not re.fullmatch(r"[1-9]\d{4,10}@qq\.com", email.lower())
    ):
        raise ApiError(400, 40001, "请使用QQ数字邮箱，暂不支持邮箱别名")


def verify_code(store, key: str, code: str) -> bool:
    return store.verify(key, digest(code), CODE_MAX_ATTEMPTS)


# ----------------------------- 邮箱验证码 -----------------------------


@router.post("/auth/email-code")
def email_code(body: EmailCodeInput, request: Request):
    if request.app.state.settings.auth_password_only and body.scene != "reset":
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录，请联系管理员创建账号")
    store = request.app.state.transient
    settings = request.app.state.settings
    email = body.email
    # 注册域名限制不应阻止管理员已创建的账号找回密码。
    if body.scene != "reset":
        ensure_email_domain(request, email)
    store.limit("email-minute:" + digest(email), 1, 60)
    store.limit("email-five-minute:" + digest(email), 3, 300)
    store.limit("email-day:" + digest(email), 10, 86400)
    store.limit("email-ip:" + request.client.host, 20, 3600)

    # 注册邮箱的归属判断发生在验证码校验之后。
    if body.scene == "reset":
        with request.app.state.session_factory() as db:
            subject = db.scalar(select(User).where(User.email == email, User.status != "deleted"))
        # 不公开注册类型。仅第三方身份的账号没有可重置的本地密码。
        if not subject or subject.password_hash == "!":
            return ok({"sent": True})

    value = f"{secrets.randbelow(1000000):06}"
    value_hash = (
        digest(f"{subject.id}:{subject.token_version}:{value}")
        if body.scene == "reset"
        else digest(value)
    )
    store.set(f"{body.scene}-code:" + digest(email), value_hash, CODE_TTL)
    title = {
        "register": "注册验证码",
        "reset": "重置密码验证码",
        "login": "登录验证码",
    }[body.scene]
    deliver(
        settings,
        email,
        f"研时 · {title}",
        f"你的验证码是 {value}，5 分钟内有效，最多可输错 5 次。如非本人操作请忽略。",
    )
    return ok({"sent": True})


# ----------------------------- 注册 -----------------------------


@router.post("/auth/register")
def register(body: RegisterInput, request: Request, response: Response, db=Depends(get_db)):
    if request.app.state.settings.auth_password_only:
        raise ApiError(403, 40301, "内测期间请联系管理员创建账号")
    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请联系管理员创建账号")
    if not body.accepted_terms:
        raise ApiError(400, 40001, "请先同意用户协议与隐私政策")
    ensure_email_domain(request, body.email)

    store = request.app.state.transient
    store.limit("register-ip:" + request.client.host, 10, 3600)

    if body.legal_version != legal_text.LEGAL_VERSION:
        raise ApiError(409, 40902, "协议版本已更新，请刷新后重新阅读并同意")
    if body.intent:
        if body.code or not body.confirmed:
            raise ApiError(400, 40001, "请本人明确确认注册")
        begin_development_transaction(db)
        proof = db.get(RegistrationProof, digest(body.intent), with_for_update=True)
        if (
            not proof
            or proof.email_hash != digest(body.email)
            or proof.expires_at <= clock(request)
        ):
            raise ApiError(400, 40001, "注册验证已失效，请重新验证邮箱")
        if proof.legal_version != body.legal_version:
            raise ApiError(409, 40902, "协议版本已更新，请重新验证邮箱")
        if proof.confirmed_at:
            return registration_receipt(proof)
    else:
        if not body.code or not verify_code(
            store, "register-code:" + digest(body.email), body.code
        ):
            raise ApiError(400, 40001, "邮箱验证码错误或过期")
        proof = new_proof(db, body.email, secrets.token_urlsafe(32), clock(request))
    if db.scalar(select(User.id).where(User.email == body.email, User.status != "deleted")):
        raise ApiError(409, 40901, "该邮箱已注册，请直接登录")

    now = clock(request)
    invite = None
    if body.invite_code.strip():
        code_hash = digest(body.invite_code.strip().upper())
        invite = db.scalar(select(Invite).where(Invite.code_hash == code_hash))
        if (
            not invite
            or invite.used_by
            or invite.revoked_at
            or (invite.expires_at and invite.expires_at < now)
        ):
            raise ApiError(400, 40001, "邀请码无效、已使用或已过期")

    from app.modules.account.services.admission import check_capacity

    check_capacity(db, request.app.state.settings)
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        nickname=body.nickname,
        daily_goal_min=300,
        # 新用户不写全局默认 exam_date / exam_year：留空（null），
        # 直到用户在新手引导里自己设了考研时间才落库；否则守卫
        # 见 exam_date 非空，永不自动弹出引导。
        exam_year=None,
        exam_date=None,
    )
    try:
        db.add(user)
        db.flush()
    except IntegrityError:
        raise ApiError(409, 40901, "该邮箱已注册，请直接登录") from None
    # SQLAlchemy 会把 INSERT 时的 None 当作“未提供”，改由列默认值填充
    # （exam_date=''、exam_year=2028），所以这里在 flush 后显式置空；
    # UPDATE 不走列默认值，NULL 才会真正入库，/me 才返回 null、引导守卫才触发。
    user.exam_date = None
    user.exam_year = None
    db.flush()
    if invite:
        claimed = db.execute(
            update(Invite)
            .where(
                Invite.id == invite.id,
                Invite.used_by.is_(None),
                Invite.revoked_at.is_(None),
            )
            .values(used_by=user.id, used_at=now)
        ).rowcount
        if claimed != 1:
            raise ApiError(400, 40001, "邀请码已使用，请刷新后重试")
        if invite.vip_days:
            user.vip_until = now + timedelta(days=invite.vip_days)

    proof.user_id = user.id
    proof.confirmed_at = now
    audit(
        db, request, "auth.register", user_id=user.id, detail=f"legal_version={proof.legal_version}"
    )
    if body.intent:
        db.commit()
        return registration_receipt(proof)

    db.add(
        LoginLog(
            user_id=user.id,
            email=body.email,
            result="success",
            ip=request.client.host,
            user_agent=request.headers.get("user-agent", ""),
        )
    )
    db.commit()
    result = issue_session(request, db, user, response, now)
    db.commit()
    return ok(result)


def new_proof(db, email, token, now):
    db.execute(
        delete(RegistrationProof).where(
            RegistrationProof.confirmed_at.is_(None), RegistrationProof.expires_at <= now
        )
    )
    proof = RegistrationProof(
        intent_hash=digest(token),
        email_hash=digest(email),
        legal_version=legal_text.LEGAL_VERSION,
        expires_at=now + timedelta(seconds=CODE_TTL),
    )
    db.add(proof)
    return proof


def registration_receipt(proof):
    return ok({"registered": True, "user_id": proof.user_id, "legal_version": proof.legal_version})


# ----------------------------- 验证码登录 / 首次验证 -----------------------------


@router.post("/auth/email-login")
def email_login(body: EmailLoginInput, request: Request, response: Response, db=Depends(get_db)):
    if request.app.state.settings.auth_password_only:
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录")
    store = request.app.state.transient
    store.limit("email-login-ip:" + request.client.host, 30, 3600)
    store.limit("email-login:" + digest(body.email), 10, 900)
    ensure_email_domain(request, body.email)

    if not verify_code(store, "login-code:" + digest(body.email), body.code):
        raise ApiError(400, 40001, "验证码错误或过期")

    now = clock(request)
    ua = request.headers.get("user-agent", "")
    user = db.scalar(select(User).where(User.email == body.email, User.status != "deleted"))
    if user is None:
        if not config_get(db, "registration_open", False):
            raise ApiError(403, 40301, "注册已关闭，请联系管理员创建账号")
        if not body.accepted_terms:
            raise ApiError(400, 40001, "请先同意用户协议与隐私政策")
        token = secrets.token_urlsafe(32)
        proof = new_proof(db, body.email, token, now)
        db.commit()
        return ok(
            {"registration_required": True, "intent": token, "legal_version": proof.legal_version}
        )
    if user.status in ("banned", "deleted"):
        db.add(
            LoginLog(
                user_id=user.id,
                email=body.email,
                result="banned",
                ip=request.client.host,
                user_agent=ua,
            )
        )
        db.commit()
        raise ApiError(403, 40302, "账号不可用", user.status_reason or "请联系管理员")

    user.last_login_at = now
    db.add(
        LoginLog(
            user_id=user.id,
            email=body.email,
            result="success",
            ip=request.client.host,
            user_agent=ua,
        )
    )
    audit(
        db,
        request,
        "auth.email_login",
        user_id=user.id,
        detail="login",
    )
    db.commit()
    result = issue_session(request, db, user, response, now, remember=body.remember)
    db.commit()
    return ok({**result, "registered": False})


# ----------------------------- 登录 -----------------------------


@router.post("/auth/login")
def login(body: LoginInput, request: Request, response: Response, db=Depends(get_db)):
    store = request.app.state.transient
    now = clock(request)
    email = body.email
    user = db.scalar(select(User).where(User.email == email, User.status != "deleted"))
    akey, ipkey = "login-account:" + digest(email), "login-ip:" + request.client.host
    ua = request.headers.get("user-agent", "")

    # A short shared-IP rate limit bounds work without a 15-minute lockout of classmates.
    store.limit("login-request:" + request.client.host, 60, 60)
    if store.get("locked:" + akey):
        db.add(
            LoginLog(
                user_id=user.id if user else None,
                email=email,
                result="locked",
                ip=request.client.host,
                user_agent=ua,
            )
        )
        db.commit()
        raise ApiError(403, 40302, "尝试次数过多，请 15 分钟后再试")

    if not user or not verify_password(body.password, user.password_hash):
        ac = store.count(akey, 900)
        if ac >= 5:
            store.set("locked:" + akey, "1", 900)
        db.add(
            LoginLog(
                user_id=user.id if user else None,
                email=email,
                result="bad_password",
                ip=request.client.host,
                user_agent=ua,
            )
        )
        db.commit()
        raise ApiError(401, 40101, "邮箱或密码错误")

    if user.status in ("banned", "deleted"):
        db.add(
            LoginLog(
                user_id=user.id,
                email=email,
                result="banned",
                ip=request.client.host,
                user_agent=ua,
            )
        )
        db.commit()
        raise ApiError(403, 40302, "账号不可用", user.status_reason or "请联系管理员")

    store.consume(akey)
    store.consume(ipkey)
    user.last_login_at = now
    db.add(
        LoginLog(
            user_id=user.id,
            email=email,
            result="success",
            ip=request.client.host,
            user_agent=ua,
        )
    )
    audit(db, request, "login.success", user_id=user.id)
    db.commit()
    result = issue_session(request, db, user, response, now, remember=body.remember)
    db.commit()
    return ok(result)


# ----------------------------- 刷新 / 登出 -----------------------------


@router.post("/auth/refresh")
def refresh(
    request: Request,
    response: Response,
    body: TokenInput | None = None,
    db=Depends(get_db),
):
    token = (body.refresh_token if body and body.refresh_token else "") or request.cookies.get(
        REFRESH_COOKIE, ""
    )
    if not token:
        raise ApiError(401, 40101, "请重新登录")
    data = decode(request, token, "refresh")
    now = clock(request)
    user = db.get(User, int(data["sub"]))
    if not user or user.token_version != data.get("ver") or user.status in ("banned", "deleted"):
        raise ApiError(401, 40101, "请重新登录")
    from app.modules.account.services.session_security import require_active_session

    require_active_session(request, db, data, allow_legacy=True)
    result = db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.id == digest(data["jti"]),
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .values(revoked_at=now)
    )
    if result.rowcount != 1:
        raise ApiError(401, 40101, "此刷新凭证已失效，请重新登录")
    db.commit()
    tokens = issue_session(
        request,
        db,
        user,
        response,
        now,
        session_id=data.get("sid"),
        remember=bool(data.get("remember", True)),
    )
    db.commit()
    return ok(tokens)


@router.post("/auth/logout")
def logout(
    request: Request,
    response: Response,
    body: TokenInput | None = None,
    db=Depends(get_db),
):
    token = (body.refresh_token if body and body.refresh_token else "") or request.cookies.get(
        REFRESH_COOKIE, ""
    )
    from app.modules.account.services.session_security import revoke_session

    candidates = [(token, "refresh")]
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        candidates.append((header[7:], "access"))
    revoked = set()
    for candidate, kind in candidates:
        if not candidate:
            continue
        try:
            data = decode(request, candidate, kind)
        except ApiError:
            continue
        if kind == "refresh":
            db.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.id == digest(data["jti"]), RefreshToken.user_id == int(data["sub"])
                )
                .values(revoked_at=clock(request))
            )
            from app.models import DevicePresence, RoomPresence

            if not db.scalar(
                select(DevicePresence.user_id)
                .where(DevicePresence.user_id == int(data["sub"]))
                .limit(1)
            ):
                db.execute(
                    update(RoomPresence)
                    .where(RoomPresence.user_id == int(data["sub"]))
                    .values(status="offline", focus_started_at=None)
                )
        if data.get("sid") not in revoked:
            revoke_session(request, db, data)
            revoked.add(data.get("sid"))
    db.commit()
    clear_refresh_cookie(response)
    return ok()


# ----------------------------- 当前用户 -----------------------------


@router.get("/auth/me")
def me(request: Request, user=Depends(get_current_user)):
    return ok(user_payload(user, request.app.state.settings))


@router.put("/users/me")
@profile_write
def update_me(
    body: ProfileUpdate,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    db.refresh(user, with_for_update=True)
    data = body.model_dump(exclude_none=True)
    if (
        "privacy_mode" in data
        and "is_private_mode" in data
        and data["privacy_mode"] != data["is_private_mode"]
    ):
        raise ApiError(400, 40001, "隐私设置字段冲突")
    for key, value in data.items():
        setattr(user, key, value)
    audit(db, request, "user.update_profile", user_id=user.id)
    from app.modules.account.services.profile import snapshot_profile

    snapshot_profile(db, user)
    db.commit()
    return ok(user_payload(user, request.app.state.settings))


@router.put("/users/me/password")
def change_password(
    body: ChangePasswordInput,
    request: Request,
    response: Response,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    version = user.token_version
    begin_development_transaction(db)
    db.refresh(user, with_for_update=True)
    if user.token_version != version or not verify_password(body.old_password, user.password_hash):
        raise ApiError(400, 40001, "原密码错误")
    recovery.invalidate(db, request, user.id)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id)
        .values(revoked_at=clock(request))
    )
    audit(db, request, "auth.change_password", user_id=user.id)
    db.commit()
    tokens = issue_session(request, db, user, response)
    db.commit()
    return ok({"reauthenticate": True, **tokens})


# ----------------------------- 找回密码（邮箱验证码） -----------------------------


@router.post("/auth/reset-password")
def reset_password(
    body: ResetVerifyInput, request: Request, response: Response, db=Depends(get_db)
):
    store = request.app.state.transient
    assisted = len(body.code) == 43
    invalid = ApiError(400, 40001, "验证码或恢复凭证错误或过期")
    if assisted:
        store.limit("recovery-ip:" + request.client.host, 30, 900)
    else:
        # 校验时绑定发码时的账号和凭据版本，防止重置成功后仍可使用旧验证码。
        subject = db.scalar(select(User).where(User.email == body.email, User.status != "deleted"))
        if not subject:
            raise invalid
        version = (subject.id, subject.token_version)
        if not verify_code(
            store,
            "reset-code:" + digest(body.email),
            f"{subject.id}:{subject.token_version}:{body.code}",
        ):
            raise invalid
    begin_development_transaction(db)
    user = db.scalar(
        select(User)
        .where(User.email == body.email, User.status != "deleted")
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if (
        not user
        or user.password_hash == "!"
        or (not assisted and (user.id, user.token_version) != version)
    ):
        raise invalid
    if assisted:
        recovery.consume(db, request, user, body.code)
    recovery.invalidate(db, request, user.id)
    user.password_hash = hash_password(body.password)
    user.token_version += 1
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id)
        .values(revoked_at=clock(request))
    )
    audit(db, request, "auth.reset_password", user_id=user.id)
    db.commit()
    clear_refresh_cookie(response)
    return ok()
