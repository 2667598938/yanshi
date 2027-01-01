"""运营联系方式与人工交易服务。

人工订单的关键边界：
- 用户上传的付款截图只作为待审材料，管理员必须主动确认实际收款；
- 管理员赠送订单金额为 0，不计入营业收入；
- 会员/Token 履约只认订单快照，重复履约幂等；
- 旧退款入口只支持未使用的 Token，会员订单须人工对账。
"""

import hashlib
import json
import secrets
from datetime import timedelta

from sqlalchemy import func, select

from ..errors import ApiError
from ..models import Audit, CommerceProduct, User
from ..models.ai import AIWalletBucket, AIWalletEvent
from ..models.operations import (
    CommerceManualLedger,
    CommerceManualOrder,
    GiftReceipt,
    OperationContact,
)
from ..serializers import iso
from ..time import utcnow
from . import coupon
from .attachments import invalid_image_keys, require_images
from .billing import is_vip
from .commerce import (
    grant_order_tokens,
    lock_buyer,
    prepare_order,
    product_payload,
    require_term_eligible,
)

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
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        from ..database import begin_development_transaction

        begin_development_transaction(db)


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


def create_contact(db, data, actor_id):
    validate_contact_input(data)
    values = data.model_dump()
    if data.qr_key:
        require_images(db, [data.qr_key], {"ops"})
    values["active"] = 1 if values.get("active") else 0
    row = OperationContact(**values)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def update_contact(db, contact_id, data):
    row = _get_contact(db, contact_id)
    values = data.model_dump(exclude_unset=True)
    if values.get("qr_key") and values["qr_key"] != row.qr_key:
        require_images(db, [values["qr_key"]], {"ops"})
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
    db.commit()
    db.refresh(row)
    return row


def set_contact_active(db, contact_id, active):
    row = _get_contact(db, contact_id)
    row.active = 1 if active else 0
    row.version += 1
    row.updated_at = utcnow()
    db.commit()
    return row


def _get_manual_order(db, order_no, *, lock=False):
    stmt = select(CommerceManualOrder).where(CommerceManualOrder.order_no == order_no)
    if lock:
        _write(db)
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    row = db.scalar(stmt)
    if row is None:
        raise ApiError(404, 40401, "人工订单不存在")
    return row


def _gift_expiries(db, rows):
    # Older snapshots contain only the number of days. Look up the actual
    # grant for this owner, never infer the timestamp from today's product.
    keys = [
        f"manual:{row.order_no}"
        for row in rows
        if row.source == "gift" and row.product_snapshot.get("kind") == "token"
    ]
    deadlines = {}
    for start in range(0, len(keys), 400):
        results = db.execute(
            select(
                AIWalletBucket.user_id, AIWalletBucket.grant_key, AIWalletBucket.expires_at
            ).where(AIWalletBucket.grant_key.in_(keys[start : start + 400]))
        )
        deadlines.update({(uid, key): iso(stamp) for uid, key, stamp in results})
    return deadlines


def manual_order_payload(row, db=None, *, include_admin=False, proof_urls=None, gift_expiries=None):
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
        "confirmed_at": iso(row.confirmed_at),
        "fulfilled_at": iso(row.fulfilled_at),
        "created_at": iso(row.created_at),
        "updated_at": iso(row.updated_at),
    }
    if row.source == "gift" and row.product_snapshot.get("kind") == "token":
        if gift_expiries is None:
            gift_expiries = _gift_expiries(db, [row]) if db is not None else {}
        data["token_expires_at"] = gift_expiries.get((row.user_id, f"manual:{row.order_no}"))
    if (
        db is not None
        and row.status in {"awaiting_contact", "awaiting_payment"}
        and proof_urls is not None
    ):
        data["coupon_expired"] = not coupon.reservation_valid(db, row)
    if include_admin:
        user = db.get(User, row.user_id) if db is not None else None
        data["user"] = (
            {"id": user.id, "email": user.email, "nickname": user.nickname} if user else None
        )
        data["reviewer_id"] = row.reviewer_id
    return data


