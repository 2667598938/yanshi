"""帮助中心接口。"""

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select

from ..deps import audit, get_admin, get_current_user, get_db
from ..errors import ApiError, ok
from ..models import HelpArticle, HelpCategory, HelpFeedback
from ..schemas.help import (
    ArticleInput,
    ArticlePatch,
    CategoryInput,
    CategoryPatch,
    FeedbackBulkInput,
    FeedbackHandleInput,
    FeedbackInput,
)
from ..services import help

router = APIRouter(prefix="/api/v1", tags=["help"])


@router.get("/help/categories")
def list_categories(db=Depends(get_db), user=Depends(get_current_user)):
    return ok(help.categories(db))


@router.get("/help/articles")
def list_articles(
    category: str = "",
    q: str = Query(default="", max_length=80),
    featured: bool | None = None,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    return ok(help.articles(db, category=category, q=q, featured=featured))


@router.get("/help/articles/{slug}")
def get_article(slug: str, db=Depends(get_db), user=Depends(get_current_user)):
    return ok(help.article(db, slug, user=user))


@router.post("/help/articles/{slug}/feedback")
def article_feedback(
    slug: str,
    body: FeedbackInput,
    db=Depends(get_db),
    user=Depends(get_current_user),
):
    row = db.scalar(select(HelpArticle).where(HelpArticle.slug == slug))
    if not row or row.status != "published":
        raise ApiError(404, 40401, "文章不存在")
    return ok(help.feedback(db, row, user, body.helpful, body.comment))


@router.get("/admin/help/feedback")
def admin_feedback(
    status: str | None = None,
    helpful: bool | None = None,
    q: str = Query(default="", max_length=100),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    paged: bool = False,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(
        help.list_feedback(
            db,
            status=status,
            helpful=helpful,
            q=q,
            offset=offset,
            limit=limit,
            paged=paged,
        )
    )


@router.post("/admin/help/feedback/bulk")
def bulk_feedback(
    body: FeedbackBulkInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(
        help.bulk_handle_feedback(
            db,
            body.ids,
            admin,
            body.status,
            body.note,
            before_commit=lambda data: audit(
                db, request, "admin.help.feedback.bulk", admin.id,
                detail=f"{data['updated']} items",
            ),
        )
    )


@router.get("/admin/help/feedback/export")
def export_feedback(
    status: str | None = None,
    helpful: bool | None = None,
    q: str = Query(default="", max_length=100),
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    csv_text = help.export_feedback_csv(db, status=status, helpful=helpful, q=q)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="help-feedback.csv"'},
    )


@router.patch("/admin/help/feedback/{feedback_id}")
def handle_feedback(
    feedback_id: int,
    body: FeedbackHandleInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpFeedback, feedback_id)
    if not row:
        raise ApiError(404, 40401, "反馈不存在")
    return ok(
        help.handle_feedback(
            db, row, admin, body.status, body.note,
            before_commit=lambda _data: audit(
                db, request, "admin.help.feedback.handle", admin.id, detail=str(feedback_id)
            ),
        )
    )


@router.get("/admin/help/feedback/{feedback_id}/history")
def feedback_history(
    feedback_id: int,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(help.feedback_history(db, feedback_id))


@router.get("/admin/help/summary")
def admin_summary(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(help.admin_summary(db))


@router.get("/admin/help/categories")
def admin_categories(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(help.categories(db, admin=True))


@router.post("/admin/help/categories")
def create_category(
    body: CategoryInput, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    return ok(
        help.create_category(
            db, body,
            before_commit=lambda row: audit(
                db, request, "admin.help.category.create", admin.id, detail=str(row["id"])
            ),
        )
    )


@router.patch("/admin/help/categories/{category_id}")
def patch_category(
    category_id: int,
    body: CategoryPatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpCategory, category_id)
    if not row:
        raise ApiError(404, 40401, "分类不存在")
    return ok(
        help.patch_category(
            db, row, body,
            before_commit=lambda _data: audit(
                db, request, "admin.help.category.update", admin.id, detail=str(category_id)
            ),
        )
    )


@router.get("/admin/help/articles")
def admin_articles(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(help.articles(db, admin=True))


@router.get("/admin/help/articles/{article_id}")
def admin_article(article_id: int, db=Depends(get_db), admin=Depends(get_admin)):
    row = db.get(HelpArticle, article_id)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    return ok(help.article_payload(row, detail=True))


@router.post("/admin/help/articles")
def create_article(
    body: ArticleInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    return ok(
        help.create_article(
            db, body, admin.id,
            before_commit=lambda row: audit(
                db, request, "admin.help.article.create", admin.id, detail=str(row["id"])
            ),
        )
    )


@router.patch("/admin/help/articles/{article_id}")
def patch_article(
    article_id: int,
    body: ArticlePatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpArticle, article_id)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    return ok(
        help.patch_article(
            db, row, body, admin.id,
            before_commit=lambda _data: audit(
                db, request, "admin.help.article.update", admin.id, detail=str(article_id)
            ),
        )
    )


@router.get("/admin/help/articles/{article_id}/revisions")
def article_revisions(
    article_id: int,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpArticle, article_id)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    return ok(help.list_revisions(db, row))


@router.post("/admin/help/articles/{article_id}/revisions/{revision_id}/restore")
def restore_article_revision(
    article_id: int,
    revision_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpArticle, article_id)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    return ok(
        help.restore_revision(
            db, row, revision_id, admin.id,
            before_commit=lambda _data: audit(
                db, request, "admin.help.article.restore", admin.id,
                detail=f"{article_id}:{revision_id}",
            ),
        )
    )


@router.post("/admin/help/articles/{article_id}/publish")
def publish_article(
    article_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpArticle, article_id)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    return ok(
        help.publish_article(
            db, row,
            before_commit=lambda _data: audit(
                db, request, "admin.help.article.publish", admin.id, detail=str(article_id)
            ),
        )
    )


@router.post("/admin/help/articles/{article_id}/unpublish")
def unpublish_article(
    article_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(HelpArticle, article_id)
    if not row:
        raise ApiError(404, 40401, "文章不存在")
    return ok(
        help.unpublish_article(
            db, row,
            before_commit=lambda _data: audit(
                db, request, "admin.help.article.unpublish", admin.id, detail=str(article_id)
            ),
        )
    )
