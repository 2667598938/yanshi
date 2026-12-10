import asyncio
import logging
import re
import secrets
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import BASE_DIR, Settings, validate_production_invariants
from .database import make_database
from .errors import install_errors, ok
from .routers import (
    admin,
    ai,
    ai_admin,
    appearance,
    attachments,
    auth,
    commerce,
    error_types,
    events,
    group,
    group_admission,
    help,
    inspirations,
    marketing,
    messages,
    notice,
    oauth,
    operations,
    phone,
    posts,
    public,
    resource_review,
    resources,
    room,
    room_media,
    rooms,
    schools,
    segments,
    support,
    sync,
    time_nodes,
    timer,
    v3,
    vip,
)
from .services import ai_gateway, ai_key, ai_wallet
from .services.persistent_transient import PersistentTransientStore


def resolve_secret(settings: Settings) -> str:
    if settings.jwt_secret:
        return settings.jwt_secret
    if settings.environment == "production":
        raise RuntimeError("生产环境必须设置 JWT_SECRET")
    key_path = BASE_DIR / "data" / "jwt.key"
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if not key_path.exists():
        key_path.write_text(secrets.token_hex(48), encoding="utf-8")
    return key_path.read_text(encoding="utf-8").strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def maintenance_loop():
        from .services.maintenance import run_maintenance

        while True:
            try:
                await asyncio.to_thread(
                    run_maintenance,
                    app.state.session_factory,
                    app.state.settings,
                    app.state.secret,
                )
            except Exception:
                logging.getLogger("yanshi.maintenance").exception("Maintenance cycle failed")
            if app.state.settings.ai_isolated_wallet_ready:
                try:
                    await asyncio.to_thread(ai_wallet.sweep_expired, app.state.session_factory)
                except Exception:
                    logging.getLogger("yanshi.ai_wallet").exception(
                        "Isolated AI reservation reconciliation failed"
                    )
            await asyncio.sleep(30)

    job = asyncio.create_task(maintenance_loop())
    try:
        yield
    finally:
        job.cancel()
        with suppress(asyncio.CancelledError):
            await job


def acquire_single_worker_lock(settings: Settings):
    """生产 SQLite 单 worker 假设的启动检查。

    维护循环、进程内状态等都假设只有一个 api 进程；`--scale api=2` 或
    手动再起一个容器会打破该假设。生产 + SQLite 文件库时在数据库同目录
    取排他文件锁（共享数据卷的第二个进程必然撞锁），拿不到即拒绝启动。
    锁随进程退出由 OS 释放，崩溃/重启不会留下死锁。非生产、非 SQLite
    文件库（如 PostgreSQL/内存库）不加锁。返回需保活的文件对象或 None。
    """
    if settings.environment != "production" or not settings.is_sqlite:
        return None
    if ":memory:" in settings.database_url:
        return None
    try:
        import fcntl
    except ImportError:  # 非 POSIX 平台无 flock，生产部署为 Linux 容器
        return None
    from pathlib import Path

    db_path = Path(settings.database_url.removeprefix("sqlite:///"))
    lock_path = db_path.parent / ".yanshi-api.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise RuntimeError(
            "已有 api 进程持有单 worker 锁（SQLite 部署只允许一个 api 实例，"
            "不要 --scale api=2 或重复启动容器）"
        ) from None
    return handle


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    ai_key.validate_production_secret(settings)
    validate_production_invariants(settings)
    engine, sessions = make_database(settings.database_url)
    app = FastAPI(
        title="研时 API",
        version="0.3.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = settings
    app.state.single_worker_lock = acquire_single_worker_lock(settings)
    app.state.engine = engine
    app.state.session_factory = sessions
    app.state.secret = resolve_secret(settings)
    app.state.transient = PersistentTransientStore(
        sessions, settings.ai_key_enc_secret or app.state.secret
    )

    install_errors(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(self), geolocation=()"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready():
        from .services.readiness import database_ready

        healthy = database_ready(app.state.engine)
        return JSONResponse(
            {"status": "ready" if healthy else "not_ready"},
            status_code=200 if healthy else 503,
        )

    @app.get("/health/version")
    def build_version():
        try:
            revision = (BASE_DIR / ".release-revision").read_text(encoding="ascii").strip()
        except (OSError, UnicodeError):
            revision = ""
        sha = revision if re.fullmatch(r"[0-9a-f]{40}", revision) else None
        return JSONResponse({"source_sha": sha}, headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/ping")
    def ping():
        return ok({"site": "研时", "version": "0.3.0"})

    app.include_router(group_admission.router)
    app.include_router(help.router)
    app.include_router(segments.router)
    app.include_router(v3.router)
    app.include_router(timer.router)
    app.include_router(public.router)
    app.include_router(auth.router)
    app.include_router(room_media.router)
    app.include_router(oauth.router)
    app.include_router(phone.router)
    app.include_router(group.router)
    app.include_router(time_nodes.router)
    app.include_router(sync.router)
    app.include_router(room.router)
    app.include_router(rooms.router)
    app.include_router(attachments.router)
    app.include_router(schools.router)
    if settings.ai_isolated_wallet_ready:
        app.include_router(ai_admin.wallet_cancel_router)
    app.include_router(ai.router, dependencies=[Depends(ai_gateway.guard_legacy_generation)])
    app.include_router(ai_admin.catalog_router)
    app.include_router(ai_admin.router)
    app.include_router(error_types.router)
    app.include_router(vip.router)
    app.include_router(commerce.router)
    app.include_router(marketing.router)
    app.include_router(notice.router)
    app.include_router(appearance.public_router)
    app.include_router(appearance.admin_router)
    app.include_router(events.router)
    app.include_router(operations.router)
    app.include_router(support.router)
    app.include_router(messages.router)
    app.include_router(resources.router)
    app.include_router(resource_review.router)
    app.include_router(posts.router)
    app.include_router(inspirations.router)
    app.include_router(admin.router)
    return app


app = create_app()
