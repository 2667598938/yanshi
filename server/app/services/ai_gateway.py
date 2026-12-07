from fastapi import Depends, Request

from ..deps import get_current_user, get_db
from ..errors import ApiError
from . import ai_model_governance


BILLING_BLOCKED_CODE = 40920
BILLING_READY = False

_LEGACY_CREDENTIAL_WRITES = {("PUT", "/api/v1/ai/key")}
_LEGACY_GENERATION = {
    '/api/v1/ai/chat', '/api/v1/ai/chat/stream', '/api/v1/ai/mistake-extract', '/api/v1/ai/models',
}


def require_user_settlement():
    # BILL-D01 / R0-12: only the commerce reservation and settlement path may open this gate.
    raise ApiError(409, BILLING_BLOCKED_CODE, '平台模型计量与结算尚未启用')


def guard_legacy_generation(request: Request, db=Depends(get_db)):
    path = request.scope['route'].path
    if (request.method, path) in _LEGACY_CREDENTIAL_WRITES:
        get_current_user(request, db)
        raise ApiError(403, 40321, '普通 AI 入口只使用平台发布且授权的模型')
    if path in _LEGACY_GENERATION and request.method == 'POST':
        get_current_user(request, db)
        require_user_settlement()


def user_catalog(db, user_id):
    return {
        **ai_model_governance.catalog(db, user_id),
        'chat_available': BILLING_READY,
        'blocked_code': BILLING_BLOCKED_CODE,
        'personal_api_enabled': False,
    }
