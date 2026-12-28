import json
from datetime import UTC, timedelta
from hashlib import sha256

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.database import begin_development_transaction
from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.infra.services.transient import digest
from app.models import (
    Invite,
    User,
)
from app.models.account import VipAdjustmentReceipt
from app.models.commerce import MembershipTerm
from app.modules.account.schemas.account import (
    AdminCreateMember,
    AdminMemberUpdate,
    InviteCreate,
)
from app.modules.account.services.profile import profile_write
from app.modules.account.services.security import hash_password, new_invite_code
from app.modules.account.services.workspace import commit_workspace
from app.modules.notifications.services.messages import create_message
from app.modules.operations.services import features as feature_service
from app.modules.operations.services.site_config import config_get
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


def invite_dict(row):
    return {
        "id": row.id,
        "code": row.hint,
        "kind": row.kind,
        "remark": row.remark,
        "created_by": row.created_by,
        "used_by": row.used_by,
        "vip_days": row.vip_days or 0,
        "used_at": iso(row.used_at),
        "expires_at": iso(row.expires_at),
        "created_at": iso(row.created_at),
        "is_used": bool(row.used_at),
    }


def member_dict(row):
    return {
        "id": row.id,
        "email": row.contact_email,
        "nickname": row.nickname,
        "role": row.role,
        "status": row.status,
        "avatar_key": row.avatar_key or "",
        "vip_until": iso(row.vip_until),
        "vip_permanent": bool(row.vip_permanent),
        # P5：历史永久 VIP（待管理员确认转期），见 services/billing.py。
        "legacy_permanent": bool(row.vip_permanent),
        "is_vip": feature_service.is_vip(row),
        "created_at": iso(row.created_at),
        "last_login_at": iso(row.last_login_at),
    }


@router.get("/members")
def list_members(db=Depends(get_db)):
    rows = db.scalars(select(User).where(User.status != "deleted").order_by(User.id)).all()
    return ok([member_dict(u) for u in rows])


@router.post("/members")
def create_member(body: AdminCreateMember, request: Request, db=Depends(get_db)):
    if db.scalar(select(User).where(User.email == body.email)):
        raise ApiError(409, 40901, "该邮箱已被使用")
    from app.modules.account.services.admission import check_capacity

    check_capacity(db, request.app.state.settings)
    user = User(
        email=body.email,
        nickname=body.nickname,
        password_hash=hash_password(body.password),
        role="member",
        exam_year=config_get(db, "exam_year", 2028),
        exam_date=config_get(db, "exam_date", "2027-12-25"),
    )
    db.add(user)
    db.flush()
    audit(db, request, "admin.create_member", user_id=user.id, detail=body.email)
    commit_workspace(db, request)
    db.refresh(user)
    return ok(member_dict(user))


def _get_member(db, uid):
    user = db.get(User, uid)
    if not user or user.status == "deleted":
        raise ApiError(404, 40401, "成员不存在")
    return user


@router.get("/vip/legacy")
def legacy_permanent_vip(db=Depends(get_db)):
    """P5：历史永久 VIP 清单（待管理员确认，按月/季/年转为有到期时间的 VIP）。

    只列出 vip_permanent=True 的账号；转期用 PUT /members/{uid} 的
    grant/renew/set_expiry，新发永久已停售。
    """
    rows = db.scalars(
        select(User).where(User.vip_permanent.is_(True), User.status != "deleted").order_by(User.id)
    ).all()
    return ok([member_dict(u) for u in rows])


def _operation_id(actor, key):
    return sha256(f"{actor}:{key}".encode()).hexdigest()


@router.get("/members/{uid}/vip-receipt")
def adjustment_receipt(
    uid: int,
    request: Request,
    response: Response,
    idempotency_key: str = Header(pattern=r"^[a-zA-Z0-9_-]{16,100}$"),
    db=Depends(get_db),
):
    response.headers["Cache-Control"] = "private, no-store"
    _get_member(db, uid)
    actor = request.state.actor_id
    receipt = db.get(VipAdjustmentReceipt, _operation_id(actor, idempotency_key))
    return ok({"recorded": bool(receipt and receipt.user_id == uid and receipt.actor_id == actor)})


