"""客服工单：用户端与管理员端。"""

from fastapi import APIRouter, Depends, Request

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ok
from ..models import User
from ..schemas.support import (
    ShiftInput,
    TicketFollowUpInput,
    TicketInput,
    TicketRatingInput,
    TicketReplyInput,
    TicketUpdateInput,
)
from ..services import support
from ..services.messages import create_message

router = APIRouter(prefix="/api/v1", tags=["support"])


@router.post("/support/tickets")
def create_ticket(
    body: TicketInput, request: Request, user=Depends(get_current_user), db=Depends(get_db)
):
    row = support.create_ticket(
        db,
        user,
        body.category,
        body.subject,
        body.description,
        body.attachment_ids,
        body.attachment_keys,
        auto_dispatch=request.app.state.settings.support_auto_dispatch,
        before_commit=lambda row: audit(
            db, request, "support.ticket.create", user.id, detail=row.ticket_no
        ),
    )
    return ok(support.ticket_payload(db, row))


@router.get("/support/tickets")
def my_tickets(user=Depends(get_current_user), db=Depends(get_db)):
    return ok(support.list_user_tickets(db, user.id))


@router.get("/support/tickets/{ticket_no}")
def ticket_detail(ticket_no: str, user=Depends(get_current_user), db=Depends(get_db)):
    return ok(support.ticket_payload(db, support.get_ticket(db, ticket_no, user)))


@router.post("/support/tickets/{ticket_no}/rating")
def rate(
    ticket_no: str,
    body: TicketRatingInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = support.get_ticket(db, ticket_no, user)
    support.rate_ticket(
        db, row, user, body.rating, body.comment,
        before_commit=lambda _row: audit(
            db, request, "support.ticket.rate", user.id, detail=ticket_no
        ),
    )
    return ok(support.ticket_payload(db, row))


@router.post("/support/tickets/{ticket_no}/messages")
def reply(
    ticket_no: str,
    body: TicketReplyInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = support.get_ticket(db, ticket_no, user)
    support.add_message(
        db,
        row,
        user,
        body.body,
        attachment_ids=body.attachment_ids,
        attachment_keys=body.attachment_keys,
        before_commit=lambda _msg: audit(
            db, request, "support.ticket.reply", user.id, detail=ticket_no
        ),
    )
    return ok(support.ticket_payload(db, row))


# ---------------------------------------------------------------- 管理后台
@router.get("/admin/support/tickets")
def admin_tickets(
    status: str | None = None,
    assignee: str | None = None,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(support.list_admin_tickets(db, status, assignee=assignee, current_admin_id=admin.id))


@router.get("/admin/support/agents")
def admin_agents(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(support.list_agents(db))


@router.get("/admin/support/report")
def admin_report(
    days: int = 30,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(support.report(db, days=days))


@router.get("/admin/support/shifts/current")
def admin_current_shift(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(support.current_shift(db, admin))


@router.post("/admin/support/shifts/clock-in")
def admin_clock_in(
    body: ShiftInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(
        support.clock_in(
            db, admin, body.note,
            before_commit=lambda row: audit(
                db, request, "support.shift.clock_in", admin.id, detail=str(row["id"])
            ),
        )
    )


@router.post("/admin/support/shifts/clock-out")
def admin_clock_out(request: Request, db=Depends(get_db), admin=Depends(get_admin)):
    return ok(
        support.clock_out(
            db, admin,
            before_commit=lambda row: audit(
                db, request, "support.shift.clock_out", admin.id, detail=str(row["id"])
            ),
        )
    )


@router.get("/admin/support/tickets/{ticket_no}")
def admin_ticket(ticket_no: str, db=Depends(get_db), admin=Depends(get_admin)):
    return ok(support.ticket_payload(db, support.get_ticket(db, ticket_no), include_internal=True))


@router.post("/admin/support/tickets/{ticket_no}/messages")
def admin_reply(
    ticket_no: str,
    body: TicketReplyInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = support.get_ticket(db, ticket_no)
    support.add_message(
        db,
        row,
        admin,
        body.body,
        internal=body.internal,
        attachment_ids=body.attachment_ids,
        attachment_keys=body.attachment_keys,
        commit=False,
    )
    if not body.internal:
        owner = db.get(User, row.user_id)
        create_message(
            db,
            owner,
            "support",
            "客服回复了你的工单",
            body.body,
            link=f"/support/{row.ticket_no}",
            dedupe_key=None,
        )
    audit(db, request, "support.ticket.admin_reply", admin.id, detail=ticket_no)
    db.commit()
    return ok(support.ticket_payload(db, row, include_internal=True))


@router.post("/admin/support/tickets/{ticket_no}/follow-up")
def admin_follow_up(
    ticket_no: str,
    body: TicketFollowUpInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = support.follow_up_ticket(
        db, support.get_ticket(db, ticket_no), admin, body.status, body.note,
        before_commit=lambda _row: audit(
            db, request, "support.ticket.follow_up", admin.id,
            detail=f"{ticket_no}:{body.status}",
        ),
    )
    return ok(support.ticket_payload(db, row, include_internal=True))


@router.patch("/admin/support/tickets/{ticket_no}")
def admin_update(
    ticket_no: str,
    body: TicketUpdateInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = support.get_ticket(db, ticket_no)
    support.update_ticket(
        db,
        row,
        admin,
        status=body.status,
        priority=body.priority,
        assignee_id=body.assignee_id,
        before_commit=lambda _row: audit(
            db, request, "support.ticket.update", admin.id, detail=ticket_no
        ),
    )
    return ok(support.ticket_payload(db, row, include_internal=True))
