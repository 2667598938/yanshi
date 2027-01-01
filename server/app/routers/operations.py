"""运营联系方式与人工购买接口。"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import Attachment, OperationContact, User
from ..schemas.operations import (
    ContactInput,
    ContactPatch,
    ManualGiftInput,
    ManualOrderInput,
    ManualProofInput,
    ManualTransitionInput,
)
from ..services import operations

router = APIRouter(prefix="/api/v1", tags=["operations"])


def _proof_urls(db, keys):
    return [
        {"key": key, "url": f"/api/v1/attachments/view?key={key}"}
        for key in (keys or [])
        if db.scalar(select(Attachment.id).where(Attachment.object_key == key)) is not None
    ]


# ---------------------------------------------------------------- 用户联系方式
@router.get("/operation/contacts")
def contacts(
    placement: str = Query(default="me", pattern="^(vip|token|support|me|activity|all)$"),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    return ok(operations.visible_contacts(db, user, placement))


# ---------------------------------------------------------------- 人工订单
@router.post("/commerce/manual-orders")
def create_manual_order(
    body: ManualOrderInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = operations.create_manual_order(
        db,
        request.app.state.settings,
        user,
        body.sku,
        body.idempotency_key,
        body.note,
        body.coupon_code,
        body.confirmation,
    )
    audit(db, request, "commerce.manual.create", user.id, detail=row.order_no)
    db.commit()
    return ok(operations.manual_order_payload(row, db, proof_urls=_proof_urls(db, row.proof_keys)))


@router.get("/commerce/manual-orders")
def my_manual_orders(user=Depends(get_current_user), db=Depends(get_db)):
    rows = operations.user_manual_orders(db, user)
    return ok(rows)


@router.get("/commerce/manual-orders/{order_no}")
def manual_order_detail(order_no: str, user=Depends(get_current_user), db=Depends(get_db)):
    row = operations._get_manual_order(db, order_no)
    if row.user_id != user.id:
        raise ApiError(404, 40401, "人工订单不存在")
    return ok(operations.manual_order_payload(row, db, proof_urls=_proof_urls(db, row.proof_keys)))


@router.post("/commerce/manual-orders/{order_no}/contacted")
def mark_contacted(
    order_no: str,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = operations.mark_contacted(db, user, order_no)
    audit(db, request, "commerce.manual.contacted", user.id, detail=order_no)
    db.commit()
    return ok(operations.manual_order_payload(row, db))


@router.post("/commerce/manual-orders/{order_no}/proof")
def submit_proof(
    order_no: str,
    body: ManualProofInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = operations.submit_proof(db, user, order_no, body.proof_keys, body.note)
    audit(db, request, "commerce.manual.proof", user.id, detail=order_no)
    db.commit()
    return ok(operations.manual_order_payload(row, db, proof_urls=_proof_urls(db, row.proof_keys)))


@router.post("/commerce/manual-orders/{order_no}/cancel")
def cancel_manual_order(
    order_no: str,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = operations.cancel_manual_order(db, user, order_no)
    audit(db, request, "commerce.manual.cancel", user.id, detail=order_no)
    db.commit()
    return ok(operations.manual_order_payload(row, db))


# ---------------------------------------------------------------- 后台联系方式
@router.get("/admin/operation/contacts")
def admin_contacts(db=Depends(get_db), admin=Depends(get_admin)):
    rows = db.scalars(
        select(OperationContact).order_by(OperationContact.sort_order, OperationContact.id)
    ).all()
    return ok([operations.contact_payload(row) for row in rows])


@router.post("/admin/operation/contacts")
def admin_create_contact(
    body: ContactInput, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    row = operations.create_contact(db, body, admin.id)
    audit(db, request, "admin.operation.contact.create", admin.id, detail=str(row.id))
    db.commit()
    return ok(operations.contact_payload(row))


@router.patch("/admin/operation/contacts/{contact_id}")
def admin_update_contact(
    contact_id: int,
    body: ContactPatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    class PatchData(ContactPatch):
        pass

    # update_contact expects fields; pass the validated patch object directly.
    row = operations.update_contact(db, contact_id, body)
    audit(db, request, "admin.operation.contact.update", admin.id, detail=str(contact_id))
    db.commit()
    return ok(operations.contact_payload(row))


@router.delete("/admin/operation/contacts/{contact_id}")
def admin_disable_contact(
    contact_id: int, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    row = operations.set_contact_active(db, contact_id, False)
    audit(db, request, "admin.operation.contact.disable", admin.id, detail=str(contact_id))
    db.commit()
    return ok(operations.contact_payload(row))


# ---------------------------------------------------------------- 后台人工订单
@router.get("/admin/commerce/manual-orders")
def admin_manual_orders(
    status: str | None = Query(default=None),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(operations.admin_list_manual_orders(db, status))


@router.get("/admin/commerce/manual-orders/{order_no}")
def admin_manual_order_detail(order_no: str, db=Depends(get_db), admin=Depends(get_admin)):
    row = operations._get_manual_order(db, order_no)
    return ok(
        operations.manual_order_payload(
            row, db, include_admin=True, proof_urls=_proof_urls(db, row.proof_keys)
        )
    )


@router.post("/admin/commerce/manual-orders/{order_no}/transition")
def admin_manual_transition(
    order_no: str,
    body: ManualTransitionInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = operations.admin_transition(db, admin, order_no, body.action, body.note)
    audit(
        db,
        request,
        f"admin.commerce.manual.{body.action}",
        admin.id,
        detail=order_no,
    )
    db.commit()
    return ok(
        operations.manual_order_payload(
            row, db, include_admin=True, proof_urls=_proof_urls(db, row.proof_keys)
        )
    )


@router.post("/admin/commerce/manual-orders/gift")
def admin_manual_gift(
    body: ManualGiftInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    user = db.get(User, body.user_id)
    if user is None:
        raise ApiError(404, 40401, "用户不存在")
    try:
        row, created = operations.admin_gift(
            db,
            admin,
            user,
            body.sku,
            body.note,
            request_id=body.request_id,
            expected_version=body.expected_version,
        )
    except operations.GiftNotIssued as error:
        # Commit only the reservation and its refusal audit. Every other
        # exception, including an audit failure, must roll back as before.
        audit(db, request, error.action, user.id, detail=error.audit_detail)
        db.commit()
        raise
    if created:
        audit(db, request, "admin.commerce.manual.gift", user.id, detail=row.order_no)
    db.commit()
    return ok(operations.manual_order_payload(row, db, include_admin=True))


@router.get("/admin/commerce/manual-orders/gift/{request_id}")
def read_gift(
    request_id: UUID, user_id: int = Query(gt=0), db=Depends(get_db), admin=Depends(get_admin)
):
    denial = operations.gift_denial(db, admin.id, user_id, request_id)
    if denial is not None:
        return ok(denial)
    row = operations.gift_receipt(db, admin.id, user_id, request_id)
    return ok(
        {
            "request_id": str(request_id),
            "user_id": user_id,
            "order_no": row.order_no,
            "status": row.status,
            "sku": row.product_snapshot.get("sku"),
        }
    )
