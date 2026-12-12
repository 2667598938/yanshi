"""定向公告发布、目标人群、站内消息送达与真实阅读统计。"""

from datetime import UTC, timedelta

from sqlalchemy import func, select

from ..database import begin_development_transaction
from ..errors import ApiError
from ..models import Message, Notice, User
from ..time import utcnow
from . import segments as segment_service
from .richtext import html_to_text, normalize_content, sanitize_html

STATUSES = {"draft", "published", "revoked"}
AUDIENCES = {"all", "user", "vip", "new_user", "segment"}
KINDS = {
    "system",
    "update",
    "maintenance",
    "urgent",
    "security",
    "marketing",
    "benefit",
    "support",
    "custom",
}
PLACEMENTS = {"top", "home", "message", "popup"}


def for_update(db, notice_id):
    # Protect the domain version, recipient fanout and audit as one transition.
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)
    row = db.scalar(select(Notice).where(Notice.id == notice_id).with_for_update())
    if row is None:
        raise ApiError(404, 40401, "公告不存在")
    return row


def _naive(value):
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def payload(row, *, admin=False):
    content_format = row.content_format or "plain"
    content = row.content
    if content_format == "html":
        content = sanitize_html(content)
    data = {
        "id": row.id,
        "title": row.title,
        "content": content,
        "content_text": html_to_text(content) if content_format == "html" else content,
        "content_format": content_format,
        "kind": row.kind,
        "priority": row.priority,
        "audience": row.audience,
        "audience_value": list(row.audience_value or []),
        "placements": list(row.placements or []),
        "image_key": row.image_key,
        "link": row.link,
        "button_label": row.button_label,
        "status": row.status,
        "starts_at": row.starts_at.isoformat() if row.starts_at else None,
        "ends_at": row.ends_at.isoformat() if row.ends_at else None,
        "pinned": bool(row.pinned),
        "force": bool(row.force),
        "version": row.version,
        "published_at": row.published_at.isoformat() if row.published_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
    if admin:
        data["created_by"] = row.created_by
    return data


def _int_values(values):
    result = set()
    for value in values or []:
        try:
            result.add(int(value))
        except (TypeError, ValueError):
            continue
    return result


def _active(row, at=None):
    at = at or utcnow()
    if row.status != "published":
        return False
    if row.starts_at and _naive(row.starts_at) > at:
        return False
    return not (row.ends_at and _naive(row.ends_at) <= at)


def _audience_ok(db, row, user):
    if user.status != "active":
        return False
    if row.audience == "vip":
        return bool(user.vip_permanent or (user.vip_until and user.vip_until > utcnow()))
    if row.audience == "new_user":
        return user.created_at >= utcnow() - timedelta(days=7)
    if row.audience == "user":
        return user.id in _int_values(row.audience_value)
    if row.audience == "segment":
        return segment_service.matches_codes_for_member(db, user, row.audience_value)
    return True


def active_notices(db, user, placement="message"):
    limit = 30
    at = utcnow()
    query = (
        select(Notice)
        .where(Notice.status == "published")
        .order_by(
            (Notice.audience != "all").desc(),
            Notice.pinned.desc(),
            Notice.priority.desc(),
            Notice.id.desc(),
        )
        .execution_options(yield_per=limit)
    )
    items = []
    rows = db.scalars(query)
    try:
        for row in rows:
            if placement not in {"all", "message"} and placement not in (row.placements or []):
                continue
            if not _active(row, at) or not _audience_ok(db, row, user):
                continue
            items.append(payload(row))
            if len(items) == limit:
                break
    finally:
        rows.close()
    if not items:
        return items

    latest_message_ids = (
        select(func.max(Message.id))
        .where(Message.user_id == user.id, Message.notice_id.in_([item["id"] for item in items]))
        .group_by(Message.notice_id)
    )
    messages = {
        message.notice_id: message
        for message in db.scalars(select(Message).where(Message.id.in_(latest_message_ids)))
    }
    for item in items:
        message = messages.get(item["id"])
        item["message_id"] = message.id if message else None
        item["is_read"] = bool(message.is_read) if message else False
    return items


def _target_users(db, row):
    query = select(User).where(User.status == "active", User.role == "member")
    if row.audience == "vip":
        query = query.where(
            (User.vip_permanent.is_(True))
            | (User.vip_until.is_not(None) & (User.vip_until > utcnow()))
        )
    elif row.audience == "new_user":
        query = query.where(User.created_at >= utcnow() - timedelta(days=7))
    elif row.audience == "user":
        ids = list(_int_values(row.audience_value))
        if not ids:
            return []
        query = query.where(User.id.in_(ids))
    elif row.audience == "segment":
        ids = segment_service.resolve_codes(db, row.audience_value)
        if not ids:
            return []
        query = query.where(User.id.in_(ids))
    return db.scalars(query.order_by(User.id).limit(10000)).all()


def create(db, body, actor_id):
    values = body.model_dump()
    values["content"] = normalize_content(values["content"], values["content_format"])
    if not values["content"]:
        raise ApiError(400, 40001, "公告正文不能为空")
    if values["kind"] not in KINDS:
        raise ApiError(400, 40001, "公告类型无效")
    if values["audience"] not in AUDIENCES:
        raise ApiError(400, 40001, "目标人群无效")
    if values["audience"] == "user" and not values["audience_value"]:
        raise ApiError(400, 40002, "指定用户公告必须选择用户")
    if values["audience"] == "segment" and not values["audience_value"]:
        raise ApiError(400, 40002, "分群公告必须选择至少一个分群")
    starts_at = _naive(values.get("starts_at"))
    ends_at = _naive(values.get("ends_at"))
    if starts_at and ends_at and ends_at <= starts_at:
        raise ApiError(400, 40003, "结束时间必须晚于开始时间")
    values["starts_at"] = starts_at
    values["ends_at"] = ends_at
    values["audience_value"] = list(values["audience_value"] or [])
    values["placements"] = list(values["placements"] or [])
    row = Notice(**values, status="draft", created_by=actor_id)
    db.add(row)
    db.flush()
    return payload(row, admin=True)


def patch(db, row, body):
    values = body.model_dump(exclude_none=True, exclude={"status"})
    content_format = values.get("content_format", row.content_format or "plain")
    if "content" in values or "content_format" in values:
        content = normalize_content(values.get("content", row.content), content_format)
        if not content:
            raise ApiError(400, 40001, "公告正文不能为空")
        values["content"] = content
    if "audience" in values and values["audience"] not in AUDIENCES:
        raise ApiError(400, 40001, "目标人群无效")
    target_audience = values.get("audience", row.audience)
    target_ids = values.get("audience_value", row.audience_value or [])
    if target_audience == "user" and not target_ids:
        raise ApiError(400, 40002, "指定用户公告必须选择用户")
    if target_audience == "segment" and not target_ids:
        raise ApiError(400, 40002, "分群公告必须选择至少一个分群")
    if "starts_at" in values:
        values["starts_at"] = _naive(values["starts_at"])
    if "ends_at" in values:
        values["ends_at"] = _naive(values["ends_at"])
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    row.updated_at = utcnow()
    db.flush()
    return payload(row, admin=True)


def publish(db, row):
    if row.status == "revoked":
        raise ApiError(409, 40901, "已撤回公告不能直接发布")
    if row.ends_at and _naive(row.ends_at) <= utcnow():
        raise ApiError(409, 40902, "公告结束时间已过期")
    row.status = "published"
    row.published_at = utcnow()
    row.version += 1
    row.updated_at = utcnow()
    sent = 0
    if not row.starts_at or _naive(row.starts_at) <= utcnow():
        dedupe = f"notice:{row.id}:{row.version}"
        for user in _target_users(db, row):
            exists = db.scalar(
                select(Message.id).where(Message.user_id == user.id, Message.dedupe_key == dedupe)
            )
            if exists:
                continue
            db.add(
                Message(
                    user_id=user.id,
                    notice_id=row.id,
                    kind="notice",
                    title=row.title[:80],
                    content=(
                        html_to_text(row.content)
                        if (row.content_format or "plain") == "html"
                        else row.content
                    )[:500],
                    link=row.link or "/messages",
                    dedupe_key=dedupe,
                )
            )
            sent += 1
    db.flush()
    return payload(row, admin=True), sent


def revoke(db, row):
    row.status = "revoked"
    row.version += 1
    row.updated_at = utcnow()
    db.flush()
    return payload(row, admin=True)


def admin_list(db):
    rows = db.scalars(select(Notice).order_by(Notice.id.desc()).limit(100)).all()
    return [payload(row, admin=True) for row in rows]


def stats(db, row):
    delivered = int(
        db.scalar(select(func.count(Message.id)).where(Message.notice_id == row.id)) or 0
    )
    read = int(
        db.scalar(
            select(func.count(Message.id)).where(
                Message.notice_id == row.id, Message.is_read.is_(True)
            )
        )
        or 0
    )
    targets = len(_target_users(db, row))
    return {
        "notice_id": row.id,
        "target_users": targets,
        "delivered_users": delivered,
        "read_users": read,
        "read_rate": round(read / delivered * 100, 2) if delivered else 0,
    }
