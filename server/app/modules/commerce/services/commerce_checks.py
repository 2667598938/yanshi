import csv
import io
from datetime import datetime, time, timedelta

from sqlalchemy import String, cast, func, select, update

from app.errors import ApiError
from app.models.commerce import CommerceCheck as Check
from app.models.commerce import CommerceOrder as Order
from app.models.commerce import CommercePayment as Payment
from app.models.commerce import CommerceRefund as Refund
from app.serializers import iso
from app.time import utcnow

from .commerce import REAL_PROVIDERS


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
