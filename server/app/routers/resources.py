"""资料区：VIP 发布、后端脱敏、点赞、收藏、编辑删除。"""

import json
from itertools import islice
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from sqlalchemy import case, cast, func, or_, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError

from ..deps import audit, get_current_user, get_db, require_enabled_feature
from ..errors import ApiError, ok
from ..models import Resource, ResourceFavorite, ResourceLike, User
from ..schemas.content import FavoriteState, ResourceInput, ResourceUpdate
from ..serializers import iso
from ..services import features as feature_service
from ..services.messages import create_message
from ..time import utcnow
from .resource_review import FIELDS

router = APIRouter(
    prefix="/api/v1/resources",
    tags=["resources"],
    dependencies=[Depends(require_enabled_feature("resource"))],
)


def mask_url(url: str) -> str:
    """保留协议与域名，路径中间 6 位替换为 ******。"""
    parsed = urlparse(url)
    path = parsed.path or "/"
    if len(path) <= 8:
        masked = path[:1] + "******" if path else "/******"
    else:
        mid = len(path) // 2
        masked = path[: max(0, mid - 3)] + "******" + path[mid + 3 :]
    return f"{parsed.scheme}://{parsed.netloc}{masked}"


def is_vip(user):
    return feature_service.is_vip(user)


def _unique_object(pairs):
    # SQLite and PostgreSQL disagree on which duplicate key wins.
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate snapshot key")
    return obj


def _visible_version(row, user):
    if row.user_id == user.id:
        return row
    if not row.approved_snapshot:
        return None
    # Never fill a damaged or incomplete snapshot from an unreviewed replacement.
    try:
        data = json.loads(row.approved_snapshot, object_pairs_hook=_unique_object)
        approved = ResourceInput.model_validate(data)
        # The writer stores exactly these fields, normalized. Search and display
        # must use identical strings, including on SQLite where NUL truncates text.
        if data != approved.model_dump(include=set(FIELDS)) or any(
            "\x00" in value for value in data.values()
        ):
            return None
        parsed = urlparse(approved.url)
        if not parsed.hostname or parsed.username is not None:
            return None
    except (ValueError, RecursionError):
        return None
    return approved


def _resource_dict(source, owner, user, like_count, liked, favorited, full_link=None, version=None):
    own = source.user_id == user.id
    row = source if own else version
    if row is None:
        raise ApiError(404, 40401, "资料尚未公开")
    vip = own or (is_vip(user) if full_link is None else full_link)
    premium = bool(source.is_premium)
    return {
        "id": source.id,
        "review_status": source.review_status if own else "approved",
        "review_note": source.review_note if own else "",
        "revision": source.revision,
        # P5 精品资料：只标记，不做新支付；非 VIP 看到精品提示与脱敏链接。
        "is_premium": premium,
        "premium_hint": (
            "精品资料：完整链接与提取码需 VIP（月/季/年）查看；暂未接支付，开通见会员中心。"
            if premium and not vip
            else ""
        ),
        **(
            {
                "personal_note": source.personal_note,
                "has_published_version": bool(source.approved_snapshot),
                "premium_requested": bool(source.premium_requested),
            }
            if own
            else {}
        ),
        "title": row.title,
        "url": row.url if vip else mask_url(row.url),
        "code": row.code if vip else "",
        "masked": not vip,
        "category": row.category,
        "intro": row.intro,
        "owner": {"id": owner.id, "nickname": owner.nickname} if owner else None,
        "like_count": like_count,
        "liked": liked,
        "favorited": favorited,
        "can_edit": bool(owner and owner.id == user.id),
        "can_delete": bool(owner and (owner.id == user.id or user.role == "admin")),
        "created_at": iso(source.created_at),
        "updated_at": iso(source.updated_at),
    }


