"""功能授权：VIP 或审批通过的 user_feature_grants 才是唯一事实源。"""

from sqlalchemy import select, update

from ..errors import ApiError
from ..models import FeatureRequest, UserFeatureGrant
from ..time import utcnow


def is_vip(user) -> bool:
    """VIP 是否有效：按 vip_until 到期时间判断，过期即非 VIP。

    历史永久 VIP（vip_permanent=True，P5 前发放）仍判为有效，但这是显式
    的过渡态：见 services/billing.py——标记为待管理员确认的 legacy，
    新发永久已停售，兑换/发放会把它转为有到期时间的 VIP。
    """
    return bool(
        user is not None and (user.vip_permanent or (user.vip_until and user.vip_until > utcnow()))
    )


def is_legacy_permanent(user) -> bool:
    """是否为 P5 前发放的历史永久 VIP（待管理员确认转期）。"""
    return bool(user is not None and getattr(user, "vip_permanent", False))


def has_feature(db, user, feature: str) -> bool:
    if is_vip(user):
        return True
    if user is None:
        return False
    row = db.scalar(
        select(UserFeatureGrant).where(
            UserFeatureGrant.user_id == user.id,
            UserFeatureGrant.feature == feature,
            UserFeatureGrant.revoked_at.is_(None),
        )
    )
    return row is not None


def require_feature(db, user, feature: str, message: str = "该功能需要 VIP 或审批授权"):
    if not has_feature(db, user, feature):
        raise ApiError(403, 40301, message)


def grant_feature(db, user_id: int, feature: str, admin_id=None, request_id=None):
    row = db.scalar(
        select(UserFeatureGrant).where(
            UserFeatureGrant.user_id == user_id, UserFeatureGrant.feature == feature
        )
    )
    if row is None:
        db.add(
            UserFeatureGrant(
                user_id=user_id,
                feature=feature,
                granted_by=admin_id,
                source_request_id=request_id,
                granted_at=utcnow(),
            )
        )
    else:
        row.revoked_at = None
        row.granted_by = admin_id
        row.source_request_id = request_id
        row.granted_at = utcnow()


def revoke_feature(db, user_id: int, feature: str, request_id=None):
    row = db.scalar(
        select(UserFeatureGrant).where(
            UserFeatureGrant.user_id == user_id,
            UserFeatureGrant.feature == feature,
            UserFeatureGrant.revoked_at.is_(None),
        )
    )
    if row is not None and (request_id is None or row.source_request_id == request_id):
        row.revoked_at = utcnow()


def revoke_vip_feature_requests(db, user_id: int) -> int:
    """VIP 到期时撤销 VIP 免审申请及其授权行；返回撤销的申请+授权行数。

    只动 approval_source='vip' 的申请所来源的 UserFeatureGrant
    （含此前只撤申请、授权行残留的历史行）；单独审批（manual）与
    营销发放（source_request_id 为空）的授权按其有效状态保留。
    调用方负责 commit。
    """
    vip_request_ids = select(FeatureRequest.id).where(
        FeatureRequest.user_id == user_id,
        FeatureRequest.approval_source == "vip",
    )
    grants = db.execute(
        update(UserFeatureGrant)
        .where(
            UserFeatureGrant.user_id == user_id,
            UserFeatureGrant.source_request_id.in_(vip_request_ids),
            UserFeatureGrant.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    ).rowcount
    requests = db.execute(
        update(FeatureRequest)
        .where(
            FeatureRequest.user_id == user_id,
            FeatureRequest.approval_source == "vip",
            FeatureRequest.status == "approved",
        )
        .values(status="revoked", active_key=None)
    ).rowcount
    return grants + requests
