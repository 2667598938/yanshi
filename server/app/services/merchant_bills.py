"""Compare administrator-provided statements, without trusting them as payment events."""

import csv
import hashlib
import io
import re
from collections import Counter
from datetime import datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..errors import ApiError
from ..models.commerce import (
    CommerceBill,
    CommerceCheck,
    CommerceOrder,
    CommercePayment,
    CommerceRefund,
)
from ..serializers import iso
from ..time import utcnow

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
FIELDS = "交易时间,应用ID,商户号,交易状态,商户订单号,渠道交易号,商户退款单号,渠道退款号,币种,订单金额,申请退款金额,手续费"
WX = {
    "公众账号ID": "应用ID",
    "微信订单号": "渠道交易号",
    "微信退款单号": "渠道退款号",
    "货币种类": "币种",
}
OFFSET = timedelta(hours=8)


def _require(valid):
    if not valid:
        raise ValueError


def _identifier(value, size):
    _require(len(value) <= size and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]*", value))
    return value


def _cents(value):
    _require(re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value))
    number = int(Decimal(value) * 100)
    _require(number > 0)
    return number


def _parse(raw, provider, day, settings):
    if len(raw) > MAX_BYTES:
        raise ApiError(413, 40001, "账单超过 2 MiB")
    if provider == "wechat":
        app, merchant = settings.wechat_pay_app_id, settings.wechat_pay_mch_id
    elif provider == "alipay":
        app, merchant = settings.alipay_app_id, settings.alipay_seller_id
    else:
        raise ApiError(400, 40001, "请选择微信或支付宝")
    if not app or not merchant:
        raise ApiError(409, 40901, "未配置该渠道的应用和商户标识")
    rows = []
    line = 1
    try:
        _require(1 < day.year < 9999)
        records = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        header = [x.strip() for x in next(records)]
        native = provider == "wechat" and "微信订单号" in header
        if native:
            header = [WX.get(x, x) for x in header]
        _require(len(set(header)) == len(header) and set(FIELDS.split(",")) <= set(header))
        for values in records:
            line = records.line_num
            if not values:
                continue
            if native and values[0].strip() == "总交易单数":
                totals = next(records)
                _require(
                    len(totals) == len(values)
                    and totals[0].strip().removeprefix("`") == str(len(rows))
                )
                columns = [name.strip() for name in values]
                _require(len(set(columns)) == len(columns))
                footer = dict(zip(columns, totals, strict=True))
                if "总手续费" in footer and all(r["fee_yuan"] for r in rows):
                    total_fee = footer["总手续费"].strip().removeprefix("`")
                    _require(re.fullmatch(r"-?[0-9]{1,14}(?:\.[0-9]{1,8})?", total_fee))
                    _require(Decimal(total_fee) == sum(Decimal(r["fee_yuan"]) for r in rows))
                _require(not any(records))
                break
            _require(len(rows) < MAX_ROWS)
            row = dict(zip(header, (v.strip().removeprefix("`") for v in values), strict=True))
            _require(row["应用ID"] == app and row["商户号"] == merchant)
            _require(row.get("子商户号", "") in {"", "0"} and row["币种"] == "CNY")
            stamp = datetime.strptime(row["交易时间"], "%Y-%m-%d %H:%M:%S")
            _require(stamp.date() == day and row["交易状态"] in {"SUCCESS", "REFUND"})
            refund = row["交易状态"] == "REFUND"
            if refund:
                _require(row.get("退款状态", "SUCCESS") == "SUCCESS")
            else:
                _require(not row["商户退款单号"] and not row["渠道退款号"])
                _require(
                    not row["申请退款金额"]
                    or re.fullmatch(r"0{1,9}(?:[.]0{1,2})?", row["申请退款金额"])
                )
            fee = row["手续费"]
            _require(not fee or re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,8})?", fee))
            total = _cents(row["订单金额"])
            amount = _cents(row["申请退款金额"]) if refund else total
            _require(amount <= total)
            trade = _identifier(row["渠道交易号"], 80)
            rows.append(
                dict(
                    order_no=_identifier(row["商户订单号"], 32),
                    refund_no=_identifier(row["商户退款单号"], 32) if refund else "",
                    remote_trade=_identifier(row["渠道退款号"], 80) if refund else trade,
                    payment_trade=trade,
                    remote_cents=amount,
                    order_cents=total,
                    fee_yuan=fee or None,
                    remote_time=stamp.isoformat() + "+08:00",
                    remote_status=row["交易状态"],
                )
            )
        _require(rows)
    except (ValueError, StopIteration, csv.Error) as exc:
        raise ApiError(
            400, 40001, f"账单第 {line} 行无效，请核对 UTF-8、列名、商户、日期、金额和状态"
        ) from exc
    return rows