def _lists(db, user, rows, limit=None):
    visible = ((r, version) for r in rows if (version := _visible_version(r, user)) is not None)
    versions = list(islice(visible, limit))
    ids = [r.id for r, _ in versions]
    if not ids:
        return []
    owners = {
        u.id: u
        for u in db.scalars(select(User).where(User.id.in_([r.user_id for r, _ in versions]))).all()
    }
    counts = dict(
        db.execute(
            select(ResourceLike.resource_id, func.count())
            .where(ResourceLike.resource_id.in_(ids))
            .group_by(ResourceLike.resource_id)
        ).all()
    )
    liked = set(
        db.scalars(
            select(ResourceLike.resource_id).where(
                ResourceLike.user_id == user.id, ResourceLike.resource_id.in_(ids)
            )
        ).all()
    )
    favorites = db.execute(
        select(
            ResourceFavorite.resource_id, ResourceFavorite.active, ResourceFavorite.revision
        ).where(ResourceFavorite.user_id == user.id, ResourceFavorite.resource_id.in_(ids))
    ).all()
    favorited = {rid for rid, active, _ in favorites if active}
    revisions = {rid: revision for rid, _, revision in favorites}
    full_link = feature_service.has_feature(db, user, "materials")
    payload = [
        _resource_dict(
            r,
            owners.get(r.user_id),
            user,
            int(counts.get(r.id, 0)),
            r.id in liked,
            r.id in favorited,
            full_link,
            version,
        )
        for r, version in versions
    ]
    for item in payload:
        item["favorite_revision"] = revisions.get(item["id"], 0)
    return payload


def _search_batches(db, query, size):
    # Keep the SQL limit, but refill a page if invalid historical rows were skipped.
    query = query.order_by(Resource.id.desc()).limit(size)
    page = query
    while batch := db.scalars(page).all():
        yield from batch
        if len(batch) < size:
            return
        page = query.where(Resource.id < batch[-1].id)


@router.get("")
def list_resources(
    q: str = "", category: str = "", user=Depends(get_current_user), db=Depends(get_db)
):
    query = select(Resource).where(
        Resource.deleted_at.is_(None), Resource.approved_snapshot.is_not(None)
    )

    # Search the same version exposed by _resource_dict, before the response cap.
    # Other members must never match an owner's unapproved replacement text.
    raw = Resource.approved_snapshot
    postgres = db.get_bind().dialect.name == "postgresql"
    if postgres:
        # Guard the cast itself. SQL may evaluate predicates in any order.
        snapshot = cast(case((func.pg_input_is_valid(raw, "jsonb"), raw)), JSONB)
    else:
        snapshot = case((func.json_valid(raw), raw))

    def visible(field):
        approved = (
            snapshot[field].as_string() if postgres else func.json_extract(snapshot, f"$.{field}")
        )
        return case(
            (Resource.user_id == user.id, getattr(Resource, field)),
            else_=approved,
        )

    term = q.strip().lower()
    category = category.strip()
    # PostgreSQL text cannot bind a NUL and SQLite LIKE stops at it.
    if "\x00" in term or "\x00" in category:
        return ok([])
    if term:
        query = query.where(
            or_(
                func.lower(visible("title")).contains(term, autoescape=True),
                func.lower(visible("intro")).contains(term, autoescape=True),
            )
        )
    if category:
        query = query.where(visible("category") == category)
    limit = 100
    payload = _lists(db, user, _search_batches(db, query, limit), limit)
    return ok(payload)


@router.get("/favorites")
def my_favorites(user=Depends(get_current_user), db=Depends(get_db)):
    favs = db.scalars(
        select(ResourceFavorite)
        .where(ResourceFavorite.user_id == user.id, ResourceFavorite.active.is_(True))
        .order_by(ResourceFavorite.id.desc())
    ).all()
    ids = [f.resource_id for f in favs]
    if not ids:
        return ok([])
    rows = db.scalars(
        select(Resource).where(Resource.id.in_(ids), Resource.deleted_at.is_(None))
    ).all()
    order = {rid: i for i, rid in enumerate(ids)}
    rows = sorted(rows, key=lambda r: order.get(r.id, 999))
    payload = _lists(db, user, rows)
    return ok(payload)


