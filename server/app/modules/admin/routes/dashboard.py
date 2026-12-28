from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import and_, func, or_, select

from app.deps import get_admin, get_db
from app.errors import ok
from app.models import (
    AIConversation,
    AIUsageDaily,
    Attachment,
    HelpArticle,
    HelpFeedback,
    LearningOperation,
    LearningRecord,
    MarketingCampaign,
    MarketingClaim,
    Notice,
    Room,
    RoomMember,
    RoomMessage,
    RoomPresence,
    SupportTicket,
    User,
)
from app.models.operations import CommerceManualLedger, CommerceManualOrder
from app.modules.operations.services.site_config import config_get
from app.modules.operations.services import features as feature_service
from app.modules.rooms.services import room as room_service
from app.modules.rooms.services.group import shared_user_ids
from app.modules.rooms.services.presence import WINDOW
from app.modules.support.services.support import OPEN_STATUSES
from app.serializers import iso
from app.time import utcnow

router = APIRouter()


# ---------------------------------------------------------------- 概览大盘
@router.get("/overview")
def overview(request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    users = db.scalars(select(User).where(User.status != "deleted")).all()
    # Memberships are occupied seats, so one person in two rooms counts twice.
    room_member_count = (
        db.scalar(
            select(func.count())
            .select_from(RoomMember)
            .join(Room, Room.id == RoomMember.room_id)
            .where(
                Room.dissolved_at.is_(None),
                or_(
                    RoomMember.sharing_confirmed.is_(True),
                    Room.owner_id == RoomMember.user_id,
                ),
            )
        )
        or 0
    )
    # Online accounts are distinct, restricted to current memberships and visible data.
    online_count = (
        db.scalar(
            select(func.count(func.distinct(RoomPresence.user_id)))
            .select_from(RoomPresence)
            .join(Room, Room.id == RoomPresence.room_id)
            .join(
                RoomMember,
                and_(
                    RoomMember.room_id == RoomPresence.room_id,
                    RoomMember.user_id == RoomPresence.user_id,
                ),
            )
            .join(User, User.id == RoomPresence.user_id)
            .where(
                Room.dissolved_at.is_(None),
                User.status == "active",
                RoomPresence.status != "offline",
                RoomPresence.last_heartbeat_at >= utcnow() - timedelta(seconds=WINDOW),
                or_(
                    User.id == admin.id,
                    and_(
                        User.is_private_mode.is_(False),
                        User.id.in_(shared_user_ids(admin.id)),
                    ),
                ),
            )
        )
        or 0
    )

    today_str, _ = room_service._cn_bounds()
    record_count = db.scalar(select(func.count()).select_from(LearningRecord))
    operation_count = db.scalar(select(func.count()).select_from(LearningOperation))
    conversation_count = db.scalar(select(func.count()).select_from(AIConversation))
    message_count = db.scalar(
        select(func.count()).select_from(RoomMessage).where(RoomMessage.deleted_at.is_(None))
    )
    attachment_bytes = db.scalar(
        select(func.coalesce(func.sum(Attachment.size_bytes), 0)).where(
            Attachment.deleted_at.is_(None)
        )
    )

    now = utcnow()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now - timedelta(days=30)
    new_today = sum(1 for u in users if u.created_at and u.created_at >= day_start)
    dau = sum(1 for u in users if u.last_seen_at and u.last_seen_at >= now - timedelta(days=1))
    mau = sum(1 for u in users if u.last_seen_at and u.last_seen_at >= month_start)
    vip_active = sum(1 for u in users if feature_service.is_vip(u))
    vip_expiring = sum(
        1
        for u in users
        if u.vip_until and now <= u.vip_until <= now + timedelta(days=7) and not u.vip_permanent
    )
    vip_expired = sum(1 for u in users if u.vip_until and u.vip_until < now and not u.vip_permanent)
    manual_total = db.scalar(select(func.count(CommerceManualOrder.id))) or 0
    manual_awaiting = (
        db.scalar(
            select(func.count(CommerceManualOrder.id)).where(
                CommerceManualOrder.status.in_(
                    ["awaiting_contact", "awaiting_payment", "awaiting_review"]
                )
            )
        )
        or 0
    )
    support_open = (
        db.scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.status.notin_(["resolved", "closed"])
            )
        )
        or 0
    )
    ai_requests = (
        db.scalar(
            select(func.coalesce(func.sum(AIUsageDaily.requests), 0)).where(
                AIUsageDaily.day == today_str
            )
        )
        or 0
    )
    ai_tokens = (
        db.scalar(
            select(
                func.coalesce(
                    func.sum(AIUsageDaily.prompt_tokens + AIUsageDaily.completion_tokens), 0
                )
            ).where(AIUsageDaily.day == today_str)
        )
        or 0
    )

    return ok(
        {
            "member_count": len(users),
            "vip_count": vip_active,
            "new_today": new_today,
            "dau": dau,
            "mau": mau,
            "vip_expiring": vip_expiring,
            "vip_expired": vip_expired,
            "manual_orders": int(manual_total),
            "manual_awaiting": int(manual_awaiting),
            "support_open": int(support_open),
            "ai_requests_today": int(ai_requests),
            "ai_tokens_today": int(ai_tokens),
            "room_member_count": room_member_count,
            "online_count": online_count,
            "today": today_str,
            "record_count": record_count,
            "operation_count": operation_count,
            "conversation_count": conversation_count,
            "message_count": message_count,
            "attachment_bytes": attachment_bytes or 0,
            "registration_open": not request.app.state.settings.auth_password_only
            and config_get(db, "registration_open", False),
            "site_name": config_get(db, "site_name", "研时"),
            "exam_date": config_get(db, "exam_date", "2027-12-25"),
            "exam_year": config_get(db, "exam_year", 2028),
        }
    )


