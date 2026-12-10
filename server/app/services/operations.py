"""运营联系方式与人工交易服务。

人工订单的关键边界：
- 用户上传的付款截图只作为待审材料，管理员必须主动确认实际收款；
- 管理员赠送订单金额为 0，不计入营业收入；
- 会员/Token 履约只认订单快照，重复履约幂等；
- 退款只在未消费 Token 或可回收会员天数时自动完成，否则转人工。
"""

import secrets
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from ..database import run_with_locked_retry

from ..errors import ApiError
from ..models import CommerceProduct, User
from ..models.ai import AIWalletBucket, AIWalletEvent
from ..models.operations import CommerceManualLedger, CommerceManualOrder, OperationContact
from ..time import utcnow
from . import coupon
from .billing import is_vip
from .commerce import payment_mode, product_payload

CONTACT_PLACEMENTS = {"vip", "token", "support", "me", "activity", "all"}
CONTACT_AUDIENCES = {"all", "user", "vip"}
CONTACT_CATEGORIES = {"official_customer", "business", "technical", "community"}
MANUAL_STATUSES = {
    "awaiting_contact",
    "awaiting_payment",
    "awaiting_review",
    "confirmed",
    "fulfilled",
    "rejected",
    "cancelled",
    "closed",
    "refunding",
    "refunded",
}


def _write(db):
    # 先加写锁再做限购/幂等检查；见 database.begin_write_transaction。
    from ..database import begin_write_transaction

    begin_write_transaction(db)


def manual_order_no():
    return "MO" + utcnow().strftime("%Y%m%d") + secrets.token_hex(4).upper()