def _reserve_adjustment(db, actor, uid, body, key):
    operation = _operation_id(actor, key)
    payload = json.dumps([uid, body.model_dump(mode="json", exclude_none=True)], sort_keys=True)
    signature = sha256(payload.encode()).hexdigest()
    receipt = db.get(VipAdjustmentReceipt, operation)
    if receipt is None:
        try:
            with db.begin_nested():
                db.add(
                    VipAdjustmentReceipt(
                        operation=operation, signature=signature, actor_id=actor, user_id=uid
                    )
                )
                db.flush()
            return operation, False
        except IntegrityError:
            receipt = db.get(VipAdjustmentReceipt, operation)
            if receipt is None:
                raise
    if receipt.signature != signature:
        raise ApiError(409, 40901, "本次调整标识已用于其他内容，请核对会员记录")
    return operation, True


@router.put("/members/{uid}")
@profile_write
def update_member(
    uid: int,
    body: AdminMemberUpdate,
    request: Request,
    db=Depends(get_db),
    x_vip_expected_expiry: str | None = Header(None, max_length=64),
    idempotency_key: str | None = Header(None, pattern=r"^[a-zA-Z0-9_-]{16,100}$"),
):
    if idempotency_key is not None:
        # SQLite must start a real write transaction before the receipt savepoint.
        begin_development_transaction(db)
    user = _get_member(db, uid)
    db.refresh(user, with_for_update=True)
    if body.target_school is not None or body.daily_goal_min is not None:
        raise ApiError(403, 40301, "管理员不能修改成员学习偏好")
    operation = None
    if idempotency_key is not None:
        if not body.vip_action:
            raise ApiError(400, 40001, "仅会员调整支持此操作标识")
        operation, replay = _reserve_adjustment(
            db, request.state.actor_id, uid, body, idempotency_key
        )
        if replay:
            # Return current truth. A later downgrade must never be undone by a retry.
            db.refresh(user)
            return ok({**member_dict(user), "replayed": True})
    # Check only new renewals under the member lock. A committed retry wins first.
    if body.vip_action == "renew" and idempotency_key is not None:
        current = "permanent" if user.vip_permanent else (iso(user.vip_until) or "none")
        if x_vip_expected_expiry != current:
            raise ApiError(412, 41201, "会员状态已变化，本次未续期。请刷新并核对操作记录")
    before = {
        "status": user.status,
        "nickname": user.nickname,
        "vip_until": iso(user.vip_until),
        "vip_permanent": bool(user.vip_permanent),
    }
    if body.nickname is not None:
        user.nickname = body.nickname
    if body.target_school is not None:
        user.target_school = body.target_school
    if body.daily_goal_min is not None:
        user.daily_goal_min = body.daily_goal_min
    if body.status is not None:
        if user.role == "admin":
            raise ApiError(400, 40001, "不能封禁管理员")
        if user.status != body.status:
            user.status = body.status
            if body.status == "banned":
                user.token_version += 1  # 强制下线
    if body.vip_action:
        note = (body.note or "").strip()
        if len(note) < 5:
            raise ApiError(400, 40001, "请填写至少 5 个字的操作备注")
        if body.vip_action == "renew" and idempotency_key is None:
            raise ApiError(409, 40901, "续期缺少操作标识，请更新客户端并核对会员记录，勿重复提交")
        now = utcnow()
        days = body.vip_days or 30
        if body.vip_action == "grant":
            # legacy 永久用户发放即转为有到期时间的 VIP，不再是永久。
            user.vip_permanent = False
            user.vip_until = now + timedelta(days=days)
        elif body.vip_action == "renew":
            # legacy 永久用户续期即转为有到期时间的 VIP（从当前起算）。
            if user.vip_permanent:
                user.vip_permanent = False
                user.vip_until = now + timedelta(days=days)
            else:
                base = user.vip_until if (user.vip_until and user.vip_until > now) else now
                user.vip_until = base + timedelta(days=days)
        elif body.vip_action == "permanent":
            # P5：永久 VIP 已停售，不再新发；历史永久见 /admin/vip/legacy。
            raise ApiError(
                400,
                40001,
                "永久 VIP 已停售，请按月/季/年发放（grant/renew/set_expiry），"
                "默认定价月 19 元 / 季 49 元 / 年 149 元",
            )
        elif body.vip_action == "set_expiry":
            if body.vip_until is None:
                raise ApiError(400, 40001, "请指定到期时间")
            until = body.vip_until
            if until.tzinfo:
                until = until.astimezone(UTC).replace(tzinfo=None)
            if until <= now:
                raise ApiError(400, 40001, "到期时间必须晚于当前时间")
            user.vip_permanent, user.vip_until = False, until
        else:
            user.vip_permanent = False
            user.vip_until = None
        if body.vip_action in {"grant", "set_expiry", "revoke"}:
            db.execute(
                update(MembershipTerm)
                .where(
                    MembershipTerm.user_id == user.id,
                    MembershipTerm.reversed_at.is_(None),
                    MembershipTerm.superseded_at.is_(None),
                )
                .values(superseded_at=now)
            )
        user.vip_expiry_notified_until = None
        if body.vip_action != "revoke":
            until = user.vip_until.date().isoformat() if user.vip_until else "永久"
            title = "VIP 已开通" if body.vip_action == "grant" else "VIP 已续期"
            content = f"管理员已为你{'开通' if body.vip_action == 'grant' else '续期'} VIP，有效期至 {until}。"
        else:
            title = "VIP 已降级"
            content = "管理员已将你的 VIP 降级，相关权益已停止；已保存的 AI Key 会保留。"
        create_message(
            db,
            user,
            "vip",
            title,
            content,
            link="/vip",
            email=body.vip_action != "revoke",
            settings=request.app.state.settings,
        )
    audit(
        db,
        request,
        "admin.update_member",
        user_id=uid,
        detail=json.dumps(
            {
                **({"receipt": operation} if operation else {}),
                "before": before,
                "after": {
                    "status": user.status,
                    "nickname": user.nickname,
                    "vip_until": iso(user.vip_until),
                    "vip_permanent": bool(user.vip_permanent),
                },
                "changes": body.model_dump(mode="json", exclude_none=True),
            },
            ensure_ascii=False,
        ),
    )
    if any(
        getattr(body, field) is not None
        for field in ("nickname", "target_school", "daily_goal_min")
    ):
        from app.modules.account.services.profile import snapshot_profile

        snapshot_profile(db, user)
    commit_workspace(db, request)
    db.refresh(user)
    return ok(member_dict(user))