# ---------------------------------------------------------------- 运营驾驶舱
@router.get("/cockpit")
def cockpit(db=Depends(get_db), admin=Depends(get_admin)):
    now = utcnow()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = now - timedelta(days=30)

    manual_status = dict(
        db.execute(
            select(CommerceManualOrder.status, func.count(CommerceManualOrder.id)).group_by(
                CommerceManualOrder.status
            )
        ).all()
    )
    oldest = db.scalar(
        select(func.min(CommerceManualOrder.created_at)).where(
            CommerceManualOrder.status.in_(
                ["awaiting_contact", "awaiting_payment", "awaiting_review"]
            )
        )
    )
    support_status = dict(
        db.execute(
            select(SupportTicket.status, func.count(SupportTicket.id)).group_by(
                SupportTicket.status
            )
        ).all()
    )
    support_unassigned = (
        db.scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.assignee_id.is_(None),
                SupportTicket.status.notin_(["resolved", "closed"]),
            )
        )
        or 0
    )
    support_rating_avg = db.scalar(
        select(func.avg(SupportTicket.rating)).where(SupportTicket.rating.is_not(None))
    )
    support_rating_count = (
        db.scalar(select(func.count(SupportTicket.id)).where(SupportTicket.rating.is_not(None)))
        or 0
    )
    support_rows = db.scalars(select(SupportTicket).limit(5000)).all()
    support_first_response_minutes = [
        max(0, int((row.first_response_at - row.created_at).total_seconds() // 60))
        for row in support_rows
        if row.first_response_at is not None
    ]
    support_resolution_minutes = [
        max(0, int((row.closed_at - row.created_at).total_seconds() // 60))
        for row in support_rows
        if row.closed_at is not None
    ]
    support_unresponded = sum(
        1 for row in support_rows if row.status in OPEN_STATUSES and row.first_response_at is None
    )
    support_low_ratings = (
        db.scalar(
            select(func.count(SupportTicket.id))
            .where(SupportTicket.rating.is_not(None))
            .where(SupportTicket.rating <= 3)
        )
        or 0
    )
    campaign_status = dict(
        db.execute(
            select(MarketingCampaign.status, func.count(MarketingCampaign.id)).group_by(
                MarketingCampaign.status
            )
        ).all()
    )
    pending_claims = (
        db.scalar(select(func.count(MarketingClaim.id)).where(MarketingClaim.status == "pending"))
        or 0
    )
    notices_draft = db.scalar(select(func.count(Notice.id)).where(Notice.status == "draft")) or 0
    notices_published = (
        db.scalar(select(func.count(Notice.id)).where(Notice.status == "published")) or 0
    )
    help_articles = db.scalar(select(func.count(HelpArticle.id))) or 0
    help_draft = (
        db.scalar(select(func.count(HelpArticle.id)).where(HelpArticle.status == "draft")) or 0
    )
    help_feedback_open = (
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.status == "open")) or 0
    )
    manual_received_today = (
        db.scalar(
            select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
                CommerceManualLedger.account == "cash",
                CommerceManualLedger.direction == "credit",
                CommerceManualLedger.created_at >= today,
            )
        )
        or 0
    )
    manual_received_month = (
        db.scalar(
            select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
                CommerceManualLedger.account == "cash",
                CommerceManualLedger.direction == "credit",
                CommerceManualLedger.created_at >= month,
            )
        )
        or 0
    )
    manual_refund_month = (
        db.scalar(
            select(func.coalesce(func.sum(CommerceManualLedger.amount_cents), 0)).where(
                CommerceManualLedger.account == "cash",
                CommerceManualLedger.direction == "debit",
                CommerceManualLedger.created_at >= month,
            )
        )
        or 0
    )

    activity = []
    for row in db.scalars(
        select(CommerceManualOrder).order_by(CommerceManualOrder.created_at.desc()).limit(5)
    ).all():
        activity.append(
            {
                "kind": "manual_order",
                "title": f"人工订单 {row.order_no}",
                "detail": row.status,
                "at": iso(row.created_at),
                "link": f"/admin/manual-orders/{row.order_no}",
            }
        )
    for row in db.scalars(
        select(SupportTicket).order_by(SupportTicket.created_at.desc()).limit(5)
    ).all():
        activity.append(
            {
                "kind": "support",
                "title": f"客服工单 {row.ticket_no}",
                "detail": row.subject,
                "at": iso(row.created_at),
                "link": "/admin/support",
            }
        )
    for row in db.scalars(
        select(MarketingClaim).order_by(MarketingClaim.created_at.desc()).limit(5)
    ).all():
        activity.append(
            {
                "kind": "marketing",
                "title": f"活动领取 {row.claim_no}",
                "detail": row.status,
                "at": iso(row.created_at),
                "link": "/admin/marketing",
            }
        )
    for row in db.scalars(
        select(Notice)
        .where(Notice.published_at.is_not(None))
        .order_by(Notice.published_at.desc())
        .limit(5)
    ).all():
        activity.append(
            {
                "kind": "notice",
                "title": f"公告 {row.title}",
                "detail": row.status,
                "at": iso(row.published_at),
                "link": "/admin/notices",
            }
        )
    activity.sort(key=lambda x: x["at"] or "", reverse=True)

    return ok(
        {
            "queues": {
                "manual": {
                    "awaiting_contact": int(manual_status.get("awaiting_contact", 0)),
                    "awaiting_payment": int(manual_status.get("awaiting_payment", 0)),
                    "awaiting_review": int(manual_status.get("awaiting_review", 0)),
                    "oldest_minutes": int((now - oldest).total_seconds() // 60) if oldest else 0,
                },
                "support": {
                    "open": int(support_status.get("open", 0)),
                    "processing": int(support_status.get("processing", 0)),
                    "waiting_user": int(support_status.get("waiting_user", 0)),
                    "unassigned": int(support_unassigned),
                    "rating_avg": round(float(support_rating_avg), 2)
                    if support_rating_avg is not None
                    else None,
                    "rating_count": int(support_rating_count),
                    "low_ratings": int(support_low_ratings),
                    "first_response_avg_minutes": round(
                        sum(support_first_response_minutes) / len(support_first_response_minutes), 1
                    )
                    if support_first_response_minutes
                    else None,
                    "resolution_avg_minutes": round(
                        sum(support_resolution_minutes) / len(support_resolution_minutes), 1
                    )
                    if support_resolution_minutes
                    else None,
                    "unresponded": int(support_unresponded),
                },
                "marketing": {
                    "active_campaigns": int(campaign_status.get("published", 0)),
                    "pending_claims": int(pending_claims),
                },
                "notices": {
                    "draft": int(notices_draft),
                    "published": int(notices_published),
                },
                "help": {
                    "articles": int(help_articles),
                    "draft": int(help_draft),
                    "feedback_open": int(help_feedback_open),
                },
            },
            "commerce": {
                "manual_received_today_cents": int(manual_received_today),
                "manual_received_30d_cents": int(manual_received_month),
                "manual_refund_30d_cents": int(manual_refund_month),
            },
            "activity": activity[:12],
        }
    )
