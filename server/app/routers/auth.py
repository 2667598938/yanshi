import json
import logging
import re
import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..database import begin_development_transaction
from ..deps import audit, clock, decode, get_current_user, get_db
from ..errors import ApiError, ok
from ..legal_text import legal_manifest
from ..models import Invite, LoginLog, RefreshToken, RegistrationConsent, User
from ..schemas.account import (
    ChangePasswordInput,
    EmailCodeInput,
    EmailLoginInput,
    EmailRegistrationConfirm,
    EmailRegistrationIntent,
    LoginInput,
    ProfileUpdate,
    RegisterInput,
    ResetVerifyInput,
    TokenInput,
)
from ..services.profile import profile_write
from ..services.security import (
    REFRESH_COOKIE,
    clear_refresh_cookie,
    hash_password,
    issue_session,
    user_payload,
    verify_password,
)
from ..services.transient import deliver, digest
from .public import config_get

router = APIRouter(prefix="/api/v1", tags=["auth"])

CODE_TTL = 300  # 验证码 5 分钟有效
CODE_MAX_ATTEMPTS = 5  # 输错 5 次作废


def email_domain_rejection(settings, email: str) -> str | None:
    allowed = settings.effective_auth_email_domains
    if allowed and email.rsplit("@", 1)[-1].lower() not in allowed:
        return "请使用 QQ 邮箱（@qq.com）" if allowed == {"qq.com"} else "请使用本站支持的邮箱域名"
    if (
        allowed == {"qq.com"}
        and settings.auth_qq_numeric_only
        and not re.fullmatch(r"[1-9]\d{4,10}@qq\.com", email.lower())
    ):
        return "请使用QQ数字邮箱，暂不支持邮箱别名"
    return None


def password_email_rejection(settings, email: str) -> str | None:
    return email_domain_rejection(settings, email) if settings.environment == "production" else None


def ensure_email_domain(request: Request, email: str) -> None:
    if reason := email_domain_rejection(request.app.state.settings, email):
        raise ApiError(400, 40001, reason)


def verify_code(store, key: str, code: str) -> bool:
    return store.verify(key, digest(code), CODE_MAX_ATTEMPTS)


# ----------------------------- 邮箱验证码 -----------------------------


def send_recovery_if_registered(state, email):
    with state.session_factory() as db:
        exists = db.scalar(select(User.id).where(User.email == email, User.status != "deleted"))
    if not exists:
        return
    value = f"{secrets.randbelow(1000000):06}"
    state.transient.set("reset-code:" + digest(email), digest(value), CODE_TTL)
    try:
        deliver(
            state.settings,
            email,
            "研时 · 重置密码验证码",
            f"你的验证码是 {value}，5 分钟内有效，最多可输错 5 次。如非本人操作请忽略。",
        )
    except ApiError:
        logging.getLogger(__name__).warning("password_recovery_delivery_unavailable")


@router.post("/auth/email-code")
def email_code(body: EmailCodeInput, request: Request, background: BackgroundTasks):
    if request.app.state.settings.auth_password_only and body.scene != "reset":
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录，请等待开放注册")
    store = request.app.state.transient
    settings = request.app.state.settings
    email = body.email
    # 注册域名限制不应阻止管理员已创建的账号找回密码。
    if body.scene != "reset" or settings.environment == "production":
        ensure_email_domain(request, email)
    store.limit("email-minute:" + digest(email), 1, 60)
    store.limit("email-five-minute:" + digest(email), 3, 300)
    store.limit("email-day:" + digest(email), 10, 86400)
    store.limit("email-ip:" + request.client.host, 20, 3600)

    # 注册邮箱的归属判断发生在验证码校验之后。
    if body.scene == "reset":
        # Same acknowledgement before lookup and SMTP, including a missing account or failed delivery.
        background.add_task(send_recovery_if_registered, request.app.state, email)
        return ok({"sent": True})

    value = f"{secrets.randbelow(1000000):06}"
    store.set(f"{body.scene}-code:" + digest(email), digest(value), CODE_TTL)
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


def require_current_policy(body):
    if not body.accepted_terms:
        raise ApiError(400, 40001, "请先同意用户协议与隐私政策")
    policy = legal_manifest()
    if body.document_set_id != policy["document_set_id"]:
        raise ApiError(
            409, 40972, "协议版本未确认或已更新，请重新阅读后勾选；如验证码已用，请重新获取"
        )
    return policy


def add_policy_receipts(db, user, policy, now):
    for key, doc in policy["documents"].items():
        db.add(
            RegistrationConsent(
                user_id=user.id,
                document_key=key,
                document_version=doc["version"],
                content_sha256=doc["sha256"],
                document_set_id=policy["document_set_id"],
                accepted_at=now,
            )
        )


@router.post("/auth/register")
def register(body: RegisterInput, request: Request, response: Response, db=Depends(get_db)):
    if request.app.state.settings.auth_password_only:
        raise ApiError(403, 40301, "内测期间请等待开放注册")
    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请等待开放注册")
    policy = require_current_policy(body)
    ensure_email_domain(request, body.email)

    store = request.app.state.transient
    store.limit("register-ip:" + request.client.host, 10, 3600)

    if not verify_code(store, "register-code:" + digest(body.email), body.code):
        raise ApiError(400, 40001, "邮箱验证码错误或过期")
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

    from ..services.admission import check_capacity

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
    add_policy_receipts(db, user, policy, now)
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

    audit(db, request, "auth.register", user_id=user.id)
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