@router.post("/members/{uid}/reset-password")
def reset_member_password(uid: int, request: Request, db=Depends(get_db)):
    # 旧客户端即使携带合法管理员会话也不得代替用户选择密码。
    audit(db, request, "admin.password_write_denied", detail=f"target={uid}")
    commit_workspace(db, request)
    raise ApiError(403, 40301, "管理员不能设置成员密码，请使用本人验证恢复")


@router.delete("/members/{uid}")
def delete_member(uid: int, request: Request, db=Depends(get_db)):
    _get_member(db, uid)
    raise ApiError(403, 40301, "账号只能封禁，必须保留原有学习数据")


# ---------------------------------------------------------------- 邀请码
@router.get("/invites")
def list_invites(db=Depends(get_db)):
    rows = db.scalars(select(Invite).order_by(Invite.id.desc())).all()
    return ok([invite_dict(r) for r in rows])


@router.post("/invites")
def create_invite(
    body: InviteCreate, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    code = new_invite_code()
    expires_at = None
    if body.expires_days:
        expires_at = utcnow() + timedelta(days=body.expires_days)
    # 注册码/VIP码按哈希匹配，既有hint用于管理员复制；独立小组令牌只返回一次且不保存明文
    row = Invite(
        code_hash=digest(code.upper()),
        hint=code,
        remark=body.remark,
        vip_days=body.vip_days or 0,
        kind=body.kind,
        created_by=admin.id,
        expires_at=expires_at,
    )
    db.add(row)
    audit(db, request, "admin.create_invite", detail="生成1个邀请码")
    commit_workspace(db, request)
    db.refresh(row)
    return ok(invite_dict(row))


@router.delete("/invites/{invite_id}")
def delete_invite(invite_id: int, request: Request, db=Depends(get_db)):
    row = db.get(Invite, invite_id)
    if not row:
        raise ApiError(404, 40401, "邀请码不存在")
    if row.used_at:
        raise ApiError(400, 40001, "已使用的邀请码不能删除")
    db.delete(row)
    audit(db, request, "admin.delete_invite", detail=str(invite_id))
    commit_workspace(db, request)
    return ok()