def _local(db, day, provider):
    # Compare against local finalisation time, never creation time or a later duplicate webhook.
    start = datetime.combine(day, time.min) - OFFSET
    end = start + timedelta(days=1)
    now = utcnow()
    base = (
        select(CommerceOrder, CommercePayment)
        .join(CommercePayment, CommercePayment.order_id == CommerceOrder.id)
        .where(
            CommercePayment.provider == provider, CommercePayment.status.in_(["paid", "refunded"])
        )
    )
    payments = base.where(CommerceOrder.paid_at >= start, CommerceOrder.paid_at < end)
    refunds = (
        base.add_columns(CommerceRefund)
        .join(CommerceRefund, CommerceRefund.order_id == CommerceOrder.id)
        .where(
            CommerceRefund.status == "success",
            CommerceRefund.completed_at >= start,
            CommerceRefund.completed_at < end,
        )
    )
    result = {}
    for stmt in (payments, refunds):
        for order, payment, *rest in db.execute(stmt.limit(MAX_ROWS + 1)):
            refund = rest[0] if rest else None
            key = order.order_no, refund.refund_no if refund else ""
            if key in result or len(result) >= MAX_ROWS:
                raise ApiError(409, 40901, "本地重复到账或流水超出上限，需专项核对")
            result[key] = dict(
                trade_no=refund.provider_refund_no if refund else payment.provider_trade_no,
                local_payment=payment.provider_trade_no,
                local_cents=(refund or payment).amount_cents,
                local_order_cents=order.amount_cents,
                local_status=(refund or payment).status,
                local_time=iso(refund.completed_at if refund else order.paid_at),
                consistent=order.currency == payment.currency == "CNY"
                and order.amount_cents == payment.amount_cents
                and order.payment_status == "paid"
                and payment.verified_at is not None
                and order.paid_at == payment.verified_at
                and order.created_at <= payment.verified_at <= now
                and (
                    refund is None
                    or (
                        refund.user_id == order.user_id
                        and order.paid_at <= refund.completed_at <= now
                        and 0 < refund.amount_cents <= order.refunded_cents <= order.amount_cents
                    )
                ),
                fulfillment=order.fulfillment_status,
            )
    return result


def _status(local, remote):
    if not local:
        return "remote_only"
    if not remote:
        return "local_only"
    if (
        not local["consistent"]
        or local["local_payment"] != remote["payment_trade"]
        or local["trade_no"] != remote["remote_trade"]
        or local["local_cents"] != remote["remote_cents"]
        or local["local_order_cents"] != remote["order_cents"]
    ):
        return "mismatch"
    if local["fulfillment"] != "done" and not remote["refund_no"]:
        return "fulfillment"
    return "matched" if remote["fee_yuan"] is not None else "fee_unknown"


def import_bill(db, settings, actor, provider, day, raw):
    rows = _parse(raw, provider, day, settings)
    digest = hashlib.sha256(raw).hexdigest()
    lookup = select(CommerceBill).where(CommerceBill.digest == digest)
    existing = db.scalar(lookup)
    if existing:
        if existing.provider != provider or existing.day != day.isoformat():
            raise ApiError(409, 40901, "账单已归入其他渠道或日期")
        return existing
    totals = dict(
        rows=len(rows),
        payment_cents=sum(r["remote_cents"] for r in rows if not r["refund_no"]),
        refund_cents=sum(r["remote_cents"] for r in rows if r["refund_no"]),
        fee_yuan=format(sum(Decimal(r["fee_yuan"]) for r in rows), "f")
        if all(r["fee_yuan"] for r in rows)
        else None,
    )
    bill = CommerceBill(
        provider=provider, day=day.isoformat(), digest=digest, actor_id=actor, summary=totals
    )
    db.add(bill)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(lookup)
        if existing and existing.provider == provider and existing.day == day.isoformat():
            return existing
        raise
    local = _local(db, day, provider)
    keys = Counter((r["order_no"], r["refund_no"]) for r in rows)

    # Alipay refunds share the original transaction number, use the refund request as identity.
    def identity(row):
        if row["refund_no"]:
            return "refund", row["refund_no"] if provider == "alipay" else row["remote_trade"]
        return "payment", row["remote_trade"]

    trades = Counter(identity(r) for r in rows)
    now = utcnow()

    def add(index, key, source, remote, status):
        snapshot = {
            "currency": "CNY",
            "local_status": None,
            "local_cents": None,
            "trade_no": None,
            **source,
            **remote,
        }
        snapshot.pop("order_no", None)
        snapshot.pop("refund_no", None)
        db.add(
            CommerceCheck(
                subject=f"bill-{bill.id}-{index}",
                bill_id=bill.id,
                day=bill.day,
                provider=provider,
                order_no=key[0],
                refund_no=key[1],
                status=status,
                checked_at=now,
                snapshot=snapshot,
            )
        )

    for i, row in enumerate(rows):
        key = row["order_no"], row["refund_no"]
        source = local.get(key, {})
        duplicate = keys[key] > 1 or trades[identity(row)] > 1
        add(i, key, source, row, "duplicate" if duplicate else _status(source, row))
    for i, key in enumerate(sorted(local.keys() - keys.keys()), len(rows)):
        add(i, key, local[key], {}, "local_only")
    db.flush()
    return bill
