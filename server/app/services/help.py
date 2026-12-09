"""帮助中心服务：分类、文章、检索、阅读量与反馈。"""

import re

from sqlalchemy import func, or_, select

from ..errors import ApiError
from ..models import HelpArticle, HelpCategory, HelpFeedback, User
from ..time import utcnow

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def _slug(value):
    slug = (value or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ApiError(400, 40001, "标识只能使用小写字母、数字和连字符")
    return slug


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
        "published_at": row.published_at.isoformat() if row.published_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if detail:
        data["content"] = row.content
    return data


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
    db.commit()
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
    db.commit()
    db.refresh(row)
    return category_payload(row)


def articles(db, *, category=None, q="", featured=None, admin=False):
    query = select(HelpArticle)
    if not admin:
        query = query.where(HelpArticle.status == "published")
    if category:
        cat = db.scalar(select(HelpCategory).where(HelpCategory.slug == category))
        if not cat or (not admin and not cat.enabled):
            return []
        query = query.where(HelpArticle.category_id == cat.id)
    if featured is not None:
        query = query.where(HelpArticle.featured.is_(bool(featured)))
    q = (q or "").strip()
    if q:
        like = f"%{q}%"
        query = query.where(
            or_(
                HelpArticle.title.ilike(like),
                HelpArticle.summary.ilike(like),
                HelpArticle.content.ilike(like),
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
    row = db.scalar(select(HelpArticle).where(HelpArticle.slug == slug))
    if not row or row.status != "published":
        raise ApiError(404, 40401, "文章不存在")
    category = db.get(HelpCategory, row.category_id)
    if not category or not category.enabled:
        raise ApiError(404, 40401, "文章分类已停用")
    if count_view:
        row.views += 1
        db.commit()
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
    return data


def create_article(db, body):
    slug = _slug(body.slug)
    if not db.get(HelpCategory, body.category_id):
        raise ApiError(400, 40002, "分类不存在")
    if db.scalar(select(HelpArticle.id).where(HelpArticle.slug == slug)):
        raise ApiError(409, 40901, "文章标识已存在")
    row = HelpArticle(
        category_id=body.category_id,
        title=body.title.strip(),
        slug=slug,
        summary=body.summary.strip(),
        content=body.content,
        tags=list(body.tags),
        status="draft",
        featured=int(body.featured),
        sort_order=body.sort_order,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return article_payload(row, detail=True)


def patch_article(db, row, body):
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
    for key in ("featured",):
        if key in values:
            values[key] = int(values[key])
    for key, value in values.items():
        setattr(row, key, value)
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return article_payload(row, detail=True)


def publish_article(db, row):
    row.status = "published"
    row.published_at = utcnow()
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return article_payload(row, detail=True)


def unpublish_article(db, row):
    row.status = "draft"
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return article_payload(row, detail=True)


def feedback(db, row, user, helpful, comment):
    existing = db.scalar(
        select(HelpFeedback).where(
            HelpFeedback.article_id == row.id, HelpFeedback.user_id == user.id
        )
    )
    if existing:
        existing.helpful = int(helpful)
        existing.comment = comment.strip()
        existing.status = "open"
        existing.admin_note = ""
        existing.handled_by = None
        existing.handled_at = None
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
    return {"article_id": row.id, "helpful": helpful, "comment": comment.strip()}


def _feedback_payload(db, row):
    article = db.get(HelpArticle, row.article_id)
    user = db.get(User, row.user_id)
    return {
        "id": row.id,
        "article_id": row.article_id,
        "article_title": article.title if article else "已删除文章",
        "article_slug": article.slug if article else "",
        "user_id": row.user_id,
        "user_nickname": user.nickname if user else "已删除用户",
        "helpful": bool(row.helpful),
        "comment": row.comment,
        "status": row.status,
        "admin_note": row.admin_note or "",
        "handled_by": row.handled_by,
        "handled_at": row.handled_at.isoformat() if row.handled_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def list_feedback(db, status=None, helpful=None, q="", offset=0, limit=100, paged=False):
    if status and status not in {"open", "handled", "ignored"}:
        raise ApiError(400, 40001, "未知反馈状态")
    if offset < 0 or limit < 1 or limit > 100:
        raise ApiError(400, 40001, "分页参数无效")
    filters = []
    if status:
        filters.append(HelpFeedback.status == status)
    if helpful is not None:
        filters.append(HelpFeedback.helpful == int(helpful))
    keyword = q.strip()
    query = select(HelpFeedback)
    count_query = select(func.count()).select_from(HelpFeedback)
    if keyword:
        query = query.join(HelpArticle, HelpArticle.id == HelpFeedback.article_id).join(
            User, User.id == HelpFeedback.user_id
        )
        count_query = count_query.join(
            HelpArticle, HelpArticle.id == HelpFeedback.article_id
        ).join(User, User.id == HelpFeedback.user_id)
        pattern = f"%{keyword}%"
        condition = or_(
            HelpFeedback.comment.ilike(pattern),
            HelpArticle.title.ilike(pattern),
            User.nickname.ilike(pattern),
        )
        filters.append(condition)
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)
    total = int(db.scalar(count_query) or 0)
    rows = db.scalars(
        query.order_by(HelpFeedback.id.desc()).offset(offset).limit(limit)
    ).all()
    items = [_feedback_payload(db, row) for row in rows]
    if paged:
        return {
            "items": items,
            "total": total,
            "offset": offset,
            "limit": limit,
            "has_more": offset + len(items) < total,
        }
    return items


def handle_feedback(db, row, admin, status, note=""):
    if status not in {"handled", "ignored"}:
        raise ApiError(400, 40001, "反馈处置状态只能是 handled 或 ignored")
    row.status = status
    row.admin_note = note.strip()
    row.handled_by = admin.id
    row.handled_at = utcnow()
    db.commit()
    db.refresh(row)
    return _feedback_payload(db, row)


def admin_summary(db):
    total = int(db.scalar(select(func.count(HelpArticle.id))) or 0)
    published = int(
        db.scalar(select(func.count(HelpArticle.id)).where(HelpArticle.status == "published")) or 0
    )
    views = int(db.scalar(select(func.coalesce(func.sum(HelpArticle.views), 0))) or 0)
    positive = int(
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.helpful.is_(True))) or 0
    )
    negative = int(
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.helpful.is_(False))) or 0
    )
    feedback_open = int(
        db.scalar(select(func.count(HelpFeedback.id)).where(HelpFeedback.status == "open")) or 0
    )
    feedback_negative_open = int(
        db.scalar(
            select(func.count(HelpFeedback.id)).where(
                HelpFeedback.status == "open", HelpFeedback.helpful.is_(False)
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
