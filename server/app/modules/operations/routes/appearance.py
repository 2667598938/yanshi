"""网站装修公开读取与后台版本管理。"""

from fastapi import APIRouter, Depends, Request

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models.appearance import SiteThemeVersion
from app.modules.account.services.workspace import commit_workspace
from app.modules.operations.schemas.appearance import ThemeInput, ThemePatch, ThemePreview
from app.modules.operations.services import appearance

public_router = APIRouter(prefix="/api/v1/site", tags=["site"])
admin_router = APIRouter(prefix="/api/v1/admin/appearance", tags=["appearance"])


def _commit_change(db, request, admin_id, action, theme, source_id=None):
    detail = f"theme_id={theme['id']},version={theme['version']}"
    if source_id is not None:
        detail += f",source_id={source_id}"
    audit(db, request, f"admin.appearance.{action}", admin_id, detail=detail)
    commit_workspace(db, request)
    return ok(theme)


@public_router.get("/appearance")
def get_appearance(db=Depends(get_db)):
    return ok(appearance.public_payload(db))


@admin_router.get("")
def list_versions(db=Depends(get_db), admin=Depends(get_admin)):
    return ok(appearance.list_versions(db))


@admin_router.post("/preview")
def preview_theme(body: ThemePreview, admin=Depends(get_admin)):
    return ok({"config": appearance.normalize_config(body.config)})


@admin_router.post("")
def create_theme(
    body: ThemeInput,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    data = appearance.create(db, body.name, body.config, admin.id)
    return _commit_change(db, request, admin.id, "create", data)


@admin_router.patch("/{theme_id}")
def patch_theme(
    theme_id: int,
    body: ThemePatch,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(SiteThemeVersion, theme_id)
    if not row:
        raise ApiError(404, 40401, "装修版本不存在")
    data = appearance.patch(db, row, body.name, body.config)
    return _commit_change(db, request, admin.id, "update", data)


@admin_router.post("/{theme_id}/publish")
def publish_theme(
    theme_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(SiteThemeVersion, theme_id)
    if not row:
        raise ApiError(404, 40401, "装修版本不存在")
    data = appearance.publish(db, row)
    return _commit_change(db, request, admin.id, "publish", data)


@admin_router.post("/{theme_id}/rollback")
def rollback_theme(
    theme_id: int,
    request: Request,
    db=Depends(get_db),
    admin=Depends(get_admin),
):
    row = db.get(SiteThemeVersion, theme_id)
    if not row:
        raise ApiError(404, 40401, "装修版本不存在")
    data = appearance.rollback(db, row, admin.id)
    return _commit_change(db, request, admin.id, "rollback", data, source_id=theme_id)
