"""Primary-admin authorization for AI provisioning and credential changes."""

import base64
import hmac
from time import time

from fastapi import Depends, Request

from ..deps import get_admin
from ..errors import ApiError


_TOTP_STEP_SECONDS = 30
_TOTP_SKEW_STEPS = 1
_TOTP_REPLAY_TTL = _TOTP_STEP_SECONDS * (2 * _TOTP_SKEW_STEPS + 1)


def get_ai_owner(request: Request, admin=Depends(get_admin)):
    settings = request.app.state.settings
    if (
        admin.status != "active"
        or not settings.admin_email
        or admin.email.casefold() != settings.admin_email.casefold()
    ):
        raise ApiError(403, 40301, "需要主管理员权限")
    return admin


def _totp_key(secret: str | None) -> bytes:
    if not secret:
        return b""
    try:
        key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    except ValueError:
        return b""
    return key if len(key) >= 20 else b""


def _totp_code(key: bytes, step: int) -> str:
    digest = hmac.digest(key, step.to_bytes(8, "big"), "sha1")
    offset = digest[-1] & 0x0F
    number = int.from_bytes(digest[offset : offset + 4], "big") & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def require_ai_owner_step_up(request: Request, owner=Depends(get_ai_owner)):
    settings = request.app.state.settings
    key = _totp_key(settings.ai_owner_totp_secret)
    if not key:
        raise ApiError(403, 40301, "主管理员二次验证失败")

    store = request.app.state.transient
    actor_key = f"ai-owner-totp:{owner.id}"
    store.limit(f"{actor_key}:attempts", 6, 60)
    proofs = request.headers.getlist("X-AI-Owner-TOTP")
    proof = proofs[0] if len(proofs) == 1 else ""
    if len(proof) != 6 or not proof.isascii() or not proof.isdecimal():
        raise ApiError(403, 40301, "主管理员二次验证失败")

    current_step = int(time()) // _TOTP_STEP_SECONDS
    earliest_step = max(0, current_step - _TOTP_SKEW_STEPS)
    for step in range(current_step + _TOTP_SKEW_STEPS, earliest_step - 1, -1):
        if hmac.compare_digest(proof, _totp_code(key, step)):
            if store.set_once(f"{actor_key}:step:{step}", "1", _TOTP_REPLAY_TTL):
                return owner
            break

    raise ApiError(403, 40301, "主管理员二次验证失败")