def _product_for_order(db, sku):
    _write(db)
    row = db.scalar(
        select(CommerceProduct)
        .where(CommerceProduct.sku == sku, CommerceProduct.active == 1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise ApiError(404, 40401, "商品不存在或已下架")
    return row


def create_manual_order(
    db, settings, user, sku, idempotency_key, note="", coupon_code="", confirmation=None
):
    existing, product, locked_coupon, discount = prepare_order(
        db, settings, user, sku, idempotency_key, coupon_code, confirmation, manual=True
    )
    if existing is not None:
        return existing
    placement = "vip" if product.kind == "membership" else "token"
    contacts = visible_contacts(db, user, placement)
    # Never copy a stale/private QR into a new order if a legacy contact is
    # edited while the buyer is checking out. Keep other contact details.
    invalid = invalid_image_keys(db, {c["qr_key"] for c in contacts if c["qr_key"]}, {"ops"})
    for contact in contacts:
        if contact["qr_key"] in invalid:
            contact["qr_key"] = ""
    snapshot = product_payload(product)
    row = CommerceManualOrder(
        order_no=manual_order_no(),
        user_id=user.id,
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
    db.commit()
    db.refresh(row)
    return row


def mark_contacted(db, user, order_no):
    order = _get_manual_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    if not coupon.reservation_valid(db, order):
        raise ApiError(409, 40904, "原订单优惠已失效，请勿转账，请联系官方客服")
    if order.status == "awaiting_contact":
        order.status = "awaiting_payment"
        order.updated_at = utcnow()
        db.commit()
    elif order.status != "awaiting_payment":
        raise ApiError(409, 40901, "当前状态不能标记待付款")
    return order


def submit_proof(db, user, order_no, proof_keys, note):
    from .attachments import lock_attachments

    order = _get_manual_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    if order.status not in {"awaiting_contact", "awaiting_payment"}:
        raise ApiError(409, 40901, "当前状态不能提交付款凭证")
    keys = [key for key in proof_keys if key]
    if not keys:
        raise ApiError(400, 40001, "请至少上传一张付款凭证")
    if len(keys) > 6:
        raise ApiError(400, 40001, "付款凭证最多六张")
    rows = lock_attachments(db, keys=keys)
    if len(rows) != len(keys):
        raise ApiError(400, 40001, "付款凭证不存在")
    for row in rows:
        if row.uploader_id != user.id or row.biz_type != "proof" or row.deleted_at:
            raise ApiError(403, 40301, "无权使用该付款凭证")
    coupon.retain(db, order)
    order.proof_keys = keys
    order.proof_note = note
    order.status = "awaiting_review"
    order.updated_at = utcnow()
    db.commit()
    return order


def cancel_manual_order(db, user, order_no):
    order = _get_manual_order(db, order_no, lock=True)
    if order.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    if order.status not in {"awaiting_contact", "awaiting_payment", "awaiting_review"}:
        raise ApiError(409, 40901, "当前状态不能取消")
    order.status = "cancelled"
    order.cancelled_at = utcnow()
    coupon.release(db, order.order_no)
    db.commit()
    return order


def _fulfill_manual(db, order):
    if order.status == "fulfilled":
        return
    if order.status != "confirmed":
        raise ApiError(409, 40901, "人工订单未确认收款，不能履约")
    user = lock_buyer(db, order.user_id)
    snapshot = order.product_snapshot or {}
    kind = snapshot.get("kind")
    if kind == "membership":
        days = int(snapshot.get("days") or 0)
        if days <= 0:
            raise ApiError(500, 50001, "会员商品天数配置错误")
        require_term_eligible(user)
        base = user.vip_until if user.vip_until and user.vip_until > utcnow() else utcnow()
        user.vip_until = base + timedelta(days=days)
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
        grant_order_tokens(db, order, manual=True)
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
    coupon.consume(db, order)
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
    order.status = "fulfilled"
    order.fulfilled_at = utcnow()
    db.flush()


def admin_transition(db, admin, order_no, action, note=""):
    order = _get_manual_order(db, order_no, lock=True)
    # The router commits the transition and its audit entry together.
    if action in {"reject", "close"} and (
        order.status == "confirmed" or order.confirmed_at is not None
    ):
        raise ApiError(409, 40901, "已确认收款，不能直接驳回或关闭，请核对履约和退款记录")
    if action == "confirm":
        if order.status not in {"awaiting_contact", "awaiting_payment", "awaiting_review"}:
            raise ApiError(409, 40901, "当前状态不能确认收款")
        coupon.retain(db, order)
        order.status = "confirmed"
        order.confirmed_at = utcnow()
        order.reviewer_id = admin.id
        order.review_note = note
    elif action == "fulfill":
        order.reviewer_id = admin.id
        if note:
            order.review_note = note
        _fulfill_manual(db, order)
    elif action == "reject":
        if order.status != "awaiting_review":
            raise ApiError(409, 40901, "当前状态不能驳回")
        order.status = "rejected"
        order.reviewer_id = admin.id
        order.review_note = note or "审核驳回"
        order.cancelled_at = utcnow()
        coupon.release(db, order.order_no)
    elif action == "close":
        if order.status not in {"awaiting_contact", "awaiting_payment", "awaiting_review"}:
            raise ApiError(409, 40901, "当前状态不能直接关闭")
        order.status = "closed"
        order.cancelled_at = utcnow()
        order.review_note = note
        coupon.release(db, order.order_no)
    elif action == "refund":
        _refund_manual(db, admin, order, note)
    else:
        raise ApiError(400, 40001, "未知操作")
    db.flush()
    return order


def _refund_manual(db, admin, order, note):
    if order.status != "fulfilled":
        raise ApiError(409, 40901, "只有已履约人工订单可退款")
    if order.source != "manual":
        raise ApiError(409, 40901, "赠送订单不能按营业收入退款")
    # #501: the legacy transition cannot prove which grant is still active
    # or reconcile the original payment. A token snapshot must not mask a membership grant.
    snapshot = order.product_snapshot
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("kind") != "token"
        or db.scalar(
            select(CommerceManualLedger.id)
            .where(
                CommerceManualLedger.order_id == order.id,
                CommerceManualLedger.account == "membership",
            )
            .limit(1)
        )
        is not None
    ):
        raise ApiError(409, 40901, "人工会员退款已暂停，请保留原凭证并人工对账，勿再次转账")
    user = db.scalar(select(User).where(User.id == order.user_id).with_for_update())
    if user is None:
        raise ApiError(404, 40401, "用户不存在")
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
            actor_id=admin.id,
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
    order.reviewer_id = admin.id
    order.review_note = note
    order.cancelled_at = utcnow()


def _gift_fingerprint(admin_id, user_id, sku, note, version):
    payload = json.dumps([admin_id, user_id, sku, note, version])
    return hashlib.sha256(payload.encode()).hexdigest()


def _gift_prefix(request_id):
    # Keep a second link on the order if a partial restore loses the receipt.
    # Never put the raw UUID in a buyer-visible field or an audit.
    return "gift:" + hashlib.sha256(str(request_id).encode()).hexdigest()[:32] + ":"


def _gift_pending():
    raise ApiError(
        409,
        40901,
        "原赠送回执与订单或审计不一致，请保留原请求标识并人工核对，勿重复发放",
        "gift_receipt_inconsistent",
    )


def _gift_unverified():
    # Unknown and other administrators' authorizations must be indistinguishable.
    raise ApiError(
        404, 40401, "无法核实赠送回执，请保留原请求标识并人工核对", "gift_receipt_unverified"
    )


def _denial_action(key):
    # Indexed lookup also blocks retries if a partial restore loses the receipt.
    return "admin.commerce.gift_denied." + hashlib.sha256(str(key).encode()).hexdigest()[:40]


def _denial_detail(key, actor, user_id, number, fingerprint, sku, version, reason):
    # Bind both records without copying the original UUID or free-text note to the log.
    facts = [str(key), actor, user_id, number, fingerprint, sku, version, reason]
    proof = hashlib.sha256(json.dumps(facts).encode()).hexdigest()
    return json.dumps(dict(sku=sku, expected_version=version, reason=reason, proof=proof))


class GiftNotIssued(ApiError):
    """Only a definitive refusal under the reservation, before creating an order."""

    def __init__(self, error, action, audit_detail):
        super().__init__(error.status, error.code, error.message, "gift_not_issued")
        self.action = action
        self.audit_detail = audit_detail


def gift_denial(db, admin_id, user_id, request_id):
    rows = db.scalars(
        select(Audit).where(Audit.action == _denial_action(request_id)).limit(2)
    ).all()
    if not rows:
        return None
    if len(rows) != 1 or (rows[0].actor_id, rows[0].user_id) != (admin_id, user_id):
        _gift_unverified()
    receipt = db.get(GiftReceipt, str(request_id))
    if receipt is None:
        _gift_unverified()
    event = rows[0]
    try:
        fields = json.loads(event.detail)
        sku, version, reason = fields["sku"], fields["expected_version"], fields["reason"]
    except (TypeError, ValueError, KeyError, RecursionError):
        _gift_unverified()
    if (
        not isinstance(sku, str)
        or type(version) is not int
        or reason not in ("unavailable", "version_changed", "permanent_member")
        or event.detail
        != _denial_detail(
            request_id,
            admin_id,
            user_id,
            receipt.order_no,
            receipt.fingerprint,
            sku,
            version,
            reason,
        )
    ):
        _gift_unverified()
    # Never treat missing records as proof of refusal. Surviving evidence of
    # fulfillment also overrides a seemingly valid negative receipt.
    orders = CommerceManualOrder
    if (
        db.scalar(
            select(orders.id)
            .where(
                (orders.order_no == receipt.order_no)
                | (
                    (orders.source == "gift")
                    & orders.idempotency_key.startswith(_gift_prefix(request_id))
                )
            )
            .limit(1)
        )
        is not None
        or db.scalar(
            select(Audit.id)
            .where(Audit.action == "admin.commerce.manual.gift", Audit.detail == receipt.order_no)
            .limit(1)
        )
        is not None
    ):
        _gift_pending()
    return dict(
        request_id=str(request_id),
        user_id=user_id,
        sku=sku,
        expected_version=version,
        status="not_issued",
        reason=reason,
        order_no=None,
    )


def gift_receipt(db, admin_id, user_id, request_id, *, replay=False):
    # Count all gift audits before checking ownership. A refund may change the
    # reviewer, but must never change the original authorization.
    binding = _gift_prefix(request_id) + str(admin_id)
    rows = db.execute(
        select(CommerceManualOrder, GiftReceipt.fingerprint, Audit.actor_id, Audit.user_id)
        .select_from(GiftReceipt)
        .join(CommerceManualOrder, GiftReceipt.order_no == CommerceManualOrder.order_no)
        .outerjoin(
            Audit,
            (Audit.detail == CommerceManualOrder.order_no)
            & (Audit.action == "admin.commerce.manual.gift"),
        )
        .where(
            GiftReceipt.request_id == str(request_id),
            CommerceManualOrder.source == "gift",
            CommerceManualOrder.user_id == user_id,
        )
        .limit(2)
    ).all()
    if rows:
        order, fingerprint, actor, recipient = rows[0]
        snapshot = order.product_snapshot
        matches = isinstance(snapshot, dict) and fingerprint == _gift_fingerprint(
            admin_id, user_id, snapshot.get("sku"), order.buyer_note, snapshot.get("version")
        )
        # Legacy gifts have no independent binding. The original fingerprint
        # still proves ownership even if the audit is incomplete.
        if matches and order.idempotency_key in (None, binding):
            if (
                len(rows) == 1
                and (actor, recipient) == (admin_id, user_id)
                and order.status == "fulfilled"
                and order.amount_cents == 0
            ):
                return order
            _gift_pending()
    if (
        replay
        or db.scalar(
            select(CommerceManualOrder.id).where(
                CommerceManualOrder.user_id == user_id,
                CommerceManualOrder.source == "gift",
                CommerceManualOrder.idempotency_key == binding,
            )
        )
        is not None
    ):
        _gift_pending()
    _gift_unverified()


def admin_gift(db, admin, user, sku, note, *, request_id, expected_version):
    # Reserve before checking mutable product state. PostgreSQL waits for the
    # winning transaction, SQLite serializes writers at BEGIN IMMEDIATE.
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    _write(db)
    key = str(request_id)
    fingerprint = _gift_fingerprint(admin.id, user.id, sku, note, expected_version)
    number = manual_order_no()
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    reserved = db.scalar(
        insert(GiftReceipt)
        .values(request_id=key, fingerprint=fingerprint, order_no=number)
        .on_conflict_do_nothing(index_elements=["request_id"])
        .returning(GiftReceipt.request_id)
    )
    if db.scalar(select(Audit.id).where(Audit.action == _denial_action(key)).limit(1)) is not None:
        raise ApiError(409, 40901, "赠送请求标识已用于其他操作，请核对原回执")
    if reserved is None:
        receipt = db.get(GiftReceipt, key)
        if receipt.fingerprint != fingerprint:
            raise ApiError(409, 40901, "赠送请求标识已用于其他操作")
        order = gift_receipt(db, admin.id, user.id, key, replay=True)
        return order, False

    user = lock_buyer(db, user.id)
    prefix = _gift_prefix(key)
    binding = prefix + str(admin.id)
    # The request-id reservation serializes competing writers. A surviving
    # gift order blocks re-issuance, even with a different actor or recipient.
    orders = CommerceManualOrder
    issued = (orders.source == "gift") & orders.idempotency_key.startswith(prefix)
    collision = (orders.user_id == user.id) & (orders.idempotency_key == binding)
    if db.scalar(select(orders.id).where(issued | collision).limit(1)) is not None:
        _gift_pending()

    def denied(error, reason):
        detail = _denial_detail(
            key, admin.id, user.id, number, fingerprint, sku, expected_version, reason
        )
        return GiftNotIssued(error, _denial_action(key), detail)

    try:
        product = _product_for_order(db, sku)
    except ApiError as error:
        if error.status != 404:
            raise
        raise denied(error, "unavailable") from error
    if expected_version != product.version:
        raise denied(
            ApiError(409, 40901, "商品已更新，请重新核对赠送权益和期限"), "version_changed"
        )
    if product.kind == "membership":
        try:
            require_term_eligible(user)
        except ApiError as error:
            if error.status != 409:
                raise
            raise denied(error, "permanent_member") from error
    snapshot = product_payload(product)
    if product.kind == "token":
        snapshot["token_valid_days"] = product.token_valid_days
    order = CommerceManualOrder(
        order_no=number,
        user_id=user.id,
        product_id=product.id,
        product_snapshot=snapshot,
        amount_cents=0,
        currency=product.currency,
        status="confirmed",
        source="gift",
        idempotency_key=binding,
        contact_snapshot=[],
        buyer_note=note,
        reviewer_id=admin.id,
        review_note=note,
        confirmed_at=utcnow(),
    )
    db.add(order)
    db.flush()
    _fulfill_manual(db, order)
    return order, True


def admin_list_manual_orders(db, status=None):
    query = select(CommerceManualOrder).order_by(CommerceManualOrder.id.desc())
    if status:
        query = query.where(CommerceManualOrder.status == status)
    rows = db.scalars(query).all()
    deadlines = _gift_expiries(db, rows)
    return [
        manual_order_payload(row, db, include_admin=True, gift_expiries=deadlines) for row in rows
    ]


def user_manual_orders(db, user):
    rows = db.scalars(
        select(CommerceManualOrder)
        .where(CommerceManualOrder.user_id == user.id)
        .order_by(CommerceManualOrder.id.desc())
    ).all()
    deadlines = _gift_expiries(db, rows)
    return [manual_order_payload(row, db, gift_expiries=deadlines) for row in rows]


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
