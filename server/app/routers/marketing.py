"""营销活动、领取、优惠券与后台运营接口。"""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import MarketingCampaign, MarketingClaim, MarketingCoupon
from ..schemas.marketing import (
    CampaignInput,
    CampaignPatch,
    ClaimInput,
    ClaimReviewInput,
    EventInput,
)
from ..services import coupon, marketing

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
    return ok(
        marketing.claim_campaign(
            db, user, campaign_id, body.idempotency_key,
            before_commit=lambda _row: audit(
                db, request, "marketing.claim", user.id, detail=str(campaign_id)
            ),
        )
    )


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
    return ok(
        marketing.redeem_coupon(
            db, user, code,
            before_commit=lambda row: audit(
                db, request, "marketing.coupon.redeem", user.id, detail=str(row["id"])
            ),
        )
    )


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
    return ok(
        marketing.create_campaign(
            db, body, admin.id,
            before_commit=lambda row: audit(
                db, request, "admin.marketing.create", admin.id, detail=row["code"]
            ),
        )
    )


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
    try:
        if body.status:
            marketing.set_status(db, row, body.status, commit=False)
            if body.status == "published":
                sent = marketing.notify_campaign(db, row, commit=False)
        data = marketing.patch_campaign(
            db, row, body, admin.id,
            before_commit=lambda _data: audit(
                db, request, "admin.marketing.update", admin.id, detail=str(campaign_id)
            ),
        )
    except Exception:
        db.rollback()
        raise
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
    try:
        data = marketing.set_status(db, row, body.status, commit=False)
        sent = (
            marketing.notify_campaign(db, row, commit=False)
            if body.status == "published"
            else 0
        )
        audit(
            db,
            request,
            "admin.marketing.status",
            admin.id,
            detail=f"{campaign_id}:{body.status}:notified={sent}",
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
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
    return ok(
        marketing.review_claim(
            db, claim, body.decision, body.note, admin.id,
            before_commit=lambda _row: audit(
                db, request, "admin.marketing.claim_review", admin.id,
                detail=f"{claim_no}:{body.decision}",
            ),
        )
    )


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
    return ok([marketing.coupon_payload(row) for row in rows])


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
    audit(db, request, "admin.marketing.coupon.revoke", admin.id, detail=str(coupon_id))
    db.commit()
    return ok(marketing.coupon_payload(row))