@router.get("/favorite-mirror")
def favorite_mirror(after_id: int = 0, user=Depends(get_current_user), db=Depends(get_db)):
    states = db.scalars(
        select(ResourceFavorite)
        .where(ResourceFavorite.user_id == user.id, ResourceFavorite.id > after_id)
        .order_by(ResourceFavorite.id)
        .limit(100)
    ).all()
    ids = [s.resource_id for s in states]
    resources = db.scalars(
        select(Resource).where(Resource.id.in_(ids), Resource.deleted_at.is_(None))
    ).all()
    payload = _lists(db, user, resources)
    by_id = {r["id"]: r for r in payload}
    return ok(
        {
            "items": [
                {
                    "resourceId": s.resource_id,
                    "revision": s.revision,
                    "favorited": bool(s.active and s.resource_id in by_id),
                    "resource": by_id.get(s.resource_id),
                }
                for s in states
            ],
            "next": states[-1].id if len(states) == 100 else None,
        }
    )


@router.get("/mine")
def my_resources(user=Depends(get_current_user), db=Depends(get_db)):
    rows = db.scalars(
        select(Resource)
        .where(Resource.user_id == user.id, Resource.deleted_at.is_(None))
        .order_by(Resource.id.desc())
    ).all()
    payload = _lists(db, user, rows)
    return ok(payload)


@router.get("/{rid}")
def get_resource(rid: int, user=Depends(get_current_user), db=Depends(get_db)):
    row = db.get(Resource, rid)
    if not row or row.deleted_at:
        raise ApiError(404, 40401, "资料不存在")
    payload = _lists(db, user, [row])
    if not payload:
        raise ApiError(404, 40401, "资料不存在")
    return ok(payload[0])


