"""营销活动、领取、优惠券与后台运营接口。"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.deps import audit, get_admin, get_current_user, get_db
from app.errors import ApiError, ok
from app.models import MarketingCampaign, MarketingClaim, MarketingCoupon
from app.modules.operations.schemas.marketing import (
    CampaignInput,
    CampaignPatch,
    ClaimInput,
    ClaimReviewInput,
    EventInput,
)
from app.modules.commerce.services import coupon
from app.modules.operations.services import marketing

router = APIRouter(prefix="/api/v1", tags=["marketing"])


# ---------------------------------------------------------------- 用户端
@router.get("/marketing/campaigns")
def campaigns(
    placement: str = Query(default="activity", pattern="^(activity|home|vip|me|all)$"),
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    items = marketing.list_user_campaigns(db, user, placement)
    db.commit()
    return ok(items)


@router.post("/marketing/campaigns/{campaign_id}/claim")
def claim(
    campaign_id: int,
    body: ClaimInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = marketing.claim_campaign(db, user, campaign_id, body.idempotency_key)
    audit(db, request, "marketing.claim", user.id, detail=str(campaign_id))
    return ok(row)


@router.post("/marketing/campaigns/{campaign_id}/event")
def track_event(
    campaign_id: int,
    body: EventInput,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    return ok(marketing.record_event(db, user, campaign_id, body.kind, body.event_key))


@router.get("/marketing/claims")
def claims(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(marketing.list_claims(db, user))


@router.get("/marketing/coupons")
def coupons(user=Depends(get_current_user), db=Depends(get_db)):
    coupon.release_expired(db)
    db.commit()
    return ok(marketing.list_coupons(db, user))


@router.post("/marketing/coupons/{code}/redeem")
def redeem(
    code: str,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = marketing.redeem_coupon(db, user, code)
    audit(db, request, "marketing.coupon.redeem", user.id, detail=str(row["id"]))
    return ok(row)


# ---------------------------------------------------------------- 后台
@router.get("/admin/marketing/campaigns")
def admin_campaigns(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(marketing.admin_list_campaigns(db))


@router.post("/admin/marketing/campaigns")
def admin_create_campaign(
    body: CampaignInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = marketing.create_campaign(db, body, admin.id)
    audit(db, request, "admin.marketing.create", admin.id, detail=row["code"])
    return ok(row)


@router.patch("/admin/marketing/campaigns/{campaign_id}")
def admin_patch_campaign(
    campaign_id: int,
    body: CampaignPatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(MarketingCampaign, campaign_id)
    if not row:
        raise ApiError(404, 40401, "活动不存在")
    sent = 0
    if body.status:
        marketing.set_status(db, row, body.status)
        if body.status == "published":
            sent = marketing.notify_campaign(db, row)
    data = marketing.patch_campaign(db, row, body, admin.id)
    audit(db, request, "admin.marketing.update", admin.id, detail=str(campaign_id))
    return ok({**data, "notified_users": sent})


@router.post("/admin/marketing/campaigns/{campaign_id}/status")
def admin_campaign_status(
    campaign_id: int,
    body: CampaignPatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    if not body.status:
        raise ApiError(400, 40001, "缺少目标状态")
    row = db.get(MarketingCampaign, campaign_id)
    if not row:
        raise ApiError(404, 40401, "活动不存在")
    data = marketing.set_status(db, row, body.status)
    sent = marketing.notify_campaign(db, row) if body.status == "published" else 0
    audit(
        db,
        request,
        "admin.marketing.status",
        admin.id,
        detail=f"{campaign_id}:{body.status}:notified={sent}",
    )
    return ok({**data, "notified_users": sent})


@router.get("/admin/marketing/claims")
def admin_claims(
    status: str = Query(default=""),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(marketing.admin_list_claims(db, status))


@router.post("/admin/marketing/claims/{claim_no}/review")
def admin_review_claim(
    claim_no: str,
    body: ClaimReviewInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    claim = db.scalar(select(MarketingClaim).where(MarketingClaim.claim_no == claim_no))
    if not claim:
        raise ApiError(404, 40401, "领取记录不存在")
    row = marketing.review_claim(db, claim, body.decision, body.note, admin.id)
    audit(
        db, request, "admin.marketing.claim_review", admin.id, detail=f"{claim_no}:{body.decision}"
    )
    return ok(row)


@router.get("/admin/marketing/campaigns/{campaign_id}/stats")
def admin_stats(campaign_id: int, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(MarketingCampaign, campaign_id)
    if not row:
        raise ApiError(404, 40401, "活动不存在")
    return ok(marketing.admin_stats(db, row))


@router.get("/admin/marketing/coupons")
def admin_coupons(db=Depends(get_db), admin=Depends(get_admin)):
    coupon.release_expired(db)
    db.commit()
    rows = db.scalars(select(MarketingCoupon).order_by(MarketingCoupon.id.desc()).limit(200)).all()
    return ok([dict(marketing.coupon_payload(row), user_id=row.user_id) for row in rows])


@router.post("/admin/marketing/coupons/{coupon_id}/revoke")
def admin_revoke_coupon(
    coupon_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(MarketingCoupon, coupon_id)
    if not row:
        raise ApiError(404, 40401, "优惠券不存在")
    if row.status == "used":
        raise ApiError(409, 40901, "已使用的优惠券不能撤销")
    row.status = "revoked"
    db.commit()
    audit(db, request, "admin.marketing.coupon.revoke", admin.id, detail=str(coupon_id))
    return ok(marketing.coupon_payload(row))
