"""网站装修公开读取与后台版本管理。"""

from fastapi import APIRouter, Depends, Request

from ..deps import audit, get_admin, get_db
from ..errors import ApiError, ok
from ..models.appearance import SiteThemeVersion
from ..schemas.appearance import ThemeInput, ThemePatch, ThemePreview
from ..services import appearance

public_router = APIRouter(prefix="/api/v1/site", tags=["site"])
admin_router = APIRouter(prefix="/api/v1/admin/appearance", tags=["appearance"])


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
    audit(db, request, "admin.appearance.create", admin.id, detail=str(data["id"]))
    return ok(data)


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
    audit(db, request, "admin.appearance.update", admin.id, detail=str(theme_id))
    return ok(data)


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
    audit(db, request, "admin.appearance.publish", admin.id, detail=str(theme_id))
    return ok(data)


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
    audit(db, request, "admin.appearance.rollback", admin.id, detail=str(theme_id))
    return ok(data)