# ----------------------------- 验证码登录 / 本人确认首次注册 -----------------------------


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

    user = db.scalar(select(User).where(User.email == body.email, User.status != "deleted"))
    if user is not None:
        return finish_email_login(body, request, response, db, user, clock(request))

    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请等待开放注册")
    policy = require_current_policy(body)
    ticket = secrets.token_urlsafe(32)
    state = {
        "email_hash": digest(body.email),
        "policy": policy["document_set_id"],
        "nickname": body.nickname.strip(),
    }
    store.set(intent_key(ticket), json.dumps(state), CODE_TTL)
    # 非成功响应：旧客户端不得把待登记视为登录成功，更不能切换本地账号。
    return JSONResponse(
        status_code=409,
        headers={"Cache-Control": "private, no-store"},
        content={
            "code": 40973,
            "message": "邮箱已验证，尚未创建账号。请确认是否注册，旧版页面请刷新。",
            "data": {"intent_ticket": ticket, "expires_in": CODE_TTL},
        },
    )


def intent_key(ticket):
    return "email-registration:" + digest(ticket)


def locked_intent(body, request, db):
    begin_development_transaction(db)
    row, value = request.app.state.transient.locked_value(db, intent_key(body.intent_ticket))
    state = json.loads(value) if value else None
    if not state or not secrets.compare_digest(state["email_hash"], digest(body.email)):
        raise ApiError(409, 40975, "注册确认已失效，请重新获取验证码")
    return row, state


@router.post("/auth/email-registration/cancel")
def cancel_email_registration(body: EmailRegistrationIntent, request: Request, db=Depends(get_db)):
    request.app.state.transient.limit("cancel-registration-ip:" + request.client.host, 30, 3600)
    row, state = locked_intent(body, request, db)
    if "receipt" in state:
        raise ApiError(409, 40974, "注册已完成，请用此邮箱登录")
    db.delete(row)
    db.commit()
    return ok({"cancelled": True})


@router.post("/auth/email-registration/confirm")
def confirm_email_registration(
    body: EmailRegistrationConfirm, request: Request, response: Response, db=Depends(get_db)
):
    from ..services.admission import check_capacity

    settings = request.app.state.settings
    if settings.auth_password_only:
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录")
    ensure_email_domain(request, body.email)
    if not body.confirm_registration:
        raise ApiError(400, 40001, "请先确认创建新账号")
    store = request.app.state.transient
    store.limit("register-ip:" + request.client.host, 10, 3600)
    row, state = locked_intent(body, request, db)
    policy = require_current_policy(body)
    if state["policy"] != policy["document_set_id"]:
        raise ApiError(409, 40972, "协议已更新，请重新验证邮箱并阅读协议")
    if "receipt" in state:
        # 重放只给原回执。不能用同一意向再签发一次会话，也不暴露账号资料。
        raise ApiError(
            409, 40974, "注册已完成，请用此邮箱登录", data={"receipt": state["receipt"]}
        )
    if not config_get(db, "registration_open", False):
        raise ApiError(403, 40301, "注册已关闭，请等待开放注册")
    if db.scalar(select(User.id).where(User.email == body.email)):
        raise ApiError(409, 40901, "邮箱状态已变化，请返回登录")
    check_capacity(db, settings)
    now = clock(request)
    nickname = state["nickname"] or body.email.split("@")[0][:20]
    user = User(
        email=body.email,
        nickname=nickname if len(nickname) >= 2 else "研友",
        password_hash=hash_password(secrets.token_urlsafe(18)),
        daily_goal_min=300,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        raise ApiError(409, 40901, "邮箱状态已变化，请返回登录") from None
    # INSERT 后再置空，避免列默认值把未选择的考试日期写实。
    user.exam_date = None
    user.exam_year = None
    db.flush()
    add_policy_receipts(db, user, policy, now)
    state["receipt"] = secrets.token_hex(16)
    del state["nickname"]
    store.replace_locked_value(row, json.dumps(state))
    return finish_email_login(body, request, response, db, user, now, state["receipt"])


def finish_email_login(body, request, response, db, user, now, receipt=None):
    ua = request.headers.get("user-agent", "")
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
        detail="register receipt_sha256=" + digest(receipt) if receipt else "login",
    )
    response.headers["Cache-Control"] = "private, no-store"
    result = issue_session(request, db, user, response, now, remember=body.remember)
    db.commit()
    if receipt:
        result["receipt"] = receipt
    return ok({**result, "registered": bool(receipt)})


# ----------------------------- 登录 -----------------------------


@router.post("/auth/login")
def login(body: LoginInput, request: Request, response: Response, db=Depends(get_db)):
    store = request.app.state.transient
    now = clock(request)
    email = body.email
    if reason := password_email_rejection(request.app.state.settings, email):
        raise ApiError(400, 40001, reason)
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
    from ..services.session_security import require_active_session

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
    from ..services.session_security import revoke_session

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
            from ..models import DevicePresence, RoomPresence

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
    settings = request.app.state.settings
    result = user_payload(user, settings)
    if user.email:
        result["password_email_policy_blocked"] = password_email_rejection(settings, user.email) is not None
    return ok(result)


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
    from ..services.profile import snapshot_profile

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
    if not verify_password(body.old_password, user.password_hash):
        raise ApiError(400, 40001, "原密码错误")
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
    if request.app.state.settings.environment == "production":
        ensure_email_domain(request, body.email)
    store = request.app.state.transient
    if not verify_code(store, "reset-code:" + digest(body.email), body.code):
        raise ApiError(400, 40001, "验证码错误或过期")
    user = db.scalar(select(User).where(User.email == body.email, User.status != "deleted"))
    if not user:
        raise ApiError(400, 40001, "验证码错误或过期")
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
