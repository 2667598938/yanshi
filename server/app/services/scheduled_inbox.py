"""One inbox delivery per publication, shared by immediate and scheduled releases."""

from datetime import UTC

from sqlalchemy import or_, select

from ..database import begin_development_transaction
from ..errors import ApiError
from ..models import Audit, MarketingCampaign, Message, Notice
from ..time import utcnow
from .richtext import html_to_text


def locked(db, model, row_id):
    begin_development_transaction(db)
    return db.get(model, row_id, with_for_update=True, populate_existing=True)


def configure(values, row=None, body=None):
    if row is not None:
        expected = values.pop("expected_version", None)
        if expected is not None and row.version != expected:
            raise ApiError(409, 40901, "内容已更新，请刷新核对后再编辑")
        for key in ("starts_at", "ends_at"):
            if key in body.model_fields_set:
                stamp = getattr(body, key)
                values[key] = (
                    stamp.astimezone(UTC).replace(tzinfo=None) if stamp and stamp.tzinfo else stamp
                )
        start = values.get("starts_at", row.starts_at)
        end = values.get("ends_at", row.ends_at)
        if start and end and start >= end:
            raise ApiError(400, 40003, "结束时间必须晚于开始时间")
    if "send_inbox" in values:
        send = values.pop("send_inbox")
        if row is None or row.inbox_state in {"off", "pending"}:
            values["inbox_state"] = "pending" if send else "off"


def dispatch(db, row, now):
    if (
        row.status != "published"
        or row.inbox_state != "pending"
        or (row.starts_at and row.starts_at > now)
        or (row.ends_at and row.ends_at <= now)
    ):
        return 0
    if isinstance(row, Notice):
        from .notices import _target_users

        users = _target_users(db, row)
        kind = "notice"
        content = html_to_text(row.content) if row.content_format == "html" else row.content
        link = row.link or "/messages"
    else:
        from .marketing import _audience_users

        users = _audience_users(db, row)
        kind = "campaign"
        content = row.subtitle or row.description or "新的运营活动已上线"
        link = f"/activities?campaign={row.id}"
    key = f"{kind}:{row.id}:{row.version}"
    for user in users:
        db.add(
            Message(
                user_id=user.id,
                notice_id=row.id if kind == "notice" else None,
                kind=kind,
                title=row.title[:80],
                content=content[:500],
                link=link,
                dedupe_key=key,
            )
        )
    row.inbox_state = "sent"
    db.add(Audit(action="operations.inbox", detail=f"{key}:count={len(users)}"))
    return len(users)


def deliver_due(sessions):
    """Only committed messages advance state. A competing worker skips locked rows."""
    sent = 0
    for model in (Notice, MarketingCampaign):
        with sessions() as db:
            begin_development_transaction(db)
            now = utcnow()
            rows = db.scalars(
                select(model)
                .where(
                    model.status == "published",
                    model.inbox_state == "pending",
                    or_(model.starts_at.is_(None), model.starts_at <= now),
                    or_(model.ends_at.is_(None), model.ends_at > now),
                )
                .order_by(model.id)
                .limit(20)
                .with_for_update(skip_locked=True)
            ).all()
            for row in rows:
                sent += dispatch(db, row, now)
            db.commit()
    return sent
