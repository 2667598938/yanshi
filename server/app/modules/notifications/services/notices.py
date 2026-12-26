"""定向公告发布、目标人群、站内消息送达与真实阅读统计。"""

from datetime import UTC, timedelta
from itertools import batched

from sqlalchemy import func, insert, literal, select

from app.database import begin_development_transaction
from app.errors import ApiError
from app.infra.services.richtext import html_to_text, normalize_content, sanitize_html
from app.models import Message, Notice, User
from app.modules.operations.services import segments as segment_service
from app.serializers import iso
from app.time import utcnow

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


def _naive(value):
    if value is None:
        return None
    if value.tzinfo is not None:
        try:
            return value.astimezone(UTC).replace(tzinfo=None)
        except OverflowError as exc:
            raise ApiError(400, 40003, "时间超出有效范围") from exc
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
        "audience_value": list(row.audience_value or []) if admin else [],
        "placements": list(row.placements or []),
        "image_key": row.image_key,
        "link": row.link,
        "button_label": row.button_label,
        "status": row.status,
        "starts_at": iso(row.starts_at),
        "ends_at": iso(row.ends_at),
        "pinned": bool(row.pinned),
        "force": bool(row.force),
        "version": row.version,
        "published_at": iso(row.published_at),
        "created_at": iso(row.created_at),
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


def _audience_ok(row, user, segment_codes):
    if user.status != "active":
        return False
    if row.audience == "vip":
        return bool(user.vip_permanent or (user.vip_until and user.vip_until > utcnow()))
    if row.audience == "new_user":
        return user.created_at >= utcnow() - timedelta(days=7)
    if row.audience == "user":
        return user.id in _int_values(row.audience_value)
    if row.audience == "segment":
        return any(
            isinstance(value, str) and value.strip().lower() in segment_codes
            for value in row.audience_value or []
        )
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
    segment_codes = None
    try:
        for row in rows:
            if placement not in {"all", "message"} and placement not in (row.placements or []):
                continue
            if not _active(row, at):
                continue
            if row.audience == "segment" and segment_codes is None:
                segment_codes = segment_service.matching_codes(db, user)
            if not _audience_ok(row, user, segment_codes):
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


def _target_queries(db, row):
    """Disjoint recipient sets, shared by delivery and live target counts."""
    query = select(User.id).where(User.status == "active", User.role == "member")
    if row.audience == "vip":
        query = query.where(
            (User.vip_permanent.is_(True))
            | (User.vip_until.is_not(None) & (User.vip_until > utcnow()))
        )
    elif row.audience == "new_user":
        query = query.where(User.created_at >= utcnow() - timedelta(days=7))
    elif row.audience in {"user", "segment"}:
        ids = (
            _int_values(row.audience_value)
            if row.audience == "user"
            else segment_service.resolve_codes(db, row.audience_value, member_limit=None)
        )
        # Keep explicit lists below the database parameter limit.
        for batch in batched(sorted(ids), 500):
            yield query.where(User.id.in_(batch))
        return
    yield query


def _locked_notice(db, notice_id):
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)
    row = db.scalar(
        select(Notice)
        .where(Notice.id == notice_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise ApiError(404, 40401, "公告不存在")
    return row


def _validate_window(start, end):
    if start and end and end <= start:
        raise ApiError(400, 40003, "结束时间必须晚于开始时间")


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
    _validate_window(starts_at, ends_at)
    values["starts_at"] = starts_at
    values["ends_at"] = ends_at
    values["audience_value"] = list(values["audience_value"] or [])
    values["placements"] = list(values["placements"] or [])
    row = Notice(**values, status="draft", created_by=actor_id)
    db.add(row)
    db.flush()
    return payload(row, admin=True)


def patch(db, notice_id, body):
    row = _locked_notice(db, notice_id)
    if row.status == "published":
        raise ApiError(409, 40901, "已发布公告请先撤回再编辑")
    values = body.model_dump(exclude_none=True, exclude={"status"})
    for key in ("starts_at", "ends_at"):
        if key in body.model_fields_set:
            values[key] = _naive(getattr(body, key))
    _validate_window(values.get("starts_at", row.starts_at), values.get("ends_at", row.ends_at))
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
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    row.updated_at = utcnow()
    db.flush()
    return payload(row, admin=True)


def publish(db, notice_id):
    row = _locked_notice(db, notice_id)
    if row.status == "published":
        raise ApiError(409, 40901, "公告已发布，请刷新后查看投递情况")
    _validate_window(row.starts_at, row.ends_at)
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
        content = html_to_text(row.content) if row.content_format == "html" else row.content
        for targets in _target_queries(db, row):
            # Keep the unique (recipient, version) guard, including for historical rows.
            exists = (
                select(Message.id)
                .where(Message.user_id == User.id, Message.dedupe_key == dedupe)
                .exists()
            )
            recipients = targets.where(~exists).add_columns(
                literal(row.id),
                literal("notice"),
                literal(row.title[:80]),
                literal(content[:500]),
                literal(row.link or "/messages"),
                literal(dedupe),
            )
            stmt = insert(Message.__table__).from_select(
                ["user_id", "notice_id", "kind", "title", "content", "link", "dedupe_key"],
                recipients,
            )
            db.execute(stmt)
        # PostgreSQL can return -1 from INSERT ... SELECT. Count this version in the transaction.
        sent = db.scalar(
            select(func.count(Message.id)).where(
                Message.notice_id == row.id, Message.dedupe_key == dedupe
            )
        )
    db.flush()
    return payload(row, admin=True), sent


def revoke(db, notice_id):
    row = _locked_notice(db, notice_id)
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
    targets = sum(
        db.scalar(select(func.count()).select_from(query.subquery()))
        for query in _target_queries(db, row)
    )
    return {
        "notice_id": row.id,
        "target_users": targets,
        "delivered_users": delivered,
        "read_users": read,
        "read_rate": round(read / delivered * 100, 2) if delivered else 0,
    }
