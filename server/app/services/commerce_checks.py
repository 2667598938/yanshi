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
from .commerce import REAL_PROVIDERS, validate_refund_result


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
    stmt = _source(kind, day)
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


def _compare(adapter, payment, order, refund, snapshot):
    if refund:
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
    result = adapter.query(order.order_no)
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
            try:
                adapter = payment_adapters.adapter_for(settings, payment.provider)
                status = _compare(adapter, payment, order, refund, snapshot)
            except payment_adapters.PaymentError:
                status = "unavailable"
            with sessions() as db:
                count += db.execute(
                    update(Check)
                    .where(Check.subject == subject, Check.lease == lease)
                    .values(status=status, lease=None, checked_at=utcnow(), snapshot=snapshot)
                ).rowcount
                db.commit()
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
    stmt = select(Check).where(Check.day == day.isoformat(), Check.bill_id == bill_id)
    total = (
        None
        if bill_id is not None
        else sum(
            db.scalar(select(func.count()).select_from(_source(k, day).subquery()))
            for k in ("payment", "refund")
        )
    )
    counts = dict(
        db.execute(
            select(Check.status, func.count())
            .where(Check.day == day.isoformat(), Check.bill_id == bill_id)
            .group_by(Check.status)
        ).all()
    )
    rows = db.scalars(
        stmt.order_by(Check.status == "matched", Check.subject).offset(offset).limit(50)
    )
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
                else []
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
        writer.writerow(
            [
                "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in values
            ]
        )
    return "\ufeff" + out.getvalue()
