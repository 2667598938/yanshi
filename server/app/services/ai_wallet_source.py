"""Validate the immutable grant against its originating authorization."""

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import OperationalError

from ..errors import ApiError
from ..models import CommerceLedger, CommerceOrder, MarketingClaim, MarketingCoupon, User
from ..models.ai import AIPlatformAudit, AIWalletBucket, AIWalletEvent, AIWalletRun
from ..models.operations import CommerceManualLedger, CommerceManualOrder
from ..serializers import iso
from ..time import utcnow

RESERVED = ("manual:", "commerce:", "campaign:", "coupon:")
ORDER_SOURCES = {
    "commerce": (CommerceOrder, CommerceLedger),
    "manual": (CommerceManualOrder, CommerceManualLedger),
}


def conflict():
    raise ApiError(409, 40922, "额度来源或流水不一致，请人工核对", detail="source_conflict")


def require_unused(db, key):
    if (
        db.scalar(select(AIWalletBucket.id).where(AIWalletBucket.grant_key == key).limit(1))
        is not None
    ):
        conflict()


def grant_event(db, bucket):
    events = db.scalars(
        select(AIWalletEvent)
        .where(AIWalletEvent.bucket_id == bucket.id, AIWalletEvent.kind == "grant")
        .limit(2)
    ).all()
    if len(events) != 1:
        conflict()
    event = events[0]
    if event.run_id is not None or event.reserved_delta or event.available_delta <= 0:
        conflict()
    return event


def details(bucket, units):
    return dict(
        user_id=bucket.user_id,
        grant_key=bucket.grant_key,
        units=units,
        scope=bucket.scope,
        expires_at=iso(bucket.expires_at),
    )


def _verify_admin(db, bucket, event):
    # A lost or moved bucket can leave a second authorization for the same
    # recipient and key. Check both identities, including on a POST retry.
    changes = AIPlatformAudit.changes
    audits = db.execute(
        select(AIPlatformAudit, User.created_at)
        .outerjoin(User, User.id == AIPlatformAudit.actor_id)
        .where(
            AIPlatformAudit.action == "wallet.grant",
            or_(
                AIPlatformAudit.resource_id == str(bucket.id),
                (changes["grant_key"].as_string() == bucket.grant_key)
                & (cast(changes["user_id"].as_string(), String) == str(bucket.user_id)),
            ),
        )
        .limit(2)
    ).all()
    if len(audits) != 1:
        conflict()
    audit, actor_created = audits[0]
    if (
        actor_created is None
        or audit.resource_id != str(bucket.id)
        or bucket.expires_at is None
        or event.created_at < actor_created
        or audit.actor_id != event.actor_id
        or audit.changes != details(bucket, event.available_delta)
        or type(audit.changes["user_id"]) is not int
        or type(audit.changes["units"]) is not int
    ):
        conflict()

    # An administrator grant has no purchase to refund. Later movements must
    # belong to the recipient's own run, or be an actual expiry of this grant.
    entry = AIWalletEvent
    invalid = db.scalar(
        select(entry.id)
        .outerjoin(AIWalletRun, AIWalletRun.id == entry.run_id)
        .where(
            entry.bucket_id == bucket.id,
            entry.id != event.id,
            or_(
                entry.actor_id != bucket.user_id,
                entry.kind.not_in(("reserve", "release", "settle", "expire")),
                (entry.kind == "expire") & (entry.created_at < bucket.expires_at),
                entry.run_id.is_(None) & (entry.kind != "expire"),
                entry.run_id.is_not(None) & AIWalletRun.user_id.is_distinct_from(bucket.user_id),
            ),
        )
        .limit(1)
    )
    if invalid is not None:
        conflict()


def _verify_order(db, source, ref, user_id, units):
    model, ledger = ORDER_SOURCES[source]
    order = db.scalar(select(model).where(model.order_no == ref, model.user_id == user_id))
    if (
        order is None
        or not isinstance(order.product_snapshot, dict)
        or order.product_snapshot.get("kind") != "token"
        or type(order.product_snapshot.get("token_units")) is not int
        or order.product_snapshot["token_units"] != units
        or order.fulfilled_at is None
    ):
        conflict()
    if source == "commerce":
        if (
            order.status not in ("fulfilled", "partially_refunded", "refunded")
            or order.payment_status != "paid"
            or order.paid_at is None
            or order.fulfillment_status != "done"
        ):
            conflict()
    elif order.status not in ("fulfilled", "refunded") or order.confirmed_at is None:
        conflict()
    # Refunds create separate debits. The original credit must still be unique.
    credits = db.execute(
        select(ledger.units, ledger.amount_cents)
        .where(ledger.order_id == order.id, ledger.account == "token", ledger.direction == "credit")
        .limit(2)
    ).all()
    if credits != [(units, order.amount_cents)]:
        conflict()


def coupon_units(db, coupon):
    value = coupon.value
    if not isinstance(value, dict):
        conflict()
    units = value.get("units")
    # Older coupons can encode an integer as a decimal string.
    if isinstance(units, str) and units.isascii() and units.isdigit() and len(units) <= 10:
        units = int(units)
    if type(units) is not int or not 0 < units <= 2_000_000_000:
        conflict()
    if coupon.campaign_id is not None:
        claims = db.scalars(
            select(MarketingClaim).where(MarketingClaim.coupon_id == coupon.id).limit(2)
        ).all()
        if len(claims) != 1:
            conflict()
        claim = claims[0]
        snapshot = claim.reward_snapshot
        if (
            claim.user_id != coupon.user_id
            or claim.campaign_id != coupon.campaign_id
            or claim.status != "granted"
            or claim.granted_at is None
            or not isinstance(snapshot, dict)
            or snapshot.get("type") != "coupon"
            or snapshot.get("coupon_code") != coupon.code
            or value.get("kind") != "token_units"
            or snapshot.get("value") != value
        ):
            conflict()
    return units


