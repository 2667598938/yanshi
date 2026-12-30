"""按 UTC 创建日核对支付、退款。外部只调用查单，不触发履约或退款。"""

import csv
import io
import secrets
from datetime import datetime, time, timedelta

from sqlalchemy import String, cast, func, or_, select, update
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models.commerce import CommerceCheck as Check
from ..models.commerce import CommerceOrder as Order
from ..models.commerce import CommercePayment as Payment
from ..models.commerce import CommerceRefund as Refund
from ..serializers import iso
from ..time import utcnow
from . import operation_policy, payment_adapters
from .commerce import (
    PAYMENT_EXCEPTIONS,
    REAL_PROVIDERS,
    stage_reconciliation_exception,
    validate_refund_result,
)


def _source(kind, day):
    if day.year > 9998:
        raise ApiError(400, 40001, "日期超出查询范围")
    start = datetime.combine(day, time.min)
    model = Refund if kind == "refund" else Payment
    subject = kind + "-" + cast(model.id, String)
    stmt = select(subject.label("subject"), Payment, Order).join_from(
        Payment, Order, Order.id == Payment.order_id
    )
    if model is Refund:
        stmt = (
            stmt.add_columns(Refund)
            .join(Refund, Refund.order_id == Order.id)
            .where(
                Refund.status.in_(["processing", "success", "failed"]),
                Payment.status.in_(["paid", "refunded"]),
            )
        )
    return stmt.where(
        Payment.provider.in_(REAL_PROVIDERS),
        model.created_at >= start,
        model.created_at < start + timedelta(days=1),
    )


def _claim(db, day, kind):
    # 对同一流水抢占一次，超时认领后旧进程的写入失效。
    now = utcnow()
    stale = now - timedelta(minutes=5)
    reclaim = or_(
        (Check.status == "running") & (Check.checked_at < stale),
        Check.status.in_(["pending", "unavailable"])
        & Check.reviewer_id.is_(None)
        & (Check.checked_at < now - timedelta(hours=6)),
    )
    stmt = _source(kind, day).where(Payment.status.not_in(PAYMENT_EXCEPTIONS))
    key = stmt.selected_columns.subject
    found = db.execute(
        stmt.outerjoin(Check, Check.subject == key)
        .where(or_(Check.subject.is_(None), reclaim))
        .order_by(key)
        .limit(1)
    ).first()
    if not found:
        return None
    subject, payment, order, *rest = found
    refund = rest[0] if rest else None
    source = refund or payment
    lease = secrets.token_hex(16)
    snapshot = dict(
        local_status=source.status,
        local_cents=source.amount_cents,
        trade_no=refund.provider_refund_no if refund else payment.provider_trade_no,
        currency=order.currency,
        fulfillment=order.fulfillment_status,
    )
    values = dict(
        day=day.isoformat(),
        order_no=order.order_no,
        refund_no=refund.refund_no if refund else "",
        provider=payment.provider,
        status="running",
        lease=lease,
        checked_at=now,
        snapshot=snapshot,
    )
    for obj in (order, payment, *rest):
        db.expunge(obj)
    if not db.execute(
        update(Check).where(Check.subject == subject, reclaim).values(**values)
    ).rowcount:
        db.add(Check(subject=subject, **values))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return subject, lease, payment, order, refund, snapshot


def _compare_refund(adapter, payment, order, refund, snapshot):
    opts = {"order_no": order.order_no} if payment.provider == "alipay" else {}
    result = adapter.query_refund(refund.refund_no, **opts)
    snapshot.update(
        remote_status=result.status,
        remote_cents=result.amount_cents,
        remote_trade=result.provider_refund_no,
    )
    try:
        validate_refund_result(result, refund, order, payment)
    except ApiError:
        return "mismatch"
    if refund.status != result.status:
        return "mismatch"
    return "pending" if result.status == "processing" else "matched"


def _compare_payment(result, payment, order, snapshot):
    snapshot.update(
        remote_status=result.payload.get("trade_state")
        or result.payload.get("trade_status")
        or "unknown",
        remote_cents=result.amount_cents,
        remote_trade=result.provider_trade_no,
    )
    if (
        order.order_no != result.order_no
        or order.amount_cents != result.amount_cents
        or payment.amount_cents != result.amount_cents
        or order.currency != result.currency
        or payment.currency != result.currency
    ):
        return "mismatch"
    if order.fulfillment_status == "done" and order.payment_status != "paid":
        return "fulfillment"
    if not result.paid:
        return "mismatch" if payment.status in {"paid", "refunded"} else "pending"
    if payment.status not in {"paid", "refunded"} or order.payment_status != "paid":
        return "missing_payment"
    if payment.provider_trade_no != result.provider_trade_no:
        return "mismatch"
    if order.fulfillment_status != "done":
        return "fulfillment"
    return "matched"


