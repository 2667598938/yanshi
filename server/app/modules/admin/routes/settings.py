import json
from datetime import date

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError

from app.deps import audit, get_admin, get_db
from app.errors import ApiError, ok
from app.models import (
    Config,
    User,
)
from app.modules.account.services.workspace import commit_workspace
from app.modules.operations.services.site_config import config_get
from app.modules.sync.services.sync import sync_write_lock
from app.time import utcnow

router = APIRouter()


CONFIG_WHITELIST = {"site_name", "exam_date", "exam_year", "registration_open"}


class ConfigInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    expected_revision: int | None = Field(default=None, ge=0)
    site_name: str | None = Field(default=None, min_length=1, max_length=60)
    exam_date: str | None = None
    exam_year: int | None = Field(default=None, ge=2000, le=2100)
    registration_open: bool | None = None

    @field_validator("exam_date")
    @classmethod
    def valid_date(cls, value):
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("invalid date")
        return value


def config_payload(db):
    return {
        "revision": config_get(db, "admin_config_revision", 0),
        "values": {
            k: config_get(
                db,
                k,
                {
                    "site_name": "研时",
                    "exam_date": "2027-12-25",
                    "exam_year": 2028,
                    "registration_open": False,
                }[k],
            )
            for k in CONFIG_WHITELIST
        },
    }


@router.get("/config")
def get_config(request: Request, db=Depends(get_db)):
    return ok(
        {
            **config_payload(db),
            "auth_password_only": request.app.state.settings.auth_password_only,
        }
    )


@router.put("/config")
def update_config(
    body: ConfigInput, request: Request, db=Depends(get_db), admin=Depends(get_admin)
):
    if request.app.state.settings.auth_password_only and body.registration_open is True:
        raise ApiError(403, 40301, "内测期间仅支持账号密码登录，账号请由管理员创建")
    settings = request.app.state.settings
    if (
        settings.environment == "production"
        and body.registration_open is True
        and not (settings.smtp_host and settings.smtp_user and settings.smtp_password)
    ):
        raise ApiError(400, 40001, "请先配置SMTP再开放注册")
    with sync_write_lock:
        db.scalar(select(User).where(User.id == admin.id).with_for_update())
        current = config_payload(db)
        revision = current["revision"]
        if body.expected_revision is not None and body.expected_revision != revision:
            raise ApiError(
                409,
                40902,
                "配置已修改，请比较当前配置后重试",
                data={"current": current},
            )
        changed = body.model_dump(exclude_none=True, exclude={"expected_revision"})
        if not changed:
            raise ApiError(400, 40001, "没有可更新的配置项")
        token = db.get(Config, "admin_config_revision")
        if token:
            updated = db.execute(
                sa_update(Config)
                .where(
                    Config.config_key == "admin_config_revision",
                    Config.config_value == token.config_value,
                )
                .values(config_value=json.dumps(revision + 1))
            ).rowcount
            if not updated:
                db.rollback()
                raise ApiError(409, 40902, "配置已变化，请重试")
        else:
            db.add(
                Config(
                    config_key="admin_config_revision",
                    config_value=json.dumps(revision + 1),
                    updated_by=admin.id,
                )
            )
        for key, value in changed.items():
            row = db.get(Config, key)
            if not row:
                row = Config(config_key=key, config_value="null")
                db.add(row)
            row.config_value = json.dumps(value, ensure_ascii=False)
            row.updated_by = admin.id
            row.updated_at = utcnow()
        audit(
            db,
            request,
            "admin.update_config",
            detail=json.dumps(
                {
                    "before": current["values"],
                    "changes": changed,
                    "revision": revision + 1,
                },
                ensure_ascii=False,
            ),
        )
        try:
            commit_workspace(db, request)
        except IntegrityError:
            db.rollback()
            raise ApiError(409, 40902, "配置已被其他请求修改，请刷新比较") from None
        return ok({**changed, "revision": revision + 1})
