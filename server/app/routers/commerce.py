"""商业化接口：商品、订单、沙箱支付、退款、财务与后台商品管理。"""

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import CommerceProduct, CommerceRefund
from ..models.commerce import CommerceBill
from ..schemas.commerce import (
    CheckoutQuoteInput,
    CheckReviewInput,
    CommerceConfigInput,
    CreateOrderInput,
    MembershipResolution,
    ProductInput,
    ProductPatchInput,
    RefundRequestInput,
    RefundReviewInput,
    StartPaymentInput,
)
from ..serializers import iso
from ..services import commerce, commerce_checks, merchant_bills
from ..services import commerce_membership_reviews as membership_reviews
from ..services.review_pages import review_page
from ..time import utcnow

router = APIRouter(prefix="/api/v1", tags=["commerce"])


@router.get("/commerce/products")
def products(request: Request, db=Depends(get_db)):
    return _catalog(request, db)


@router.get("/commerce/my-products")
def my_products(request: Request, user=Depends(get_current_user), db=Depends(get_db)):
    return _catalog(request, db, user)


def _catalog(request, db, user=None):
    mode = commerce.payment_mode(db, request.app.state.settings)
    return ok(
        {
            "payment_mode": mode,
            "purchasable": commerce.purchasable(db, request.app.state.settings),
            "manual_purchasable": commerce.manual_purchasable(db, request.app.state.settings),
            "items": commerce.list_products(db, user=user),
        }
    )


@router.post("/commerce/quotes")
def checkout_quote(
    body: CheckoutQuoteInput, request: Request, user=Depends(get_current_user), db=Depends(get_db)
):
    return ok(
        commerce.checkout_quote(db, request.app.state.settings, user, body.sku, body.coupon_code)
    )


@router.post("/commerce/orders")
def create_order(
    body: CreateOrderInput, request: Request, user=Depends(get_current_user), db=Depends(get_db)
):
    row = commerce.create_order(
        db,
        request.app.state.settings,
        user,
        body.sku,
        body.idempotency_key,
        body.coupon_code,
        body.confirmation,
    )
    audit(db, request, "commerce.order.create", user.id, detail=row.order_no)
    db.commit()
    return ok(commerce.order_payload(row, include_payments=True, db=db))


