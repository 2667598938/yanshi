"""网站装修配置校验与版本发布。"""

import re

from sqlalchemy import func, select

from ..errors import ApiError
from ..models.appearance import SiteThemeVersion
from ..time import utcnow
from .attachments import embedded_keys, require_images

DEFAULT_CONFIG = {
    "brand_name": "Unbound",
    "tagline": "每一份坚持，都在靠近理想。",
    "nav_subtitle": "沉潜一日，功不唐捐",
    "hero_title": "沉潜一日，功不唐捐。",
    "hero_subtitle": "把今天过成一块安静的石头，专注、记录、复盘，然后继续向前。",
    "hero_image_url": "",
    "hero_cta_label": "开始一次专注",
    "hero_cta_path": "/focus",
    "primary_color": "#2866d2",
    "accent_color": "#8b5cf6",
    "background_color": "#f5f7fb",
    "wash_color": "#e7efff",
    "footer_text": "Unbound · 专注每一天",
    "show_home_hero": False,
}
FIELDS = set(DEFAULT_CONFIG)
COLOR_FIELDS = {"primary_color", "accent_color", "background_color", "wash_color"}
TEXT_LIMITS = {
    "brand_name": 30,
    "tagline": 60,
    "nav_subtitle": 40,
    "hero_title": 80,
    "hero_subtitle": 200,
    "hero_image_url": 500,
    "hero_cta_label": 20,
    "hero_cta_path": 120,
    "footer_text": 200,
}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def _text(raw, key):
    value = raw.get(key, DEFAULT_CONFIG[key])
    if not isinstance(value, str):
        raise ApiError(400, 40001, f"{key} 必须是文本")
    value = value.strip()
    if key == "brand_name" and not value:
        raise ApiError(400, 40001, "站点名称不能为空")
    if len(value) > TEXT_LIMITS[key]:
        raise ApiError(400, 40001, f"{key} 不能超过 {TEXT_LIMITS[key]} 个字符")
    return value


def normalize_config(raw):
    if not isinstance(raw, dict):
        raise ApiError(400, 40001, "装修配置必须是对象")
    unknown = set(raw) - FIELDS
    if unknown:
        raise ApiError(400, 40001, "不支持的装修字段：" + "、".join(sorted(unknown)))
    config = {}
    for key in TEXT_LIMITS:
        config[key] = _text(raw, key)
    for key in COLOR_FIELDS:
        value = raw.get(key, DEFAULT_CONFIG[key])
        if not isinstance(value, str) or not HEX.match(value):
            raise ApiError(400, 40001, f"{key} 必须是 #RRGGBB 颜色")
        config[key] = value.lower()
    show = raw.get("show_home_hero", DEFAULT_CONFIG["show_home_hero"])
    if not isinstance(show, bool):
        raise ApiError(400, 40001, "show_home_hero 必须是布尔值")
    config["show_home_hero"] = show
    image = config["hero_image_url"]
    if image and not (image.startswith("https://") or image.startswith("/")):
        raise ApiError(400, 40001, "首页主图必须使用 https 地址或站内路径")
    cta = config["hero_cta_path"]
    if cta and (not cta.startswith("/") or cta.startswith("//")):
        raise ApiError(400, 40001, "首页按钮路径必须是站内路径")
    return config


def _payload(row):
    return {
        "id": row.id,
        "version": row.version,
        "name": row.name,
        "status": row.status,
        "config": dict(row.config or {}),
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "published_at": row.published_at.isoformat() if row.published_at else None,
    }


def current(db):
    return db.scalar(
        select(SiteThemeVersion)
        .where(SiteThemeVersion.status == "published")
        .order_by(SiteThemeVersion.version.desc())
        .limit(1)
    )


def public_payload(db):
    row = current(db)
    if row:
        return {
            "version": row.version,
            "config": dict(row.config or {}),
            "published_at": row.published_at.isoformat() if row.published_at else None,
            "is_default": False,
        }
    return {
        "version": 0,
        "config": dict(DEFAULT_CONFIG),
        "published_at": None,
        "is_default": True,
    }


def list_versions(db):
    rows = db.scalars(select(SiteThemeVersion).order_by(SiteThemeVersion.version.desc())).all()
    current_row = current(db)
    return {
        "current_version": current_row.version if current_row else 0,
        "versions": [
            {**_payload(row), "is_current": bool(current_row and row.id == current_row.id)}
            for row in rows
        ],
    }


def _next_version(db):
    return int(db.scalar(select(func.max(SiteThemeVersion.version))) or 0) + 1


def _checked_config(db, raw):
    config = normalize_config(raw)
    require_images(db, embedded_keys(config["hero_image_url"]), {"ops"})
    return config


def create(db, name, config, admin_id):
    config = _checked_config(db, config)
    version = _next_version(db)
    row = SiteThemeVersion(
        version=version,
        name=(name or f"装修 v{version}").strip()[:60] or "未命名装修",
        status="draft",
        config=config,
        created_by=admin_id,
    )
    db.add(row)
    db.flush()
    return _payload(row)


def patch(db, row, name, config):
    if row.status != "draft":
        raise ApiError(409, 40901, "已发布版本不能直接编辑，请新建草稿")
    if name is not None:
        clean = name.strip()
        if not clean or len(clean) > 60:
            raise ApiError(400, 40001, "版本名称需要 1-60 个字符")
        row.name = clean
    if config is not None:
        row.config = _checked_config(db, config)
    db.flush()
    return _payload(row)


def publish(db, row):
    if row.status != "draft":
        raise ApiError(409, 40901, "只有草稿可以发布")
    rows = db.scalars(select(SiteThemeVersion).where(SiteThemeVersion.status == "published")).all()
    for old in rows:
        old.status = "archived"
    row.status = "published"
    row.published_at = utcnow()
    db.flush()
    return _payload(row)


def rollback(db, source, admin_id):
    if source.status == "draft":
        raise ApiError(409, 40901, "草稿不能作为回滚源，请先发布或选择历史版本")
    config = _checked_config(db, dict(source.config or {}))
    rows = db.scalars(select(SiteThemeVersion).where(SiteThemeVersion.status == "published")).all()
    for old in rows:
        old.status = "archived"
    row = SiteThemeVersion(
        version=_next_version(db),
        name=f"回滚至 v{source.version}",
        status="published",
        config=config,
        created_by=admin_id,
        published_at=utcnow(),
    )
    db.add(row)
    db.flush()
    return _payload(row)