def reconcile(sessions, settings, day, limit=4):
    if not settings.commerce_reconciliation_enabled:
        return 0
    count = 0
    for kind in ("refund", "payment"):
        while count < limit:
            with sessions() as db:
                job = _claim(db, day, kind)
            if not job:
                break
            subject, lease, payment, order, refund, snapshot = job
            receipt = None
            try:
                adapter = payment_adapters.adapter_for(settings, payment.provider)
                if refund:
                    status = _compare_refund(adapter, payment, order, refund, snapshot)
                else:
                    result = adapter.query(order.order_no)
                    status = _compare_payment(result, payment, order, snapshot)
                    if (
                        result.paid
                        and status in {"missing_payment", "mismatch"}
                        and result.order_no == order.order_no
                        and result.provider_trade_no != payment.provider_trade_no
                        and payment.amount_cents == result.amount_cents
                        and payment.currency == result.currency
                    ):
                        receipt = result
            except payment_adapters.PaymentError:
                status = "unavailable"
            with sessions() as db:
                updated = db.execute(
                    update(Check)
                    .where(Check.subject == subject, Check.lease == lease)
                    .values(status=status, lease=None, checked_at=utcnow(), snapshot=snapshot)
                ).rowcount
                if updated and receipt:
                    # 在原核对租约内独立登记，订单状态以重新上锁后的事实为准。
                    try:
                        with db.begin_nested():
                            stage_reconciliation_exception(db, payment.provider, receipt)
                    except (ApiError, IntegrityError):
                        # 交易归属或事件冲突时保留原比对差异，不认领其他订单的款项。
                        db.execute(
                            update(Check).where(Check.subject == subject).values(status="mismatch")
                        )
                db.commit()
                count += updated
    return count


def daily(sessions, settings):
    if not getattr(settings, "commerce_reconciliation_enabled", False):
        return
    now = utcnow()
    with sessions() as db:
        policy = operation_policy.current(db, settings)
        if policy.checks_paused or not operation_policy.claim_checks(
            db, policy.check_interval_minutes, now
        ):
            return
    today = now.date()
    remaining = policy.check_batch
    for days in range(1, policy.check_days + 1):
        remaining -= reconcile(sessions, settings, today - timedelta(days=days), remaining)
        if not remaining:
            break


def report(db, day, offset=0, bill_id=None):
    total = (
        None
        if bill_id is not None
        else sum(
            db.scalar(select(func.count()).select_from(_source(k, day).subquery()))
            for k in ("payment", "refund")
        )
    )
    return _page(
        db,
        (Check.day == day.isoformat(), Check.bill_id == bill_id),
        (Check.status == "matched", Check.subject),
        offset,
        total,
    )


def pending_receipts(db, offset=0):
    return _page(
        db,
        (
            Check.status.in_(PAYMENT_EXCEPTIONS),
            Check.bill_id.is_(None),
            Check.reviewer_id.is_(None),
        ),
        (Check.checked_at, Check.subject),
        offset,
    )


def _page(db, filters, ordering, offset, total=None):
    counts = dict(
        db.execute(select(Check.status, func.count()).where(*filters).group_by(Check.status)).all()
    )
    rows = db.scalars(select(Check).where(*filters).order_by(*ordering).offset(offset).limit(50))
    return dict(
        total=sum(counts.values()) if total is None else total,
        counts=counts,
        items=[
            dict(
                subject=r.subject,
                provider=r.provider,
                order_no=r.order_no,
                refund_no=r.refund_no,
                status=r.status,
                checked_at=iso(r.checked_at),
                reviewer_id=r.reviewer_id,
                reviewed_at=iso(r.reviewed_at),
                note=r.note,
                **r.snapshot,
            )
            for r in rows
        ],
    )


def review(db, subject, reviewer_id, note):
    if not note.strip():
        raise ApiError(400, 40001, "请填写核对依据")
    if (
        db.execute(
            update(Check)
            .where(
                Check.subject == subject,
                Check.status.not_in(["running", "matched"]),
                Check.reviewer_id.is_(None),
            )
            .values(reviewer_id=reviewer_id, note=note.strip(), reviewed_at=utcnow())
        ).rowcount
        != 1
    ):
        raise ApiError(409, 40901, "记录已处理或无需标记")


def export_csv(db, day, bill_id=None):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "账单日 UTC+8" if bill_id else "创建日 UTC",
            "渠道",
            "订单",
            "退款单",
            "本地流水",
            "渠道流水",
            "本地分",
            "渠道分",
            "币种",
            "本地状态",
            "渠道状态",
            "核对状态",
            "查询 UTC",
            "复核人",
            "复核说明",
            *(
                [
                    "账单批次",
                    "渠道时间",
                    "本地时间 UTC",
                    "手续费（元）",
                    "账单原交易号",
                    "本地原交易号",
                    "账单原金额（分）",
                    "本地原金额（分）",
                ]
                if bill_id
                else ["来源", "事件号", "原渠道", "关单 UTC", "复核 UTC"]
            ),
        ]
    )
    for r in db.scalars(
        select(Check)
        .where(Check.day == day.isoformat(), Check.bill_id == bill_id)
        .order_by(Check.subject)
        .execution_options(yield_per=500)
    ):
        s = r.snapshot
        values = [
            r.day,
            r.provider,
            r.order_no,
            r.refund_no,
            s["trade_no"],
            s.get("remote_trade"),
            s["local_cents"],
            s.get("remote_cents"),
            s["currency"],
            s["local_status"],
            s.get("remote_status"),
            r.status,
            iso(r.checked_at),
            r.reviewer_id,
            r.note,
        ]
        if bill_id:
            values.extend(
                [
                    bill_id,
                    s.get("remote_time"),
                    s.get("local_time"),
                    s.get("fee_yuan"),
                    s.get("payment_trade"),
                    s.get("local_payment"),
                    s.get("order_cents"),
                    s.get("local_order_cents"),
                ]
            )
        else:
            values.extend(
                [
                    s.get("source"),
                    s.get("event_id"),
                    s.get("original_provider"),
                    s.get("closed_at"),
                    iso(r.reviewed_at),
                ]
            )
        writer.writerow(
            [
                "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in values
            ]
        )
    return "\ufeff" + out.getvalue()
