"""独立 Owner 恢复会话。只授予工单权限，禁止签发或读取普通账号会话。"""

import base64
import secrets
import time
from datetime import timedelta
from typing import Literal

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import begin_development_transaction
from app.deps import audit, clock, get_admin, get_admin_account, get_db
from app.errors import ApiError, ok
from app.infra.services.transient import deliver, digest
from app.models import User
from app.models.account import RecoveryRequest, RegistrationProof
from app.modules.account.schemas.account import Strict
from app.modules.account.services import privileged_policy, workspace
from app.modules.account.services.security import verify_password
from app.modules.notifications.services.messages import create_message
from app.serializers import iso

router = APIRouter(prefix="/api/v1/owner", tags=["owner recovery"])
SESSION = "owner-recovery:"


class OwnerLogin(Strict):
    subject: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=72)
    otp: str = Field(pattern=r"^[0-9]{6}$")


class CreateRecovery(Strict):
    user_id: int = Field(gt=0)
    reason: Literal["user_request", "suspected_compromise"]
    key: str = Field(pattern=r"^[A-Za-z0-9_-]{16,64}$")


def denied():
    return ApiError(403, 40301, "需要已授权的独立恢复账号和有效动态口令")


def scope(settings):
    # 配置撤销或轮换后，之前通过双因素验证的短会话随即失效。
    if not (settings.owner_subject and settings.owner_password_hash and settings.owner_totp_secret):
        raise denied()
    revision = settings.privileged_policy_revision
    prefix = f"v{revision}:" if revision else ""
    return digest(
        prefix
        + "|".join(
            (settings.owner_subject, settings.owner_password_hash, settings.owner_totp_secret)
        )
    )


def session_key(request):
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer ") or len(auth) != 50:
        raise denied()
    return SESSION + digest(auth[7:])


def require_owner(request: Request, db=Depends(get_db)):
    if not privileged_policy.current(request.app.state, db):
        raise denied()
    settings = request.app.state.settings
    if request.app.state.transient.get(session_key(request)) != scope(settings):
        raise denied()
    return settings.owner_subject


