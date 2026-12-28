"""兼容既有 URL、鉴权与注册顺序。"""

from fastapi import APIRouter, Depends

from app.deps import get_admin
from app.modules.account.routes import admin_invites, admin_members
from app.modules.admin.routes import (
    audit,
    dashboard,
    diagnostics,
    exports,
    requests,
    revoke,
    settings,
)
from app.modules.notifications.routes import admin_announcements, admin_mail

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(get_admin)])

router.include_router(diagnostics.router)
router.include_router(dashboard.router)
router.include_router(admin_members.router)
router.include_router(requests.router)
router.include_router(admin_mail.router)
router.include_router(revoke.router)
router.include_router(admin_announcements.router)
router.include_router(audit.router)
router.include_router(settings.router)
router.include_router(exports.router)
router.include_router(admin_invites.router)
