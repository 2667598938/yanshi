from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException


class ApiError(Exception):
    def __init__(self, status, code, message, detail="", data=None):
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail
        self.data = data


def ok(data=None):
    return {"code": 0, "message": "ok", "data": data}


def is_database_locked(exc):
    """判断异常是否为 SQLite busy/locked（含 BUSY_SNAPSHOT）。"""
    orig = getattr(exc, "orig", None) or exc
    code = getattr(orig, "sqlite_errorcode", None)
    if code is not None:
        # SQLITE_BUSY=5, SQLITE_LOCKED=6（含扩展码如 BUSY_SNAPSHOT=517）
        return code & 0xFF in (5, 6)
    message = str(orig).lower()
    return "database is locked" in message or "database table is locked" in message


def install_errors(app):
    @app.exception_handler(ApiError)
    async def api_error(_, exc):
        return JSONResponse(
            status_code=exc.status,
            content={
                "code": exc.code,
                "message": exc.message,
                "detail": exc.detail,
                "data": exc.data,
            },
        )

    # 写锁竞争兜底：busy_timeout 等待后仍 locked 时给明确 503，
    # 而不是裸 500；客户端可按 Retry-After 重试（写路径均幂等或有状态校验）。
    @app.exception_handler(OperationalError)
    async def database_locked(_, exc):
        if not is_database_locked(exc):
            raise exc
        return JSONResponse(
            status_code=503,
            headers={"Retry-After": "1"},
            content={
                "code": 50301,
                "message": "系统繁忙，请稍后重试",
                "detail": "database is locked",
                "data": None,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        # 不回显输入值：校验可能涉及密码/令牌
        detail = "; ".join(
            ".".join(str(x) for x in e["loc"]) + ": " + e["type"] for e in exc.errors()
        )
        return JSONResponse(
            status_code=400,
            content={"code": 40001, "message": "参数校验失败", "detail": detail, "data": None},
        )

    @app.exception_handler(HTTPException)
    async def http_error(_, exc):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": 40401 if exc.status_code == 404 else 40001,
                "message": "资源不存在" if exc.status_code == 404 else "请求不支持",
                "detail": "",
                "data": None,
            },
        )


def page(items, total, number, size):
    return {
        "items": items,
        "total": total,
        "page": number,
        "page_size": size,
        "has_more": number * size < total,
    }