def verify(db, bucket):
    event = grant_event(db, bucket)
    key = bucket.grant_key
    if not key.startswith(RESERVED):
        _verify_admin(db, bucket, event)
        return event
    if event.actor_id != bucket.user_id or bucket.scope != "general":
        conflict()
    source, ref = key.split(":", 1)
    if source in ORDER_SOURCES:
        _verify_order(db, source, ref, bucket.user_id, event.available_delta)
    elif source == "campaign":
        cid, _, number = ref.partition(":")
        claim = db.scalar(
            select(MarketingClaim).where(
                MarketingClaim.claim_no == number, MarketingClaim.user_id == bucket.user_id
            )
        )
        if (
            not claim
            or str(claim.campaign_id) != cid
            or claim.status != "granted"
            or claim.granted_at is None
            or not isinstance(claim.reward_snapshot, dict)
            or claim.reward_snapshot.get("type") != "token_units"
            or type(claim.reward_snapshot.get("token_units")) is not int
            or claim.reward_snapshot["token_units"] != event.available_delta
            or claim.reward_snapshot.get("token_expires_at") != iso(bucket.expires_at)
        ):
            conflict()
    else:
        if not ref.isascii() or not ref.isdigit() or len(ref) > 10 or int(ref) > 2147483647:
            conflict()
        coupon = db.get(MarketingCoupon, int(ref))
        if (
            not coupon
            or str(coupon.id) != ref
            or coupon.user_id != bucket.user_id
            or coupon.kind != "token_units"
            or coupon.status != "used"
            or coupon.used_at is None
            or coupon_units(db, coupon) != event.available_delta
        ):
            conflict()
    return event


def lock_for_lookup(db, user_id):
    # A lookup must not report "missing" while the writer owns the wallet.
    try:
        if db.get_bind().dialect.name == "sqlite":
            conn = db.connection()
            timeout = int(conn.exec_driver_sql("PRAGMA busy_timeout").scalar_one())
            try:
                conn.exec_driver_sql("PRAGMA busy_timeout=0")
                conn.exec_driver_sql("BEGIN IMMEDIATE")
            finally:
                conn.exec_driver_sql(f"PRAGMA busy_timeout={timeout}")
        if (
            db.scalar(select(User.id).where(User.id == user_id).with_for_update(nowait=True))
            is None
        ):
            raise ApiError(404, 40401, "目标不存在", detail="unavailable")
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03" or getattr(
            exc.orig, "sqlite_errorcode", None
        ) in (5, 6):
            raise ApiError(409, 40922, "钱包处理中，请稍后核对", detail="wallet_busy") from exc
        raise


def check_orphan(db, user_id, key):
    rows = db.scalars(
        select(AIPlatformAudit.changes).where(
            AIPlatformAudit.action == "wallet.grant",
            AIPlatformAudit.changes["grant_key"].as_string() == key,
        )
    )
    # The text form can identify conflicting history after a restore. It
    # never suffices to verify a receipt, which still requires an integer.
    if any(row.get("user_id") in (user_id, str(user_id)) for row in rows):
        conflict()


def receipt(db, bucket, actor_id):
    if bucket is None:
        raise ApiError(404, 40401, "没有已提交的发放回执", detail="not_committed")
    if bucket.grant_key.startswith(RESERVED):
        raise ApiError(403, 40301, "无法访问此发放回执", detail="unavailable")
    event = verify(db, bucket)
    if event.actor_id != actor_id:
        raise ApiError(403, 40301, "无法访问此发放回执", detail="unavailable")
    amounts = db.execute(
        select(
            func.sum(AIWalletEvent.available_delta), func.sum(AIWalletEvent.reserved_delta)
        ).where(AIWalletEvent.bucket_id == bucket.id)
    ).one()
    if tuple(amounts) != (bucket.available, bucket.reserved):
        conflict()
    return {
        **details(bucket, event.available_delta),
        "bucket_id": bucket.id,
        "actor_id": actor_id,
        "status": "committed",
        "expired": bucket.expires_at is not None and bucket.expires_at <= utcnow(),
        "source_complete": True,
        "consistent": True,
    }


def reconcile(db, item):
    bucket = db.get(AIWalletBucket, item["bucket_id"])
    try:
        event = verify(db, bucket)
    except ApiError:
        item.update(source_complete=False)
    else:
        item.update(source_complete=True, actor_id=event.actor_id)
    item["source"] = (
        bucket.grant_key.partition(":")[0] if bucket.grant_key.startswith(RESERVED) else "admin"
    )
    item["business_key"] = bucket.grant_key


def recent(db, user_id, actor_id, before, limit):
    query = (
        select(AIWalletBucket)
        .join(AIPlatformAudit, AIPlatformAudit.resource_id == cast(AIWalletBucket.id, String))
        .where(
            AIWalletBucket.user_id == user_id,
            AIPlatformAudit.action == "wallet.grant",
            AIPlatformAudit.actor_id == actor_id,
        )
    )
    if before is not None:
        query = query.where(AIWalletBucket.id < before)
    rows = db.scalars(query.order_by(AIWalletBucket.id.desc()).limit(limit + 1)).all()
    return {
        "items": [receipt(db, bucket, actor_id) for bucket in rows[:limit]],
        "next_before_id": rows[limit - 1].id if len(rows) > limit else None,
    }
