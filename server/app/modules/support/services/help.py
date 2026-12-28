"""帮助中心服务：分类、文章、版本、检索、阅读量与反馈处置。"""

import csv
import io
import re

from sqlalchemy import case, column, func, inspect, or_, select, table
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from app.database import begin_development_transaction
from app.errors import ApiError
from app.infra.services.richtext import normalize_content, sanitize_html
from app.models import (
    Attachment,
    HelpArticle,
    HelpArticleRevision,
    HelpCategory,
    HelpFeedback,
    HelpFeedbackEvent,
    User,
)
from app.time import utcnow

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
FORMATS = {"plain", "markdown", "html"}


def _fts_query(keyword):
    """把用户输入收成安全的短语查询；少于 3 字交给 LIKE 兜底。"""
    tokens = [token for token in re.split(r"\s+", keyword.strip()) if token]
    if not tokens or any(len(token) < 3 for token in tokens):
        return None
    return " ".join('"' + token.replace('"', '""') + '"' for token in tokens)


def _fts_select(db, name, id_column, keyword):
    """仅在 SQLite 且存在索引时用 MATCH，保留完整命中集供外层筛选、排序。"""
    match = _fts_query(keyword)
    if match is None or db.get_bind().dialect.name != "sqlite":
        return None
    if not inspect(db.connection()).has_table(name):
        return None
    source = table(name, column(id_column))
    return select(source.c[id_column]).where(column(name).match(match))


def _fts_ids(db, table, id_column, keyword, limit=300):
    """供定量检查索引使用，业务分页不在此截断。"""
    query = _fts_select(db, table, id_column, keyword)
    return None if query is None else list(db.scalars(query.limit(limit)))


def _write_query(db, query, model):
    if (
        db.get_bind().dialect.name == "sqlite"
        and not db.connection().connection.driver_connection.in_transaction
    ):
        begin_development_transaction(db)
    return query.with_for_update(of=model).execution_options(populate_existing=True)


def for_update(db, model, row_id):
    return db.scalar(_write_query(db, select(model).where(model.id == row_id), model))


def _flush_slug(db):
    """并发校验之后仍以唯一约束为准。"""
    try:
        db.flush()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        for kind, name in (("category", "分类"), ("article", "文章")):
            table_name = "help_categories" if kind == "category" else "help_articles"
            if (
                constraint == f"uq_help_{kind}_slug"
                or str(exc.orig) == f"UNIQUE constraint failed: {table_name}.slug"
            ):
                db.rollback()
                raise ApiError(409, 40901, f"{name}标识已存在") from exc
        raise


