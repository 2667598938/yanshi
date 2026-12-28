import asyncio
import logging
import re
import secrets
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.infra.routes import attachments
from app.infra.services.persistent_transient import PersistentTransientStore
from app.infra.services.restore_isolation import local_settings
from app.modules.account.routes import auth, oauth, phone, recovery
from app.modules.admin.routes import admin
from app.modules.ai.routes import ai, ai_admin
from app.modules.ai.services import ai_gateway, ai_key, ai_wallet
from app.modules.commerce.routes import commerce, vip
from app.modules.community.routes import inspirations, posts, resource_review, resources
from app.modules.notifications.routes import events, messages, notice
from app.modules.operations.routes import appearance, marketing, operations, public, segments
from app.modules.rooms.routes import group, group_admission, room, room_media, rooms
from app.modules.schools.routes import schools
from app.modules.study.routes import error_types, time_nodes, timer, v3
from app.modules.support.routes import help, support
from app.modules.sync.routes import sync

from .config import BASE_DIR, Settings
from .database import make_database
from .errors import install_errors, ok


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
    from app.modules.account.services.privileged_policy import activate

    await asyncio.to_thread(activate, app.state)

    if app.state.settings.ai_isolated_wallet_ready:
        from app.modules.ai.services.ai_litellm import adapters

        await asyncio.to_thread(adapters)

    async def maintenance_loop():
        from app.infra.services.maintenance import run_maintenance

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


def _omit_access_query(record: logging.LogRecord) -> bool:
    # Uvicorn's access formatter uses (address, method, path, protocol, status).
    # EventSource tickets and login redirects must never appear in the logged path.
    args = record.args
    if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
        record.args = (*args[:2], args[2].partition("?")[0], *args[3:])
    return True


def create_app(settings: Settings | None = None) -> FastAPI:
    logging.getLogger("uvicorn.access").addFilter(_omit_access_query)
    settings = local_settings(settings or Settings())
    ai_key.validate_production_secret(settings)
    engine, sessions = make_database(settings.database_url)
    app = FastAPI(
        title="研时 API",
        version="0.3.0",
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.state.settings = settings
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
        from app.infra.services.readiness import database_ready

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
    app.include_router(recovery.router)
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
