"""Administrative renewal receipts, committed alongside the member and outbox."""

import hashlib
from datetime import UTC, timedelta

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from ..errors import ApiError
from ..models.operations import RenewalReceipt
from ..serializers import iso
from ..time import utcnow


def receipt_payload(row):
    return {
        "request_id": row.request_id,
        "user_id": row.user_id,
        "renewed_until": iso(row.renewed_until),
    }


def read_receipt(db, actor_id, uid, request_id):
    row = db.get(RenewalReceipt, str(request_id))
    if row is None or row.actor_id != actor_id or row.user_id != uid:
        raise ApiError(404, 40401, "续期回执不存在")
    return receipt_payload(row)


def _replay(row, actor_id, uid, fingerprint):
    if (row.actor_id, row.user_id, row.fingerprint) != (actor_id, uid, fingerprint):
        raise ApiError(409, 40901, "续期请求标识已用于其他操作")
    return receipt_payload(row), False


def reserve_renewal(db, actor_id, user, body):
    """Caller holds the recipient row lock. Only the winning request may notify."""
    if (
        body.request_id is None
        or body.expected_vip_permanent is None
        or "expected_vip_until" not in body.model_fields_set
    ):
        raise ApiError(400, 40001, "请刷新会员状态并提供续期请求标识")
    if any(value is not None for value in (body.nickname, body.status, body.vip_until)):
        raise ApiError(400, 40001, "续期请单独提交")
    key = str(body.request_id)
    fingerprint = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    # A retry must still work if the current membership can no longer be extended.
    existing = db.get(RenewalReceipt, key)
    if existing is not None:
        return _replay(existing, actor_id, user.id, fingerprint)

    expected = body.expected_vip_until
    try:
        if expected is not None and expected.tzinfo:
            expected = expected.astimezone(UTC).replace(tzinfo=None)
        if expected != user.vip_until or body.expected_vip_permanent != bool(user.vip_permanent):
            raise ApiError(409, 40901, "会员状态已变化，请刷新后重新确认")
        now = utcnow()
        base = now if user.vip_permanent else max(now, user.vip_until or now)
        until = base + timedelta(days=body.vip_days or 30)
    except OverflowError:
        raise ApiError(400, 40001, "续期日期超出允许范围，请核对期限和天数") from None

    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    created = db.scalar(
        insert(RenewalReceipt)
        .values(
            request_id=key,
            actor_id=actor_id,
            user_id=user.id,
            fingerprint=fingerprint,
            renewed_until=until,
        )
        .on_conflict_do_nothing(index_elements=["request_id"])
        .returning(RenewalReceipt.request_id)
    )
    row = db.get(RenewalReceipt, key)
    if created is None:
        return _replay(row, actor_id, user.id, fingerprint)
    user.vip_permanent = False
    user.vip_until = until
    return receipt_payload(row), True