@router.get("/commerce/orders")
def my_orders(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(commerce.list_user_orders(db, user.id))


@router.get("/commerce/orders/{order_no}")
def order_detail(order_no: str, user=Depends(get_current_user), db=Depends(get_db)):
    row = commerce._get_order(db, order_no)
    if row.user_id != user.id:
        raise ApiError(404, 40401, "订单不存在")
    return ok(commerce.order_payload(row, include_payments=True, db=db))


@router.post("/commerce/orders/{order_no}/cancel")
def cancel_order(
    order_no: str,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = commerce.cancel_order(db, request.app.state.settings, user, order_no)
    audit(db, request, "commerce.order.cancel", user.id, detail=order_no)
    db.commit()
    return ok(commerce.order_payload(row))


@router.post("/commerce/orders/{order_no}/pay")
def pay(
    order_no: str,
    body: StartPaymentInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    payment = commerce.start_payment(db, request.app.state.settings, user, order_no, body.provider)
    audit(db, request, "commerce.payment.start", user.id, detail=f"{order_no}:{body.provider}")
    db.commit()
    return ok(
        {
            "provider": payment.provider,
            "provider_trade_no": payment.provider_trade_no,
            "payment_url": payment.payment_url,
            "amount_cents": payment.amount_cents,
            "expires_in": commerce.payment_seconds(payment),
        }
    )


@router.post("/commerce/orders/{order_no}/sync-payment")
def sync_payment(
    order_no: str,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    request.app.state.transient.limit(f"payment-sync:{user.id}", 12, 60)
    row = commerce.sync_payment(db, request.app.state.settings, user.id, order_no)
    audit(db, request, "commerce.payment.sync", user.id, detail=f"{order_no}:{row.payment_status}")
    db.commit()
    return ok(commerce.order_payload(row, include_payments=True, db=db))


@router.post("/commerce/orders/{order_no}/sandbox-pay")
def sandbox_pay(
    order_no: str,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    """仅非生产 sandbox 模式；真实渠道不得走此入口。"""
    row = commerce.pay_sandbox(db, request.app.state.settings, user, order_no)
    audit(db, request, "commerce.payment.sandbox", user.id, detail=order_no)
    db.commit()
    return ok(commerce.order_payload(row, include_payments=True, db=db))


@router.get("/commerce/orders/{order_no}/refund-preview")
def preview_refund(order_no: str, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(commerce.refund_preview(db, user, order_no))


@router.post("/commerce/refunds")
def request_refund(
    body: RefundRequestInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = commerce.request_refund(
        db, user, body.order_no, body.reason, body.amount_cents, body.benefit_units
    )
    audit(db, request, "commerce.refund.request", user.id, detail=row.refund_no)
    db.commit()
    return ok(
        {
            "refund_no": row.refund_no,
            "status": row.status,
            "amount_cents": row.amount_cents,
        }
    )


@router.post("/commerce/webhooks/{provider}")
async def webhook(provider: str, request: Request, db=Depends(get_db)):
    if provider not in commerce.REAL_PROVIDERS:
        raise ApiError(404, 40401, "支付渠道不存在")
    if provider == "wechat":
        raw = await request.body()
        try:
            body = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ApiError(400, 40001, "支付回调编码无效") from exc
        result = commerce.handle_webhook(
            db, request.app.state.settings, provider, headers=request.headers, raw_body=body
        )
    else:
        fields = await request.form()
        if len(fields.multi_items()) != len(fields) or any(
            not isinstance(v, str) for v in fields.values()
        ):
            raise ApiError(400, 40001, "支付回调字段重复或类型错误")
        form = dict(fields)
        result = commerce.handle_webhook(db, request.app.state.settings, provider, params=form)
    if provider == "alipay":
        return PlainTextResponse("success" if result["received"] else "failure")
    return JSONResponse({"code": "SUCCESS" if result["received"] else "FAIL", "message": "成功"})


# ---------------------------------------------------------------- 管理后台
@router.get("/admin/commerce/config")
def admin_config(request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    settings = request.app.state.settings
    mode = commerce.payment_mode(db, settings)
    return ok(
        {
            "payment_mode": mode,
            "sandbox_allowed": settings.environment != "production",
            "online_enabled": settings.commerce_online_enabled,
            "wechat_configured": bool(
                settings.wechat_pay_mch_id
                and settings.wechat_pay_app_id
                and settings.wechat_pay_cert_serial
                and settings.wechat_pay_private_key
                and settings.wechat_pay_platform_public_key
                and len(settings.wechat_pay_api_v3_key) == 32
            ),
            "alipay_configured": bool(
                settings.alipay_app_id
                and settings.alipay_private_key
                and settings.alipay_public_key
            ),
        }
    )


@router.put("/admin/commerce/config")
def admin_set_config(
    body: CommerceConfigInput, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    if body.payment_mode == "sandbox" and request.app.state.settings.environment == "production":
        raise ApiError(403, 40301, "生产环境禁止沙箱支付")
    commerce.set_payment_mode(db, body.payment_mode, admin.id)
    audit(db, request, "commerce.config", admin.id, detail=body.payment_mode)
    db.commit()
    return ok({"payment_mode": body.payment_mode})


@router.get("/admin/commerce/products")
def admin_products(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(commerce.list_products(db, include_inactive=True))


@router.post("/admin/commerce/products")
def admin_create_product(
    body: ProductInput, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    if body.kind == "membership" and body.days <= 0:
        raise ApiError(400, 40001, "会员商品必须设置有效天数")
    if body.kind == "token" and body.token_units <= 0:
        raise ApiError(400, 40001, "Token 商品必须设置发放额度")
    exists = db.scalar(select(CommerceProduct).where(CommerceProduct.sku == body.sku))
    if exists is not None:
        raise ApiError(409, 40901, "这个商品编号已使用，请换一个")
    row = CommerceProduct(
        sku=body.sku,
        kind=body.kind,
        title=body.title,
        description=body.description,
        price_cents=body.price_cents,
        original_price_cents=body.original_price_cents,
        level=body.level,
        badge=body.badge,
        perks=body.perks,
        featured=1 if body.featured else 0,
        purchase_limit_per_user=body.purchase_limit_per_user,
        audience=body.audience,
        currency=body.currency,
        days=body.days if body.kind == "membership" else 0,
        token_units=body.token_units if body.kind == "token" else 0,
        token_valid_days=body.token_valid_days,
        active=1 if body.active else 0,
        sort_order=body.sort_order,
    )
    db.add(row)
    audit(db, request, "commerce.product.create", admin.id, detail=body.sku)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40901, "商品创建冲突，请刷新列表后核对") from None
    db.refresh(row)
    return ok(commerce.product_payload(row, admin=True))


@router.patch("/admin/commerce/products/{sku}")
def admin_patch_product(
    sku: str,
    body: ProductPatchInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    commerce._write(db)
    row = db.scalar(select(CommerceProduct).where(CommerceProduct.sku == sku).with_for_update())
    if row is None:
        raise ApiError(404, 40401, "商品不存在")
    if body.expected_version is not None and body.expected_version != row.version:
        raise ApiError(409, 40901, "商品刚被其他人修改，请重新查看后再保存")
    changed = False
    for field in (
        "title",
        "description",
        "price_cents",
        "original_price_cents",
        "level",
        "badge",
        "perks",
        "purchase_limit_per_user",
        "audience",
        "days",
        "token_units",
        "token_valid_days",
        "sort_order",
    ):
        value = getattr(body, field)
        if value is not None and getattr(row, field) != value:
            setattr(row, field, value)
            changed = True
    if body.active is not None and bool(row.active) != body.active:
        row.active = 1 if body.active else 0
        changed = True
    if body.featured is not None and bool(row.featured) != body.featured:
        row.featured = 1 if body.featured else 0
        changed = True
    if row.active and (row.days if row.kind == "membership" else row.token_units) <= 0:
        raise ApiError(400, 40001, "请先填写有效的会员天数或额度再上架")
    if changed:
        row.version += 1
        row.updated_at = utcnow()
    fields = sorted(body.model_fields_set - {"expected_version"})
    audit(
        db,
        request,
        "commerce.product.patch",
        admin.id,
        detail=f"{sku} v{row.version} {','.join(fields)}",
    )
    db.commit()
    return ok(commerce.product_payload(row, admin=True))


@router.get("/admin/commerce/orders")
def admin_orders(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(commerce.admin_orders(db))


@router.get("/admin/commerce/refunds")
def admin_refunds(
    status: str = Query(default=""),
    paged: bool = False,
    after: int = Query(0, ge=0, le=2147483647),
    through: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(25, ge=1, le=100),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    if paged:
        return ok(review_page(db, CommerceRefund, status, after, through, limit))
    return ok(commerce.admin_refunds(db))


@router.post("/admin/commerce/refunds/{refund_no}/review")
def admin_review_refund(
    refund_no: str,
    body: RefundReviewInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = commerce.review_refund(
        db,
        request.app.state.settings,
        admin,
        refund_no,
        body.decision,
        body.note,
        body.benefit_units,
    )
    audit(db, request, "commerce.refund.review", admin.id, detail=f"{refund_no}:{body.decision}")
    db.commit()
    return ok(commerce.refund_payload(row, db))


@router.post("/admin/commerce/refunds/{refund_no}/sync")
def admin_sync_refund(
    refund_no: str, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    row = commerce.sync_refund(db, request.app.state.settings, admin, refund_no)
    audit(db, request, "commerce.refund.sync", admin.id, detail=refund_no)
    db.commit()
    return ok(commerce.refund_payload(row, db))


@router.get("/admin/commerce/finance")
def admin_finance(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(commerce.finance_summary(db))


@router.get("/admin/commerce/checks")
def checks(
    day: date,
    request: Request,
    offset: int = Query(0, ge=0),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(
        dict(
            enabled=request.app.state.settings.commerce_reconciliation_enabled,
            **commerce_checks.report(db, day, offset),
        )
    )


@router.get("/admin/commerce/checks/exceptions")
def pending_receipts(offset: int = Query(0, ge=0), db=Depends(get_db), admin=Depends(get_admin)):
    return ok(commerce_checks.pending_receipts(db, offset))


@router.post("/admin/commerce/checks/run/{day}")
def run_checks(day: date, request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    settings = request.app.state.settings
    if not settings.commerce_reconciliation_enabled:
        raise ApiError(409, 40901, "渠道对账未开启")
    audit(db, request, "commerce.check.run", admin.id, detail=day.isoformat())
    db.commit()
    return ok(
        dict(count=commerce_checks.reconcile(request.app.state.session_factory, settings, day))
    )


@router.post("/admin/commerce/checks/{subject}/review")
def review_check(
    subject: str,
    body: CheckReviewInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    commerce_checks.review(db, subject, admin.id, body.note)
    audit(db, request, "commerce.check.review", admin.id, detail=subject)
    db.commit()
    return ok()


@router.get("/admin/commerce/checks/export")
def export_checks(day: date, request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    audit(db, request, "commerce.check.export", admin.id, detail=day.isoformat())
    db.commit()
    return PlainTextResponse(
        commerce_checks.export_csv(db, day),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="checks-{day.isoformat()}.csv"',
        },
    )


def _bill_info(bill):
    return dict(
        id=bill.id,
        provider=bill.provider,
        day=bill.day,
        actor_id=bill.actor_id,
        digest=bill.digest,
        created_at=iso(bill.created_at),
        **bill.summary,
    )


async def _statement_bytes(request: Request, admin=Depends(get_admin)):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > merchant_bills.MAX_BYTES:
            raise ApiError(413, 40001, "账单超过 2 MiB")
        raw.extend(chunk)
    return bytes(raw)


@router.post("/admin/commerce/bills/{provider}/{day}")
def import_bill(
    provider: str,
    day: date,
    request: Request,
    raw: bytes = Depends(_statement_bytes),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    bill = merchant_bills.import_bill(
        db,
        request.app.state.settings,
        admin.id,
        provider,
        day,
        raw,
    )
    audit(db, request, "commerce.bill.import", admin.id, detail=str(bill.id))
    db.commit()
    return ok(_bill_info(bill))


@router.get("/admin/commerce/bills")
def bills(day: date, db=Depends(get_db), admin=Depends(get_admin)):
    return ok(
        [
            _bill_info(b)
            for b in db.scalars(
                select(CommerceBill)
                .where(CommerceBill.day == day.isoformat())
                .order_by(CommerceBill.id.desc())
            )
        ]
    )


def _bill_day(db, bill_id):
    bill = db.get(CommerceBill, bill_id)
    if not bill:
        raise ApiError(404, 40401, "未找到账单")
    return date.fromisoformat(bill.day)


@router.get("/admin/commerce/bills/{bill_id}")
def bill_report(
    bill_id: int, offset: int = Query(0, ge=0), db=Depends(get_db), admin=Depends(get_admin)
):
    return ok(commerce_checks.report(db, _bill_day(db, bill_id), offset, bill_id))


@router.get("/admin/commerce/bills/{bill_id}/export")
def export_bill(bill_id: int, request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    day = _bill_day(db, bill_id)
    audit(db, request, "commerce.bill.export", admin.id, detail=str(bill_id))
    db.commit()
    return PlainTextResponse(
        commerce_checks.export_csv(db, day, bill_id),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="bill-{bill_id}.csv"',
        },
    )


@router.get("/admin/commerce/membership-reviews")
def membership_review_queue(
    order_no: str = Query("", max_length=32),
    refund_no: str = Query("", max_length=32),
    after: int = Query(0, ge=0, le=2147483647),
    through: int = Query(0, ge=0, le=2147483647),
    limit: int = Query(25, ge=1, le=100),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(membership_reviews.pending(db, order_no, refund_no, after, through, limit))


@router.get("/admin/commerce/membership-reviews/{refund_no}")
def membership_review_receipt(refund_no: str, db=Depends(get_db), admin=Depends(get_admin)):
    return ok(membership_reviews.receipt(db, refund_no))


@router.post("/admin/commerce/membership-reviews/{refund_no}")
def resolve_membership_review(
    refund_no: str,
    body: MembershipResolution,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    result = membership_reviews.resolve(db, admin, refund_no, body)
    if result is not None:
        uid, detail = result
        audit(db, request, membership_reviews.action(refund_no), uid, detail=detail)
        db.flush()
    receipt = membership_reviews.receipt(db, refund_no)
    db.commit()
    return ok(receipt)
