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
    result = ai_model_governance.catalog(db, user_id)
    settings = db.info['settings']
    ready = settings.ai_isolated_wallet_ready
    if ready:
        models = [item for item in result['models']
                  if item['id'] == settings.ai_isolated_wallet_model_id and 'text' in item['capabilities']]
        result.update(models=[{**item, 'capabilities': ['text']} for item in models],
                      default_model_id=models[0]['id'] if models else None, fallback_model_id=None)
    return {
        **result,
        'chat_available': ready and bool(result['models']),
        'blocked_code': None if ready and result['models'] else BILLING_BLOCKED_CODE,
        'learning_records_opt_out': ready,
        'personal_api_enabled': False,
    }