@router.post("/workspace-session")
def open_workspace(
    body: OwnerLogin,
    request: Request,
    response: Response,
    admin=Depends(get_admin_account),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        until = workspace.open_session(request, response, admin, body, db)
    except ApiError:
        audit(db, request, "workspace.mfa_denied")
        db.commit()
        raise
    audit(db, request, "workspace.mfa", detail=request.state.owner_subject)
    db.commit()
    return ok({"expires_at": until, "access": request.state.workspace_access})


@router.get("/workspace-session")
def workspace_status(request: Request, response: Response, admin=Depends(get_admin)):
    response.headers["Cache-Control"] = "no-store"
    return ok(
        {"expires_at": request.state.workspace_until, "access": request.state.workspace_access}
    )


@router.delete("/workspace-session")
def close_workspace(
    request: Request, response: Response, admin=Depends(get_admin), db=Depends(get_db)
):
    request.app.state.transient.consume(workspace.key(request))
    response.delete_cookie(workspace.COOKIE, path="/api/v1")
    audit(db, request, "workspace.logout")
    db.commit()
    return ok()


@router.post("/recovery-session")
def start(body: OwnerLogin, request: Request, response: Response, db=Depends(get_db)):
    settings, store = request.app.state.settings, request.app.state.transient
    store.limit("owner-ip:" + request.client.host, 10, 300)
    if not privileged_policy.current(request.app.state, db):
        raise denied()
    grant = scope(settings)
    store.limit("owner-login:" + grant, 20, 300)
    try:
        if body.subject != settings.owner_subject or not verify_password(
            body.password, settings.owner_password_hash
        ):
            raise denied()
        now = int(time.time())
        key = base64.b32decode(settings.owner_totp_secret, casefold=True)
        if len(key) < 20:
            raise denied()
        TOTP(key, 6, SHA1(), 30).verify(body.otp.encode(), now)
        if not store.set_once(f"owner-step:{digest(key.hex())}:{now // 30}", "1", 90):
            raise denied()
    except (InvalidToken, ValueError, ApiError):
        audit(db, request, "owner.mfa_denied")
        db.commit()
        raise denied() from None
    token = secrets.token_urlsafe(32)
    audit(db, request, "owner.mfa", detail=settings.owner_subject)
    db.commit()
    store.set(SESSION + digest(token), grant, 300)
    response.headers["Cache-Control"] = "no-store"
    return ok({"token": token, "expires_in": 300})


@router.delete("/recovery-session")
def logout(request: Request, owner=Depends(require_owner)):
    request.app.state.transient.consume(session_key(request))
    return ok()


DELIVERY_LIMIT = timedelta(minutes=2)


def receipt(ticket, now):
    status = ticket.status
    if status in ("queued", "sent") and ticket.expires_at <= now:
        status = "expired"
    return ok({"id": ticket.id, "status": status, "expires_at": iso(ticket.expires_at)})


def event(db, request, ticket):
    label = {
        "sent": "恢复凭证已发送",
        "failed": "恢复凭证未能送达",
        "completed": "本人已完成密码恢复",
        "revoked": "恢复工单已撤销",
    }.get(ticket.status)
    if label:
        create_message(
            db,
            db.get(User, ticket.user_id),
            "security",
            label,
            "请核对本人操作。如有异常，请立即联系支持。请勿向任何人提供密码或验证码。",
            dedupe_key=f"recovery:{ticket.id}:{ticket.status}",
        )

    audit(
        db,
        request,
        "owner.recovery_" + ticket.status,
        user_id=ticket.user_id,
        detail=f"{ticket.owner}/{ticket.id}/{ticket.reason}",
    )


def invalidate(db, request, uid):
    # 账号锁内逐张撤销，复用显式撤销的审计和去重通知，与原事务一起提交。
    for ticket in db.scalars(
        select(RecoveryRequest)
        .where(RecoveryRequest.user_id == uid, RecoveryRequest.status.in_(("sent", "queued")))
        .with_for_update()
    ):
        ticket.status = "revoked"
        event(db, request, ticket)


def channel(user, proof):
    if not user or user.role != "member" or user.status != "active":
        return "unavailable"
    if user.password_hash == "!" or not user.contact_email:
        return "original_provider"
    return "verified_email" if proof else "needs_review"


@router.get("/recovery-requests/eligibility/{uid}")
def eligibility(uid: int, response: Response, owner=Depends(require_owner), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    user = db.get(User, uid)
    return ok({"channel": channel(user, verified_email(db, user) if user else None)})


def require_locked_owner(db, request):
    state = request.app.state
    if not privileged_policy.current(state, db, lock=True):
        raise denied()
    if state.transient.read_locked(db, session_key(request)) != scope(state.settings):
        raise denied()


def may_dispatch(db, request, ticket, user):
    try:
        require_locked_owner(db, request)
    except ApiError:
        return False
    return _same_identity(db, ticket, user)


@router.post("/recovery-requests")
def create(
    body: CreateRecovery, request: Request, owner=Depends(require_owner), db=Depends(get_db)
):
    store = request.app.state.transient
    store.limit("owner-issue:" + digest(owner), 20, 3600)
    begin_development_transaction(db)
    user = db.get(User, body.user_id, with_for_update=True)
    proof = verified_email(db, user) if user else None
    if channel(user, proof) != "verified_email":
        raise ApiError(403, 40301, "该账号无可用的已验证恢复渠道，请转人工核验")
    operation = digest(owner + ":" + body.key)
    now = clock(request)
    previous = db.scalar(
        select(RecoveryRequest).where(RecoveryRequest.operation == operation).with_for_update()
    )
    if previous:
        require_locked_owner(db, request)
        if (previous.user_id, previous.reason) != (body.user_id, body.reason):
            raise ApiError(409, 40901, "工单标识已使用")
        return current_receipt(db, request, previous, now)
    recent = db.scalar(
        select(RecoveryRequest.id).where(
            RecoveryRequest.user_id == user.id,
            RecoveryRequest.created_at > now - timedelta(minutes=1),
        )
    )
    if recent:
        raise ApiError(429, 42901, "请稍后再申请恢复")
    invalidate(db, request, user.id)
    require_locked_owner(db, request)
    value = secrets.token_urlsafe(32)
    ticket = RecoveryRequest(
        id=secrets.token_hex(16),
        operation=operation,
        owner=owner,
        user_id=user.id,
        email_hash=proof,
        credential_hash=digest(value),
        version=user.token_version,
        reason=body.reason,
        status="queued",
        created_at=now,
        expires_at=now + timedelta(minutes=15),
    )
    db.add(ticket)
    event(db, request, ticket)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "工单标识冲突，请核对工单记录") from None

    # 入队提交和实际投递之间可能发生退出、撤销、换绑或超时。
    begin_development_transaction(db)
    db.refresh(user, with_for_update=True)
    db.refresh(ticket, with_for_update=True)
    if ticket.status != "queued":
        return receipt(ticket, clock(request))
    if not may_dispatch(db, request, ticket, user) or ticket.created_at + DELIVERY_LIMIT <= clock(
        request
    ):
        ticket.status = "revoked"
        event(db, request, ticket)
        db.commit()
        return receipt(ticket, clock(request))
    address = user.email
    db.commit()

    try:
        deliver(
            request.app.state.settings.model_copy(update={"mail_console": False}),
            address,
            "研时 · 本人恢复密码",
            f"请在找回密码页粘贴恢复凭证，15 分钟内有效。请勿转发给任何人。\n{value}",
        )
        result = "sent"
    except (ApiError, OSError):
        result = "failed"
    begin_development_transaction(db)
    # 外部投递不持有数据库锁。返回后按申请时相同顺序先核账号、再核工单。
    db.refresh(user, with_for_update=True)
    db.refresh(ticket, with_for_update=True)
    if ticket.status == "queued":
        if not may_dispatch(db, request, ticket, user):
            result = "revoked"
        elif ticket.created_at + DELIVERY_LIMIT <= clock(request):
            result = "failed"
        ticket.status = result
        event(db, request, ticket)
        db.commit()
    return receipt(ticket, clock(request))


def current_receipt(db, request, ticket, now):
    # 进程中断后未知投递结果仅允许失效，绝不根据猜测将旧凭证置为可用。
    if ticket.status == "queued" and ticket.created_at + DELIVERY_LIMIT <= now:
        ticket.status = "failed"
        event(db, request, ticket)
        db.commit()
    return receipt(ticket, now)


@router.get("/recovery-requests/latest/{uid}")
def latest(
    uid: int, request: Request, response: Response, owner=Depends(require_owner), db=Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    begin_development_transaction(db)
    ticket = db.scalar(
        select(RecoveryRequest)
        .where(RecoveryRequest.user_id == uid, RecoveryRequest.owner == owner)
        .order_by(RecoveryRequest.created_at.desc(), RecoveryRequest.id.desc())
        .limit(1)
        .with_for_update()
    )
    require_locked_owner(db, request)
    if not ticket:
        return ok({"status": "none"})
    return current_receipt(db, request, ticket, clock(request))


@router.get("/recovery-requests/{rid}")
def status(rid: str, request: Request, owner=Depends(require_owner), db=Depends(get_db)):
    begin_development_transaction(db)
    ticket = db.get(RecoveryRequest, rid, with_for_update=True)
    require_locked_owner(db, request)
    if not ticket or ticket.owner != owner:
        raise ApiError(404, 40401, "工单不存在")
    return current_receipt(db, request, ticket, clock(request))


@router.post("/recovery-requests/{rid}/revoke")
def revoke(rid: str, request: Request, owner=Depends(require_owner), db=Depends(get_db)):
    begin_development_transaction(db)
    ticket = db.get(RecoveryRequest, rid, with_for_update=True)
    require_locked_owner(db, request)
    if not ticket or ticket.owner != owner:
        raise ApiError(404, 40401, "工单不存在")
    if ticket.status in ("queued", "sent"):
        ticket.status = "revoked"
        event(db, request, ticket)
        db.commit()
    return receipt(ticket, clock(request))


def verified_email(db, user):
    # 工单绑定本次确认和账号实例。同地址重新验证也须重开，旧版仅含地址摘要的工单失效。
    proof = db.execute(
        select(
            RegistrationProof.email_hash,
            RegistrationProof.intent_hash,
            RegistrationProof.confirmed_at,
            RegistrationProof.legal_version,
        )
        .where(
            RegistrationProof.user_id == user.id,
            RegistrationProof.confirmed_at.is_not(None),
            RegistrationProof.email_hash == digest(user.email),
        )
        .with_for_update(read=True)
    ).first()
    if not proof or not proof.intent_hash:
        return None
    return digest(
        f"recovery:v2:{user.id}:{user.created_at}:{proof.email_hash}:"
        f"{proof.intent_hash}:{proof.confirmed_at}:{proof.legal_version}"
    )


def _same_identity(db, ticket, user):
    return (
        ticket.user_id == user.id
        and ticket.version == user.token_version
        and ticket.email_hash == verified_email(db, user)
        and channel(user, ticket.email_hash) == "verified_email"
    )


def consume(db, request, user, value):
    # 调用方已锁住账号，凭证消费与密码、旧会话、审计共用一个事务。
    ticket = db.scalar(
        select(RecoveryRequest)
        .where(RecoveryRequest.credential_hash == digest(value))
        .with_for_update()
    )
    now = clock(request)
    if (
        not ticket
        or ticket.status != "sent"
        or ticket.expires_at <= now
        or not _same_identity(db, ticket, user)
    ):
        raise ApiError(400, 40001, "恢复凭证错误或过期")
    ticket.status = "completed"
    ticket.used_at = now
    event(db, request, ticket)
    db.flush()
