from fastapi import APIRouter, Request

from app.errors import ok
from app.modules.commerce.services import billing

router = APIRouter()


@router.get("/diagnostics")
def diagnostics(request: Request):
    from app.infra.services.readiness import database_ready

    settings = request.app.state.settings
    return ok(
        {
            "environment": settings.environment,
            "database_ready": database_ready(request.app.state.engine),
            "database_kind": "sqlite" if settings.is_sqlite else "sql",
            "features": settings.enabled_features,
            "auth_channels": settings.enabled_auth_channels,
            "account_max_users": settings.account_max_users,
            "ai_daily_limit": settings.ai_daily_limit,
            "ai_free_daily_limit": settings.ai_free_daily_limit,
            "ai_vip_daily_limit": settings.ai_vip_daily_limit,
            "vip_prices_cny": {p["key"]: p["price_cny"] for p in billing.vip_plans(settings)},
            "image_storage": settings.image_storage,
            "qiniu_configured": bool(
                settings.qiniu_access_key and settings.qiniu_secret_key and settings.qiniu_bucket
            ),
            "smtp_configured": bool(
                settings.smtp_host and settings.smtp_user and settings.smtp_password
            ),
            "sms_provider": settings.sms_provider,
            "sms_configured": bool(
                settings.sms_provider == "tencent"
                and settings.sms_secret_id
                and settings.sms_secret_key
                and settings.sms_sdk_app_id
                and settings.sms_template_id
                and settings.sms_sign_name
            ),
            "wechat_configured": bool(settings.wechat_app_id and settings.wechat_app_secret),
            "qq_configured": bool(settings.qq_app_id and settings.qq_app_secret),
            "github_configured": bool(settings.github_client_id and settings.github_client_secret),
            "server_ai_configured": False,
            "ai_key_policy": "byok_required",
        }
    )
