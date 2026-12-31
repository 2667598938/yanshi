from fastapi import Depends, Request

from ..deps import get_current_user, get_db
from ..errors import ApiError
from ..models.ai import AIPlatformModel
from ..schemas.ai import PLATFORM_MESSAGE_CHARS
from ..time import utcnow
from . import ai_billing_gate, ai_model_governance
from .ai_output_limits import model_output_limit

BILLING_BLOCKED_CODE = 40920
BILLING_READY = False

_LEGACY_CREDENTIAL_WRITES = {("PUT", "/api/v1/ai/key")}
_LEGACY_GENERATION = {
    "/api/v1/ai/chat",
    "/api/v1/ai/chat/stream",
    "/api/v1/ai/mistake-extract",
    "/api/v1/ai/models",
}


def require_user_settlement():
    # BILL-D01 / R0-12: only the commerce reservation and settlement path may open this gate.
    raise ApiError(409, BILLING_BLOCKED_CODE, "平台模型计量与结算尚未启用")


def guard_legacy_generation(request: Request, db=Depends(get_db)):
    path = request.scope["route"].path
    if (request.method, path) in _LEGACY_CREDENTIAL_WRITES:
        get_current_user(request, db)
        raise ApiError(403, 40321, "普通 AI 入口只使用平台发布且授权的模型")
    if path in _LEGACY_GENERATION and request.method == "POST":
        get_current_user(request, db)
        require_user_settlement()


def user_catalog(db, user_id):
    result = ai_model_governance.catalog(db, user_id)
    settings = db.info["settings"]
    ready = settings.ai_isolated_wallet_ready
    if ready:
        # The wallet carries plain text only. Every model the administrator has published and the user may use
        # is listed, and the user picks one. An unpublished or unauthorised model never reaches this list.
        at = utcnow()
        models = [
            {
                **item,
                "capabilities": ["text"],
                **(
                    {"native_stream": True}
                    if settings.ai_isolated_free_enabled and "stream_text" in item["capabilities"]
                    else {}
                ),
                "max_output_tokens": model_output_limit(db.get(AIPlatformModel, item["id"])),
            }
            for item in result["models"]
            if "text" in item["capabilities"]
            and (
                settings.ai_isolated_free_enabled
                or ai_billing_gate.usable(db, db.get(AIPlatformModel, item["id"]), at)
            )
        ]
        ids = [item["id"] for item in models]
        default = next(
            (
                value
                for value in (
                    result["default_model_id"],
                    result["fallback_model_id"],
                    settings.ai_isolated_wallet_model_id,
                )
                if value in ids
            ),
            ids[0] if ids else None,
        )
        fallback = result["fallback_model_id"]
        result.update(
            models=models,
            default_model_id=default,
            fallback_model_id=fallback if fallback in ids and fallback != default else None,
            automatic_routing=True,
        )
    blocked_code = None
    if not ready:
        blocked_code = BILLING_BLOCKED_CODE
    elif not result["models"]:
        blocked_code = 40321
    return {
        **result,
        "max_message_chars": PLATFORM_MESSAGE_CHARS,
        "chat_available": ready and bool(result["models"]),
        "blocked_code": blocked_code,
        "learning_records_opt_out": ready,
        "personal_api_enabled": False,
    }
