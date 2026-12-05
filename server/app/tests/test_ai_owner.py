import base64
from types import SimpleNamespace

import pytest
from starlette.requests import Request

from app.errors import ApiError
from app.services import ai_owner


_SECRET = base64.b32encode(b"12345678901234567890").decode("ascii")
_OWNER = SimpleNamespace(id=11, email="OWNER@example.test", status="active")


class TransientStore:
    def __init__(self):
        self.counts = {}
        self.proofs = {}

    def limit(self, key, maximum, ttl):
        assert (maximum, ttl) == (6, 60)
        self.counts[key] = self.counts.get(key, 0) + 1
        if self.counts[key] > maximum:
            raise ApiError(429, 42901, "操作过于频繁")

    def set_once(self, key, value, ttl):
        if key in self.proofs:
            return False
        self.proofs[key] = (value, ttl)
        return True


def make_request(*proofs, secret=_SECRET, store=None):
    settings = SimpleNamespace(
        admin_email="owner@example.test", ai_owner_totp_secret=secret
    )
    state = SimpleNamespace(settings=settings, transient=store or TransientStore())
    return Request(
        {
            "type": "http",
            "app": SimpleNamespace(state=state),
            "headers": [(b"x-ai-owner-totp", proof.encode("latin1")) for proof in proofs],
        }
    )


def test_only_active_configured_primary_admin_is_owner():
    request = make_request()
    assert ai_owner.get_ai_owner(request, _OWNER) is _OWNER
    for email, status in [("other@example.test", "active"), (_OWNER.email, "banned")]:
        with pytest.raises(ApiError, match="需要主管理员权限"):
            ai_owner.get_ai_owner(request, SimpleNamespace(email=email, status=status))


@pytest.mark.parametrize("secret", ["", None, "invalid!", "MZXW6==="])
def test_totp_missing_malformed_or_short_secret_fails_closed(monkeypatch, secret):
    monkeypatch.setattr(ai_owner, "time", lambda: 59)
    with pytest.raises(ApiError, match="主管理员二次验证失败"):
        ai_owner.require_ai_owner_step_up(make_request("287082", secret=secret), _OWNER)


@pytest.mark.parametrize("proof", ["755224", "287082", "359152"])
def test_totp_accepts_rfc_codes_within_one_step(monkeypatch, proof):
    monkeypatch.setattr(ai_owner, "time", lambda: 59)
    assert ai_owner.require_ai_owner_step_up(make_request(proof), _OWNER) is _OWNER


@pytest.mark.parametrize("proofs", [(), ("969429",), ("287082", "287082"), ("¹12345",)])
def test_invalid_or_outside_window_proofs_fail(monkeypatch, proofs):
    monkeypatch.setattr(ai_owner, "time", lambda: 59)
    request = make_request(*proofs)
    with pytest.raises(ApiError, match="主管理员二次验证失败"):
        ai_owner.require_ai_owner_step_up(request, _OWNER)
    assert request.app.state.transient.proofs == {}


def test_totp_replay_is_rejected_after_clock_advances(monkeypatch):
    store = TransientStore()
    monkeypatch.setattr(ai_owner, "time", lambda: 30)
    assert ai_owner.require_ai_owner_step_up(make_request("359152", store=store), _OWNER) is _OWNER
    assert store.proofs == {"ai-owner-totp:11:step:2": ("1", 90)}

    monkeypatch.setattr(ai_owner, "time", lambda: 119)
    with pytest.raises(ApiError, match="主管理员二次验证失败"):
        ai_owner.require_ai_owner_step_up(make_request("359152", store=store), _OWNER)
    assert ai_owner.require_ai_owner_step_up(make_request("969429", store=store), _OWNER) is _OWNER


def test_totp_limits_attempts_by_actor_before_verifying(monkeypatch):
    monkeypatch.setattr(ai_owner, "time", lambda: 59)
    store = TransientStore()
    for _ in range(6):
        with pytest.raises(ApiError, match="主管理员二次验证失败"):
            ai_owner.require_ai_owner_step_up(make_request(store=store), _OWNER)
    with pytest.raises(ApiError, match="操作过于频繁"):
        ai_owner.require_ai_owner_step_up(make_request("287082", store=store), _OWNER)
    assert store.counts == {"ai-owner-totp:11:attempts": 7}
    assert store.proofs == {}