def _slug(value):
    slug = (value or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ApiError(400, 40001, "标识只能使用小写字母、数字和连字符")
    return slug


def _validate_images(db, keys):
    keys = [key for key in dict.fromkeys(keys or []) if key]
    if not keys:
        return []
    rows = db.scalars(
        select(Attachment).where(
            Attachment.object_key.in_(keys),
            Attachment.biz_type == "ops",
            Attachment.deleted_at.is_(None),
        )
    ).all()
    if {row.object_key for row in rows} != set(keys):
        raise ApiError(400, 40002, "文章图片不存在或不是运营图片")
    return keys


def category_payload(row, article_count=0):
    return {
        "id": row.id,
        "name": row.name,
        "slug": row.slug,
        "icon": row.icon,
        "description": row.description,
        "sort_order": row.sort_order,
        "enabled": bool(row.enabled),
        "article_count": article_count,
    }


def article_payload(row, *, detail=False):
    data = {
        "id": row.id,
        "category_id": row.category_id,
        "title": row.title,
        "slug": row.slug,
        "summary": row.summary,
        "tags": list(row.tags or []),
        "status": row.status,
        "featured": bool(row.featured),
        "sort_order": row.sort_order,
        "views": row.views,
        "version": row.version,
        "content_format": row.content_format or "plain",
        "image_keys": list(row.image_keys or []),
        "published_at": row.published_at.isoformat() if row.published_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if detail:
        content = row.content
        if (row.content_format or "plain") == "html":
            content = sanitize_html(content)
        data["content"] = content
    return data


def _revision_payload(row):
    return {
        "id": row.id,
        "article_id": row.article_id,
        "version": row.version,
        "category_id": row.category_id,
        "title": row.title,
        "slug": row.slug,
        "summary": row.summary,
        "content": row.content,
        "content_format": row.content_format,
        "image_keys": list(row.image_keys or []),
        "tags": list(row.tags or []),
        "status": row.status,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _snapshot(db, row, actor_id):
    db.add(
        HelpArticleRevision(
            article_id=row.id,
            version=row.version,
            category_id=row.category_id,
            title=row.title,
            slug=row.slug,
            summary=row.summary,
            content=row.content,
            content_format=row.content_format or "plain",
            image_keys=list(row.image_keys or []),
            tags=list(row.tags or []),
            status=row.status,
            created_by=actor_id,
        )
    )


def categories(db, *, admin=False):
    rows = db.scalars(select(HelpCategory).order_by(HelpCategory.sort_order, HelpCategory.id)).all()
    counts = dict(
        db.execute(
            select(HelpArticle.category_id, func.count(HelpArticle.id))
            .where(HelpArticle.status == "published")
            .group_by(HelpArticle.category_id)
        ).all()
    )
    if not admin:
        rows = [row for row in rows if row.enabled]
    return [category_payload(row, counts.get(row.id, 0)) for row in rows]


def create_category(db, body):
    slug = _slug(body.slug)
    if db.scalar(select(HelpCategory.id).where(HelpCategory.slug == slug)):
        raise ApiError(409, 40901, "分类标识已存在")
    row = HelpCategory(
        name=body.name.strip(),
        slug=slug,
        icon=body.icon.strip(),
        description=body.description.strip(),
        sort_order=body.sort_order,
        enabled=int(body.enabled),
    )
    db.add(row)
    _flush_slug(db)
    db.refresh(row)
    return category_payload(row)


def patch_category(db, row, body):
    values = body.model_dump(exclude_none=True)
    if "slug" in values:
        values["slug"] = _slug(values["slug"])
        exists = db.scalar(
            select(HelpCategory.id).where(
                HelpCategory.slug == values["slug"], HelpCategory.id != row.id
            )
        )
        if exists:
            raise ApiError(409, 40901, "分类标识已存在")
    for key, value in values.items():
        setattr(row, key, int(value) if key == "enabled" else value)
    row.updated_at = utcnow()
    _flush_slug(db)
    db.refresh(row)
    return category_payload(row)


def _public_articles():
    return (
        select(HelpArticle)
        .join(HelpCategory)
        .where(HelpArticle.status == "published", HelpCategory.enabled == 1)
    )


def articles(db, *, category=None, q="", featured=None, admin=False):
    query = select(HelpArticle).join(HelpCategory) if admin else _public_articles()
    if category:
        query = query.where(HelpCategory.slug == category)
    if featured is not None:
        query = query.where(HelpArticle.featured == int(featured))
    q = (q or "").strip()
    if q:
        ids = _fts_select(db, "help_articles_fts", "article_id", q)
        if ids is not None:
            # Rank after joining the full hit set so unpublished rows do not crowd out matches.
            hits = ids.add_columns(column("rank")).subquery()
            query = query.join(hits, HelpArticle.id == hits.c.article_id).order_by(hits.c.rank)
        else:
            like = f"%{q}%"
            query = query.where(
                or_(
                    HelpArticle.title.ilike(like),
                    HelpArticle.summary.ilike(like),
                    HelpArticle.content.ilike(like),
                )
            ).order_by(
                case(
                    (HelpArticle.title.ilike(like), 0),
                    (HelpArticle.summary.ilike(like), 1),
                    else_=2,
                )
            )
    rows = db.scalars(
        query.order_by(
            HelpArticle.featured.desc(),
            HelpArticle.sort_order,
            HelpArticle.id.desc(),
        ).limit(100)
    ).all()
    return [article_payload(row) for row in rows]


def article(db, slug, *, user=None, count_view=True):
    query = _public_articles().where(HelpArticle.slug == slug)
    row = db.scalar(_write_query(db, query, HelpArticle) if count_view else query)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    category = db.get(HelpCategory, row.category_id)
    if count_view:
        row.views = HelpArticle.views + 1
        db.flush()
        db.refresh(row)
    data = article_payload(row, detail=True)
    data["category"] = category_payload(category)
    if user:
        feedback = db.scalar(
            select(HelpFeedback).where(
                HelpFeedback.article_id == row.id, HelpFeedback.user_id == user.id
            )
        )
        data["my_feedback"] = (
            {"helpful": bool(feedback.helpful), "comment": feedback.comment} if feedback else None
        )
    if count_view:
        db.commit()
    return data


def create_article(db, body, actor_id=None):
    slug = _slug(body.slug)
    if not db.get(HelpCategory, body.category_id):
        raise ApiError(400, 40002, "分类不存在")
    if db.scalar(select(HelpArticle.id).where(HelpArticle.slug == slug)):
        raise ApiError(409, 40901, "文章标识已存在")
    content = normalize_content(body.content, body.content_format)
    if not content:
        raise ApiError(400, 40001, "正文不能为空")
    row = HelpArticle(
        category_id=body.category_id,
        title=body.title.strip(),
        slug=slug,
        summary=body.summary.strip(),
        content=content,
        content_format=body.content_format,
        image_keys=_validate_images(db, body.image_keys),
        tags=list(body.tags),
        status="draft",
        featured=int(body.featured),
        sort_order=body.sort_order,
        version=1,
    )
    db.add(row)
    _flush_slug(db)
    db.refresh(row)
    _snapshot(db, row, actor_id)
    db.flush()
    return article_payload(row, detail=True)


def patch_article(db, row, body, actor_id=None):
    values = body.model_dump(exclude_none=True)
    if "slug" in values:
        values["slug"] = _slug(values["slug"])
        exists = db.scalar(
            select(HelpArticle.id).where(
                HelpArticle.slug == values["slug"], HelpArticle.id != row.id
            )
        )
        if exists:
            raise ApiError(409, 40901, "文章标识已存在")
    if "category_id" in values and not db.get(HelpCategory, values["category_id"]):
        raise ApiError(400, 40002, "分类不存在")
    if "image_keys" in values:
        values["image_keys"] = _validate_images(db, values["image_keys"])
    content_format = values.get("content_format", row.content_format or "plain")
    if "content" in values or "content_format" in values:
        content = normalize_content(values.get("content", row.content), content_format)
        if not content:
            raise ApiError(400, 40001, "正文不能为空")
        values["content"] = content
    for key in ("featured",):
        if key in values:
            values[key] = int(values[key])
    for key, value in values.items():
        setattr(row, key, value)
    row.version += 1
    row.updated_at = utcnow()
    _snapshot(db, row, actor_id)
    _flush_slug(db)
    db.refresh(row)
    return article_payload(row, detail=True)


def publish_article(db, row):
    row.status = "published"
    row.published_at = utcnow()
    row.updated_at = utcnow()
    db.flush()
    return article_payload(row, detail=True)


def unpublish_article(db, row):
    row.status = "draft"
    row.updated_at = utcnow()
    db.flush()
    return article_payload(row, detail=True)


def list_revisions(db, row):
    rows = db.scalars(
        select(HelpArticleRevision)
        .where(HelpArticleRevision.article_id == row.id)
        .order_by(HelpArticleRevision.version.desc())
    ).all()
    return [_revision_payload(item) for item in rows]


def restore_revision(db, row, revision_id, actor_id=None):
    revision = db.scalar(
        select(HelpArticleRevision).where(
            HelpArticleRevision.id == revision_id,
            HelpArticleRevision.article_id == row.id,
        )
    )
    if not revision:
        raise ApiError(404, 40401, "版本不存在")
    if revision.slug != row.slug:
        exists = db.scalar(
            select(HelpArticle.id).where(
                HelpArticle.slug == revision.slug, HelpArticle.id != row.id
            )
        )
        if exists:
            raise ApiError(409, 40901, "该版本的标识已被其他文章占用")
    for field in (
        "category_id",
        "title",
        "slug",
        "summary",
        "content",
        "content_format",
        "image_keys",
        "tags",
    ):
        value = getattr(revision, field)
        if field == "content" and (revision.content_format or "plain") == "html":
            value = sanitize_html(value)
        setattr(row, field, value)
    row.version += 1
    row.updated_at = utcnow()
    _snapshot(db, row, actor_id)
    _flush_slug(db)
    db.refresh(row)
    return article_payload(row, detail=True)


def feedback(db, slug, user, helpful, comment):
    # 首次提交尚无反馈行，先锁文章，再按同一顺序锁用户自己的反馈。
    query = _public_articles().where(HelpArticle.slug == slug)
    row = db.scalar(_write_query(db, query, HelpArticle))
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    existing = db.scalar(
        select(HelpFeedback)
        .where(HelpFeedback.article_id == row.id, HelpFeedback.user_id == user.id)
        .with_for_update()
    )
    result = {"article_id": row.id, "helpful": helpful, "comment": comment.strip()}
    if existing:
        if (
            existing.status == "open"
            and existing.helpful == int(helpful)
            and existing.comment == comment.strip()
        ):
            return result
        existing.helpful = int(helpful)
        existing.comment = comment.strip()
        existing.status = "open"
        existing.admin_note = ""
        existing.handled_by = None
        existing.handled_at = None
        db.add(
            HelpFeedbackEvent(
                feedback_id=existing.id,
                action="reopen",
                status="open",
                note="用户修改反馈后重新打开",
                actor_id=user.id,
            )
        )
    else:
        db.add(
            HelpFeedback(
                article_id=row.id,
                user_id=user.id,
                helpful=int(helpful),
                comment=comment.strip(),
            )
        )
    db.commit()
    return result


def _feedback_query():
    handler = aliased(User)
    return (
        select(HelpFeedback, HelpArticle.title, HelpArticle.slug, User.nickname, handler.nickname)
        .select_from(HelpFeedback)
        .outerjoin(HelpArticle, HelpArticle.id == HelpFeedback.article_id)
        .outerjoin(User, User.id == HelpFeedback.user_id)
        .outerjoin(handler, handler.id == HelpFeedback.handled_by)
    )


def _feedback_payload(row, title, slug, nickname, handler_name):
    return {
        "id": row.id,
        "article_id": row.article_id,
        "article_title": title if title is not None else "已删除文章",
        "article_slug": slug or "",
        "user_id": row.user_id,
        "user_nickname": nickname if nickname is not None else "已删除用户",
        "helpful": bool(row.helpful),
        "comment": row.comment,
        "status": row.status,
        "admin_note": row.admin_note or "",
        "handled_by": row.handled_by,
        "handled_by_nickname": handler_name or "",
        "handled_at": row.handled_at.isoformat() if row.handled_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _feedback_history(db, feedback_id):
    rows = db.execute(
        select(HelpFeedbackEvent, User.nickname)
        .outerjoin(User, User.id == HelpFeedbackEvent.actor_id)
        .where(HelpFeedbackEvent.feedback_id == feedback_id)
        .order_by(HelpFeedbackEvent.id.desc())
    ).all()
    result = []
    for row, nickname in rows:
        result.append(
            {
                "id": row.id,
                "action": row.action,
                "status": row.status,
                "note": row.note,
                "actor_id": row.actor_id,
                "actor_nickname": nickname or "",
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
        )
    return result


def _feedback_search_condition(db, keyword):
    like = f"%{keyword}%"
    ids = _fts_select(db, "help_feedback_fts", "feedback_id", keyword)
    if ids is None:
        return or_(
            HelpFeedback.comment.ilike(like),
            HelpArticle.title.ilike(like),
            User.nickname.ilike(like),
        )
    return or_(
        HelpFeedback.id.in_(ids),
        HelpArticle.title.ilike(like),
        User.nickname.ilike(like),
    )


def _filtered_feedback(db, status, helpful, q):
    query = _feedback_query()
    if status:
        if status not in {"open", "handled", "ignored"}:
            raise ApiError(400, 40001, "未知反馈状态")
        query = query.where(HelpFeedback.status == status)
    if helpful is not None:
        query = query.where(HelpFeedback.helpful == int(helpful))
    if q.strip():
        query = query.where(_feedback_search_condition(db, q.strip()))
    return query


def list_feedback(db, status=None, helpful=None, q="", offset=0, limit=100, paged=False):
    if offset < 0 or limit < 1 or limit > 100:
        raise ApiError(400, 40001, "分页参数无效")
    query = _filtered_feedback(db, status, helpful, q)
    rows = db.execute(query.order_by(HelpFeedback.id.desc()).offset(offset).limit(limit))
    items = [_feedback_payload(*row) for row in rows]
    if paged:
        total = db.scalar(query.with_only_columns(func.count(HelpFeedback.id)))
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": offset + len(items) < total,
        }
    return items


def feedback_history(db, feedback_id):
    if not db.get(HelpFeedback, feedback_id):
        raise ApiError(404, 40401, "反馈不存在")
    return _feedback_history(db, feedback_id)


def handle_feedback(db, row, admin, status, note="", action="handle"):
    if status not in {"handled", "ignored"}:
        raise ApiError(400, 40001, "反馈处置状态只能是 handled 或 ignored")
    row.status = status
    row.admin_note = note.strip()
    row.handled_by = admin.id
    row.handled_at = utcnow()
    db.add(
        HelpFeedbackEvent(
            feedback_id=row.id,
            action=action,
            status=status,
            note=note.strip(),
            actor_id=admin.id,
        )
    )
    db.flush()
    return _feedback_payload(*db.execute(_feedback_query().where(HelpFeedback.id == row.id)).one())


def bulk_handle_feedback(db, ids, admin, status, note=""):
    if status not in {"handled", "ignored"}:
        raise ApiError(400, 40001, "反馈处置状态只能是 handled 或 ignored")
    unique = list(dict.fromkeys(ids))
    query = select(HelpFeedback).where(HelpFeedback.id.in_(unique)).order_by(HelpFeedback.id)
    rows = db.scalars(_write_query(db, query, HelpFeedback)).all()
    if len(rows) != len(unique):
        raise ApiError(404, 40401, "部分反馈不存在")
    now = utcnow()
    for row in rows:
        row.status = status
        row.admin_note = note.strip()
        row.handled_by = admin.id
        row.handled_at = now
        db.add(
            HelpFeedbackEvent(
                feedback_id=row.id,
                action="bulk_handle",
                status=status,
                note=note.strip(),
                actor_id=admin.id,
            )
        )
    db.flush()
    return {"updated": len(rows), "ids": unique}


def export_feedback_csv(db, status=None, helpful=None, q=""):
    query = _filtered_feedback(db, status, helpful, q)
    rows = db.execute(query.order_by(HelpFeedback.id.desc()).limit(10000))
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(
        [
            "反馈ID",
            "文章",
            "用户",
            "有帮助",
            "评语",
            "状态",
            "处理备注",
            "处理人",
            "提交时间",
            "处理时间",
        ]
    )
    for row in rows:
        data = _feedback_payload(*row)
        values = [
            data["id"],
            data["article_title"],
            data["user_nickname"],
            "是" if data["helpful"] else "否",
            data["comment"],
            data["status"],
            data["admin_note"],
            data["handled_by_nickname"],
            data["created_at"] or "",
            data["handled_at"] or "",
        ]
        writer.writerow([_csv_safe(value) for value in values])
    return output.getvalue()


def _csv_safe(value):
    text = "" if value is None else str(value)
    if text[:1] in {"=", "+", "-", "@"}:
        return "'" + text
    return text


def admin_summary(db):
    total = int(db.scalar(select(func.count(HelpArticle.id))) or 0)
    published = int(
        db.scalar(select(func.count(HelpArticle.id)).where(HelpArticle.status == "published")) or 0
    )
    views = int(db.scalar(select(func.coalesce(func.sum(HelpArticle.views), 0))) or 0)
    positive = int(
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.helpful == 1)) or 0
    )
    negative = int(
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.helpful == 0)) or 0
    )
    feedback_open = int(
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.status == "open")) or 0
    )
    feedback_negative_open = int(
        db.scalar(
            select(func.count(HelpFeedback.id)).where(
                HelpFeedback.status == "open", HelpFeedback.helpful == 0
            )
        )
        or 0
    )
    return {
        "articles": total,
        "published": published,
        "views": views,
        "helpful": positive,
        "not_helpful": negative,
        "feedback_open": feedback_open,
        "feedback_negative_open": feedback_negative_open,
    }
