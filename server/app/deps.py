import jwt
from fastapi import Depends, Request
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError

from .errors import ApiError
from .models import Audit, User
from .time import utcnow


def get_db(request: Request):
    db = request.app.state.session_factory()
    db.info["settings"] = request.app.state.settings
    try:
        yield db
    finally:
        db.close()


def clock(_request: Request):
    return utcnow()


def decode(request: Request, token: str, kind: str):
    settings = request.app.state.settings
    try:
        data = jwt.decode(
            token,
            request.app.state.secret,
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            algorithms=["HS256"],
        )
    except ExpiredSignatureError:
        raise ApiError(401, 40102, "登录已过期") from None
    except InvalidTokenError:
        raise ApiError(401, 40101, "请先登录") from None
    for key in ("exp", "iat", "sub", "jti", "kind", "ver"):
        if key not in data:
            raise ApiError(401, 40101, "请先登录")
    if data.get("kind") != kind:
        raise ApiError(401, 40101, "请先登录")
    return data


def get_current_user(request: Request, db=Depends(get_db)):
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        raise ApiError(401, 40101, "请先登录")
    data = decode(request, header[7:], "access")
    user = db.get(User, int(data["sub"]))
    if not user or user.token_version != data.get("ver") or user.status in ("banned", "deleted"):
        raise ApiError(401, 40101, "请重新登录")
    from .services.session_security import require_active_session

    require_active_session(request, db, data)
    request.state.actor_id = user.id
    return user


def get_admin(user=Depends(get_current_user)):
    if user.role != "admin":
        raise ApiError(403, 40301, "需要管理员权限")
    return user


def require_enabled_feature(feature):
    def check(request: Request):
        if feature not in request.app.state.settings.enabled_features:
            raise ApiError(403, 40310, "该功能暂未开放")

    return check


def audit(db, request: Request, action: str, user_id=None, detail=""):
    """只往当前事务加审计行，不 commit。

    调用方必须让审计与业务写入同事务落库：业务在路由内完成的，audit 后
    db.commit()；业务在服务层 commit 的，把 audit 包成 before_commit 回调
    传给服务（服务在 commit 前以结果为参调用），禁止服务 commit 后再
    audit 且不 commit——那会随会话关闭回滚丢失。
    """
    db.add(
        Audit(
            actor_id=getattr(request.state, "actor_id", None),
            user_id=user_id,
            action=action,
            ip=request.client.host if request.client else "",
            user_agent=request.headers.get("user-agent", "")[:300],
            detail=detail,
        )
    )