@router.post("")
def create_resource(
    body: ResourceInput,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    if not is_vip(user):
        raise ApiError(403, 40301, "仅 VIP 可发布资料")
    request.app.state.transient.limit(f"resource-create:{user.id}", 10, 3600)
    now = utcnow()
    row = Resource(
        user_id=user.id,
        title=body.title.strip(),
        url=body.url.strip(),
        code=body.code.strip(),
        category=body.category.strip(),
        intro=body.intro.strip(),
        personal_note=body.personal_note,
        # P5：is_premium 只在审核批准后才生效，这里只记申请。
        premium_requested=bool(body.is_premium),
        review_status="pending",
        revision=1,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    audit(db, request, "resource.create", user_id=user.id, detail=row.title)
    db.commit()
    db.refresh(row)
    return ok(
        _resource_dict(
            row,
            user,
            user,
            0,
            False,
            False,
            feature_service.has_feature(db, user, "materials"),
        )
    )


@router.put("/{rid}")
def update_resource(
    rid: int,
    body: ResourceUpdate,
    request: Request,
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = db.get(Resource, rid)
    if not row or row.deleted_at:
        raise ApiError(404, 40401, "资料不存在")
    if row.user_id != user.id:
        raise ApiError(403, 40301, "只能编辑自己发布的资料")
    if body.personal_note is not None and row.user_id != user.id:
        raise ApiError(403, 40301, "个人备注仅本人可修改")
    expected = body.expected_revision if body.expected_revision is not None else row.revision
    if expected != row.revision:
        raise ApiError(409, 40902, "资料已变化，请刷新后再编辑")
    values = {
        key: getattr(body, key).strip()
        for key in ("title", "url", "code", "category", "intro", "personal_note")
        if getattr(body, key) is not None
    }
    public_edit = any(
        k in values and values[k] != getattr(row, k)
        for k in ("title", "url", "code", "category", "intro")
    )
    # P5：申请精品走审核；取消精品立即生效（降级无需审核）。
    if body.is_premium is True:
        values["premium_requested"] = True
        if not row.is_premium:
            public_edit = True
    elif body.is_premium is False:
        values["premium_requested"] = False
        values["is_premium"] = False
    values.update(revision=expected + 1, updated_at=utcnow())
    if public_edit:
        values.update(review_status="pending", review_note="", reviewed_by=None, reviewed_at=None)
    changed = db.execute(
        update(Resource)
        .where(
            Resource.id == rid,
            Resource.revision == expected,
            Resource.deleted_at.is_(None),
        )
        .values(**values)
    ).rowcount
    if not changed:
        db.rollback()
        raise ApiError(409, 40902, "资料已被其他请求修改")
    audit(db, request, "resource.update", user_id=row.user_id, detail=str(rid))
    db.commit()
    db.refresh(row)
    owner = db.get(User, row.user_id)
    return ok(
        _resource_dict(
            row,
            owner,
            user,
            0,
            False,
            False,
            feature_service.has_feature(db, user, "materials"),
        )
    )


@router.delete("/{rid}")
def delete_resource(
    rid: int,
    request: Request,
    reason: str = "",
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    row = db.get(Resource, rid)
    if not row or row.deleted_at:
        raise ApiError(404, 40401, "资料不存在")
    is_owner = row.user_id == user.id
    if not is_owner and user.role != "admin":
        raise ApiError(403, 40301, "只能删除自己发布的资料")
    reason = (reason or "").strip()
    if user.role == "admin" and not is_owner and not reason:
        raise ApiError(400, 40001, "管理员删除内容必须填写原因")
    row.deleted_at = utcnow()
    if not is_owner:
        owner = db.get(User, row.user_id)
        if owner:
            create_message(
                db,
                owner,
                "content",
                "资料已被管理员删除",
                f"你的资料「{row.title}」因违规被删除。"
                + (f"原因：{reason[:200]}" if reason else ""),
                link="/resources",
            )
    audit(db, request, "resource.delete", user_id=user.id, detail=str(rid))
    db.commit()
    return ok()


@router.post("/{rid}/like")
def toggle_like(rid: int, request: Request, user=Depends(get_current_user), db=Depends(get_db)):
    row = db.get(Resource, rid)
    if not row or row.deleted_at:
        raise ApiError(404, 40401, "资料不存在")
    if _visible_version(row, user) is None:
        raise ApiError(404, 40401, "资料不存在")
    existing = db.scalar(
        select(ResourceLike).where(ResourceLike.resource_id == rid, ResourceLike.user_id == user.id)
    )
    if existing:
        db.delete(existing)
        liked = False
    else:
        db.add(ResourceLike(resource_id=rid, user_id=user.id))
        liked = True
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        liked = True
    count = (
        db.scalar(
            select(func.count()).select_from(ResourceLike).where(ResourceLike.resource_id == rid)
        )
        or 0
    )
    return ok({"liked": liked, "like_count": int(count)})


def _set_favorite(rid, favorited, expected, user, db):
    row = db.get(Resource, rid)
    if not row or row.deleted_at:
        raise ApiError(404, 40401, "资料不存在")
    if _visible_version(row, user) is None:
        raise ApiError(404, 40401, "资料不存在")
    existing = db.scalar(
        select(ResourceFavorite).where(
            ResourceFavorite.resource_id == rid, ResourceFavorite.user_id == user.id
        )
    )
    revision = existing.revision if existing else 0
    if existing and existing.active == favorited:
        return ok({"favorited": favorited, "revision": revision})
    if expected is not None and expected != revision:
        raise ApiError(
            409,
            40902,
            "收藏已在其他设备更新，请选择保留版本",
            data={
                "current": {
                    "resourceId": rid,
                    "favorited": bool(existing and existing.active),
                    "revision": revision,
                }
            },
        )
    if existing:
        changed = db.execute(
            update(ResourceFavorite)
            .where(
                ResourceFavorite.id == existing.id,
                ResourceFavorite.revision == revision,
            )
            .values(active=favorited, revision=ResourceFavorite.revision + 1)
        ).rowcount
        if not changed:
            db.rollback()
            raise ApiError(409, 40902, "收藏状态已变化，请刷新后重试")
    else:
        db.add(ResourceFavorite(resource_id=rid, user_id=user.id, active=favorited))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, 40902, "收藏状态已变化，请刷新后重试") from None
    return ok({"favorited": favorited, "revision": revision + 1})


@router.post("/{rid}/favorite")
def toggle_favorite(rid: int, user=Depends(get_current_user), db=Depends(get_db)):
    existing = db.scalar(
        select(ResourceFavorite).where(
            ResourceFavorite.resource_id == rid, ResourceFavorite.user_id == user.id
        )
    )
    return _set_favorite(
        rid,
        not bool(existing and existing.active),
        existing.revision if existing else 0,
        user,
        db,
    )


@router.put("/{rid}/favorite")
def set_favorite(rid: int, body: FavoriteState, user=Depends(get_current_user), db=Depends(get_db)):
    return _set_favorite(rid, body.favorited, body.expected_revision, user, db)