def contact_payload(row):
    return {
        "id": row.id,
        "name": row.name,
        "category": row.category,
        "channel": row.channel,
        "account": row.account,
        "contact_name": row.contact_name,
        "icon": row.icon,
        "qr_key": row.qr_key,
        "note": row.note,
        "service_hours": row.service_hours,
        "sort_order": row.sort_order,
        "active": bool(row.active),
        "placements": list(row.placements or []),
        "audience": row.audience,
        "starts_at": row.starts_at.isoformat() if row.starts_at else None,
        "ends_at": row.ends_at.isoformat() if row.ends_at else None,
        "version": row.version,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _contact_visible(row, user, placement, at):
    if not row.active:
        return False
    if row.starts_at and row.starts_at > at:
        return False
    if row.ends_at and row.ends_at < at:
        return False
    placements = set(row.placements or [])
    if placements and "all" not in placements and placement not in placements:
        return False
    audience = row.audience
    if audience == "vip" and not is_vip(user):
        return False
    return not (audience == "user" and user.role == "admin")


def visible_contacts(db, user, placement):
    at = utcnow()
    rows = db.scalars(
        select(OperationContact).order_by(OperationContact.sort_order, OperationContact.id)
    ).all()
    return [contact_payload(row) for row in rows if _contact_visible(row, user, placement, at)]


def _get_contact(db, contact_id):
    row = db.get(OperationContact, contact_id)
    if row is None:
        raise ApiError(404, 40401, "联系方式不存在")
    return row


def validate_contact_input(data):
    if data.channel not in {
        "wechat",
        "wechat_qr",
        "qq",
        "qq_qr",
        "email",
        "phone",
        "group",
        "group_qr",
        "official_account",
        "work_wechat",
        "custom",
    }:
        raise ApiError(400, 40001, "未知联系方式类型")
    if data.audience not in CONTACT_AUDIENCES:
        raise ApiError(400, 40001, "未知可见人群")
    if data.category not in CONTACT_CATEGORIES:
        raise ApiError(400, 40001, "未知联系方式用途")
    if data.placements:
        unknown = set(data.placements) - CONTACT_PLACEMENTS
        if unknown:
            raise ApiError(400, 40001, "未知展示位置")
    if data.starts_at and data.ends_at and data.ends_at <= data.starts_at:
        raise ApiError(400, 40001, "失效时间必须晚于生效时间")


def create_contact(db, data, actor_id, before_commit=None):
    validate_contact_input(data)
    values = data.model_dump()
    values["active"] = 1 if values.get("active") else 0
    row = OperationContact(**values)
    db.add(row)
    db.flush()
    if before_commit:
        before_commit(row)
    db.commit()
    return row


def update_contact(db, contact_id, data, before_commit=None):
    row = _get_contact(db, contact_id)
    values = data.model_dump(exclude_unset=True)
    changed = False
    for key, value in values.items():
        if key == "active":
            value = 1 if value else 0
        if key == "placements" and value is not None and set(value) - CONTACT_PLACEMENTS:
            raise ApiError(400, 40001, "未知展示位置")
        if getattr(row, key) != value:
            setattr(row, key, value)
            changed = True
    if changed:
        row.version += 1
        row.updated_at = utcnow()
    db.flush()
    if before_commit:
        before_commit(row)
    db.commit()
    return row


def set_contact_active(db, contact_id, active, before_commit=None):
    row = _get_contact(db, contact_id)
    row.active = 1 if active else 0
    row.version += 1
    row.updated_at = utcnow()
    db.flush()
    if before_commit:
        before_commit(row)
    db.commit()
    return row


def _get_manual_order(db, order_no):
    row = db.scalar(select(CommerceManualOrder).where(CommerceManualOrder.order_no == order_no))
    if row is None:
        raise ApiError(404, 40401, "人工订单不存在")
    return row


def manual_order_payload(row, db=None, *, include_admin=False, proof_urls=None):
    data = {
        "id": row.id,
        "order_no": row.order_no,
        "status": row.status,
        "source": row.source,
        "amount_cents": row.amount_cents,
        "amount_cny": f"{row.amount_cents / 100:.2f}",
        "original_amount_cents": row.amount_cents + row.discount_cents,
        "discount_cents": row.discount_cents,
        "coupon_code": row.coupon_code,
        "currency": row.currency,
        "product": row.product_snapshot,
        "contacts": row.contact_snapshot or [],
        "buyer_note": row.buyer_note,
        "proof_keys": list(row.proof_keys or []),
        "proof_urls": proof_urls or [],
        "proof_note": row.proof_note,
        "review_note": row.review_note if include_admin else "",
        "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
        "fulfilled_at": row.fulfilled_at.isoformat() if row.fulfilled_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if include_admin:
        user = db.get(User, row.user_id) if db is not None else None
        data["user"] = (
            {"id": user.id, "email": user.email, "nickname": user.nickname} if user else None
        )
        data["reviewer_id"] = row.reviewer_id
    return data


def _product_for_order(db, sku):
    row = db.scalar(
        select(CommerceProduct).where(CommerceProduct.sku == sku, CommerceProduct.active == 1)
    )
    if row is None:
        raise ApiError(404, 40401, "商品不存在或已下架")
    return row


def _audience_ok(db, product, user):
    if product.audience == "new_user":
        return (utcnow() - user.created_at).days <= 7
    if product.audience == "existing_user":
        return (utcnow() - user.created_at).days > 7
    return True


def _purchase_limit_ok(db, product, user):
    if not product.purchase_limit_per_user:
        return True
    count = db.scalar(
        select(func.count(CommerceManualOrder.id)).where(
            CommerceManualOrder.user_id == user.id,
            CommerceManualOrder.product_id == product.id,
            CommerceManualOrder.status.notin_(["cancelled", "rejected", "closed"]),
        )
    )
    return int(count or 0) < product.purchase_limit_per_user


def create_manual_order(
    db, settings, user, sku, idempotency_key, note="", coupon_code="", before_commit=None
):
    """创建人工订单；限购与幂等检查在写锁内完成，防并发突破限购/裸 500。

    before_commit 须可重入；幂等命中不调用。
    """
    user_id = user.id
    return run_with_locked_retry(
        db,
        lambda: _create_manual_order_once(
            db, settings, user_id, sku, idempotency_key, note, coupon_code, before_commit
        ),
    )


def _create_manual_order_once(
    db, settings, user_id, sku, idempotency_key, note, coupon_code, before_commit=None
):
    # 先取得写锁再查幂等键与购买次数；锁外先查后写会被并发穿透，
    # 同幂等键并发还会撞唯一约束变成裸 IntegrityError 500。
    _write(db)
    try:
        # 非 SQLite 时锁用户行，串行化同一用户的限购与幂等判断。
        user = db.scalar(select(User).where(User.id == user_id).with_for_update())
        if user is None:
            raise ApiError(404, 40401, "用户不存在")
        mode = payment_mode(db, settings)
        if mode != "manual":
            raise ApiError(403, 40301, "人工购买当前未开放")
        existing = db.scalar(
            select(CommerceManualOrder).where(
                CommerceManualOrder.user_id == user_id,
                CommerceManualOrder.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.product_snapshot.get("sku") != sku:
                raise ApiError(409, 40901, "幂等键已用于另一件商品")
            db.rollback()  # 只读命中幂等记录，释放写锁
            return existing
        product = _product_for_order(db, sku)
        if not _audience_ok(db, product, user):
            raise ApiError(403, 40301, "当前商品不面向该用户开放")
        if not _purchase_limit_ok(db, product, user):
            raise ApiError(409, 40901, "该商品已达到购买次数上限")
        placement = "vip" if product.kind == "membership" else "token"
        contacts = visible_contacts(db, user, placement)
        snapshot = product_payload(product)
        discount = 0
        locked_coupon = None
        if coupon_code:
            locked_coupon, discount = coupon.quote(db, user, coupon_code, product.price_cents)
        row = CommerceManualOrder(
            order_no=manual_order_no(),
            user_id=user_id,
            product_id=product.id,
            product_snapshot=snapshot,
            amount_cents=product.price_cents - discount,
            currency=product.currency,
            status="awaiting_contact",
            source="manual",
            idempotency_key=idempotency_key,
            contact_snapshot=contacts,
            buyer_note=note,
            coupon_id=locked_coupon.id if locked_coupon else None,
            coupon_code=locked_coupon.code if locked_coupon else "",
            discount_cents=discount,
        )
        db.add(row)
        if locked_coupon is not None:
            coupon.lock(db, locked_coupon, row.order_no, coupon.MANUAL_LOCK_MINUTES)
        db.flush()
        if before_commit:
            before_commit(row)
        db.commit()
        return row
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(CommerceManualOrder).where(
                CommerceManualOrder.user_id == user_id,
                CommerceManualOrder.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            if existing.product_snapshot.get("sku") != sku:
                raise ApiError(409, 40901, "幂等键已用于另一件商品") from None
            return existing
        raise ApiError(409, 40902, "订单创建冲突，请重试") from None
    except Exception:
        db.rollback()
        raise

def mark_contacted(db, user, order_no, before_commit=None):
    order = _get_manual_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    if order.status == "awaiting_contact":
        order.status = "awaiting_payment"
        order.updated_at = utcnow()
        db.flush()
        if before_commit:
            before_commit(order)
        db.commit()
    elif order.status != "awaiting_payment":
        raise ApiError(409, 40901, "当前状态不能标记待付款")
    return order


def submit_proof(db, user, order_no, proof_keys, note, before_commit=None):
    from ..models import Attachment

    order = _get_manual_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    if order.status not in {"awaiting_contact", "awaiting_payment"}:
        raise ApiError(409, 40901, "当前状态不能提交付款凭证")
    keys = [key for key in proof_keys if key]
    if not keys:
        raise ApiError(400, 40001, "请至少上传一张付款凭证")
    if len(keys) > 6:
        raise ApiError(400, 40001, "付款凭证最多六张")
    rows = db.scalars(select(Attachment).where(Attachment.object_key.in_(keys))).all()
    if len(rows) != len(keys):
        raise ApiError(400, 40001, "付款凭证不存在")
    for row in rows:
        if row.uploader_id != user.id or row.biz_type != "proof" or row.deleted_at:
            raise ApiError(403, 40301, "无权使用该付款凭证")
    order.proof_keys = keys
    order.proof_note = note
    order.status = "awaiting_review"
    order.updated_at = utcnow()
    db.flush()
    if before_commit:
        before_commit(order)
    db.commit()
    return order


def cancel_manual_order(db, user, order_no, before_commit=None):
    order = _get_manual_order(db, order_no)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    if order.status not in {"awaiting_contact", "awaiting_payment", "awaiting_review"}:
        raise ApiError(409, 40901, "当前状态不能取消")
    order.status = "cancelled"
    order.cancelled_at = utcnow()
    coupon.release(db, order.order_no)
    db.flush()
    if before_commit:
        before_commit(order)
    db.commit()
    return order


def _grant_manual_token(db, order, snapshot):
    units = int(snapshot.get("token_units") or 0)
    if units <= 0:
        raise ApiError(500, 50001, "Token 商品配置错误")
    grant_key = f"manual:{order.order_no}"[:80]
    bucket = db.scalar(
        select(AIWalletBucket).where(
            AIWalletBucket.user_id == order.user_id,
            AIWalletBucket.grant_key == grant_key,
        )
    )
    if bucket is None:
        expires = utcnow() + timedelta(days=int(snapshot.get("token_valid_days") or 365))
        bucket = AIWalletBucket(
            user_id=order.user_id,
            grant_key=grant_key,
            scope="general",
            available=units,
            reserved=0,
            expires_at=expires,
        )
        db.add(bucket)
        db.flush()
        db.add(
            AIWalletEvent(
                bucket_id=bucket.id,
                actor_id=order.user_id,
                kind="grant",
                available_delta=units,
                reserved_delta=0,
            )
        )
    elif bucket.available != units:
        raise ApiError(409, 40901, "人工订单额度已发生变化，需人工核对")
    return grant_key


def _fulfill_manual(db, order, before_commit=None):
    """原子抢占 confirmed -> fulfilled 后才发放权益与记账。

    并发双击时只有一个事务的条件 UPDATE 命中（rowcount=1），另一个
    看到 fulfilled 后幂等返回，财务流水只记一次。抢占与发放/记账在
    同一事务内，任一步失败整体回滚，订单回到 confirmed 可重试。
    """
    claimed_at = utcnow()
    result = db.execute(
        update(CommerceManualOrder)
        .where(
            CommerceManualOrder.id == order.id,
            CommerceManualOrder.status == "confirmed",
        )
        .values(status="fulfilled", fulfilled_at=claimed_at, updated_at=claimed_at)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        db.expire(order)
        if order.status == "fulfilled":
            return False
        raise ApiError(409, 40901, "人工订单未确认收款，不能履约")
    db.expire(order)
    try:
        _grant_manual_fulfillment(db, order, claimed_at, before_commit)
    except Exception:
        db.rollback()
        raise
    return True


def _grant_manual_fulfillment(db, order, claimed_at, before_commit=None):
    if order.coupon_id is not None and coupon.consume(db, order.order_no) != 1:
        # 带券订单的券不在本单锁定状态（已被释放/占用/核销）：按折扣价
        # 继续履约就是一券两用，拒绝并回滚抢占，交管理员核对处理。
        raise ApiError(409, 40904, "该订单优惠券已被占用或失效，不能按折扣价履约，请人工核对")
    user = db.scalar(select(User).where(User.id == order.user_id).with_for_update())
    if user is None:
        raise ApiError(404, 40401, "用户不存在")
    snapshot = order.product_snapshot or {}
    kind = snapshot.get("kind")
    if kind == "membership":
        days = int(snapshot.get("days") or 0)
        if days <= 0:
            raise ApiError(500, 50001, "会员商品天数配置错误")
        base = user.vip_until if user.vip_until and user.vip_until > utcnow() else utcnow()
        user.vip_until = base + timedelta(days=days)
        user.vip_permanent = False
        user.vip_expiry_notified_until = None
        db.add(
            CommerceManualLedger(
                order_id=order.id,
                account="membership",
                direction="credit",
                amount_cents=order.amount_cents,
                units=days,
                memo=f"人工开通会员 {days} 天",
            )
        )
    elif kind == "token":
        _grant_manual_token(db, order, snapshot)
        db.add(
            CommerceManualLedger(
                order_id=order.id,
                account="token",
                direction="credit",
                amount_cents=order.amount_cents,
                units=int(snapshot.get("token_units") or 0),
                memo="人工发放 Token",
            )
        )
    else:
        raise ApiError(500, 50001, "商品类型配置错误")
    if order.source == "manual" and order.amount_cents > 0:
        db.add(
            CommerceManualLedger(
                order_id=order.id,
                account="cash",
                direction="credit",
                amount_cents=order.amount_cents,
                memo="人工订单实收",
            )
        )
    # status/fulfilled_at 已由 _fulfill_manual 的原子抢占写入。
    order.fulfilled_at = claimed_at
    db.flush()
    if before_commit:
        before_commit(order)
    db.commit()


def admin_transition(db, admin, order_no, action, note="", before_commit=None):
    """管理员流转人工订单；锁内重读状态，防并发确认/履约/退款重复执行。"""
    admin_id = admin.id
    return run_with_locked_retry(
        db,
        lambda: _admin_transition_once(db, admin_id, order_no, action, note, before_commit),
    )


def _admin_transition_once(db, admin_id, order_no, action, note, before_commit=None):
    _write(db)
    try:
        order = _get_manual_order(db, order_no)
        if action == "confirm":
            if order.status not in {"awaiting_contact", "awaiting_payment", "awaiting_review"}:
                raise ApiError(409, 40901, "当前状态不能确认收款")
            order.status = "confirmed"
            order.confirmed_at = utcnow()
            order.reviewer_id = admin_id
            order.review_note = note
        elif action == "fulfill":
            order.reviewer_id = admin_id
            if note:
                order.review_note = note
            # 履约在 _fulfill_manual 内 commit，审计回调须在那次提交前执行；
            # 已履约幂等返回时不重复审计（首次履约已审计）。
            _fulfill_manual(db, order, before_commit)
            return order
        elif action == "reject":
            if order.status not in {"awaiting_review", "confirmed"}:
                raise ApiError(409, 40901, "当前状态不能驳回")
            order.status = "rejected"
            order.reviewer_id = admin_id
            order.review_note = note or "审核驳回"
            order.cancelled_at = utcnow()
            coupon.release(db, order.order_no)
        elif action == "close":
            if order.status in {"fulfilled", "refunded"}:
                raise ApiError(409, 40901, "已履约订单不能直接关闭")
            order.status = "closed"
            order.cancelled_at = utcnow()
            order.review_note = note
            coupon.release(db, order.order_no)
        elif action == "refund":
            _refund_manual(db, admin_id, order, note)
        else:
            raise ApiError(400, 40001, "未知操作")
        db.flush()
        if before_commit:
            before_commit(order)
        db.commit()
        return order
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "人工订单状态已变化，请刷新后重试") from None
    except Exception:
        db.rollback()
        raise

def _refund_manual(db, admin_id, order, note):
    if order.status != "fulfilled":
        raise ApiError(409, 40901, "只有已履约人工订单可退款")
    if order.source != "manual":
        raise ApiError(409, 40901, "赠送订单不能按营业收入退款")
    user = db.scalar(select(User).where(User.id == order.user_id).with_for_update())
    if user is None:
        raise ApiError(404, 40401, "用户不存在")
    snapshot = order.product_snapshot or {}
    kind = snapshot.get("kind")
    if kind == "membership":
        days = int(snapshot.get("days") or 0)
        if days <= 0:
            raise ApiError(500, 50001, "会员商品天数配置错误")
        if user.vip_until:
            user.vip_until = max(utcnow(), user.vip_until - timedelta(days=days))
        db.add(
            CommerceManualLedger(
                order_id=order.id,
                account="membership",
                direction="debit",
                amount_cents=order.amount_cents,
                units=days,
                memo=f"人工退款收回会员 {days} 天",
            )
        )
    elif kind == "token":
        grant_key = f"manual:{order.order_no}"[:80]
        bucket = db.scalar(
            select(AIWalletBucket).where(
                AIWalletBucket.user_id == order.user_id,
                AIWalletBucket.grant_key == grant_key,
            )
        )
        if bucket is None:
            raise ApiError(409, 40901, "找不到发放的 Token 批次，需人工核对")
        if bucket.reserved or bucket.available != int(snapshot.get("token_units") or 0):
            raise ApiError(409, 40901, "Token 已使用或存在预占，需人工处理退款")
        units = bucket.available
        bucket.available = 0
        db.add(
            AIWalletEvent(
                bucket_id=bucket.id,
                actor_id=admin_id,
                kind="refund",
                available_delta=-units,
                reserved_delta=0,
            )
        )
        db.add(
            CommerceManualLedger(
                order_id=order.id,
                account="token",
                direction="debit",
                amount_cents=order.amount_cents,
                units=units,
                memo="人工退款收回未使用 Token",
            )
        )
    else:
        raise ApiError(500, 50001, "商品类型配置错误")
    db.add(
        CommerceManualLedger(
            order_id=order.id,
            account="cash",
            direction="debit",
            amount_cents=order.amount_cents,
            memo="人工订单退款",
        )
    )
    order.status = "refunded"
    order.reviewer_id = admin_id
    order.review_note = note
    order.cancelled_at = utcnow()


def admin_gift(db, admin, user, sku, note="管理员赠送", before_commit=None):
    product = _product_for_order(db, sku)
    snapshot = product_payload(product)
    order = CommerceManualOrder(
        order_no=manual_order_no(),
        user_id=user.id,
        product_id=product.id,
        product_snapshot=snapshot,
        amount_cents=0,
        currency=product.currency,
        status="confirmed",
        source="gift",
        idempotency_key=None,
        contact_snapshot=[],
        buyer_note=note,
        reviewer_id=admin.id,
        review_note=note,
        confirmed_at=utcnow(),
    )
    db.add(order)
    db.flush()
    _fulfill_manual(db, order, before_commit)
    return order


def admin_list_manual_orders(db, status=None):
    query = select(CommerceManualOrder).order_by(CommerceManualOrder.id.desc())
    if status:
        query = query.where(CommerceManualOrder.status == status)
    return [manual_order_payload(row, db, include_admin=True) for row in db.scalars(query).all()]


def user_manual_orders(db, user):
    rows = db.scalars(
        select(CommerceManualOrder)
        .where(CommerceManualOrder.user_id == user.id)
        .order_by(CommerceManualOrder.id.desc())
    ).all()
    return [manual_order_payload(row, db) for row in rows]


def manual_finance_summary(db):
    paid = db.scalar(
        select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
            CommerceManualLedger.account == "cash",
            CommerceManualLedger.direction == "credit",
        )
    )
    refunds = db.scalar(
        select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
            CommerceManualLedger.account == "cash",
            CommerceManualLedger.direction == "debit",
        )
    )
    return {
        "manual_paid_cents": int(paid or 0),
        "manual_refunded_cents": int(refunds or 0),
        "manual_net_cents": int(paid or 0) - int(refunds or 0),
    }
