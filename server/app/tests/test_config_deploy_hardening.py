"""配置/部署/迁移加固回归：ENVIRONMENT 校验、生产不变量、单 worker 锁、
seed 幂等、迁移坏数据防御。全部使用隔离临时库。"""

import json
from pathlib import Path

import pytest
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import select, text

from alembic import command
from app.config import Settings, validate_production_invariants
from app.database import Base, make_database
from app.main import create_app
from app.models import CommerceProduct, User
from app.models import Config as DbConfig
from app.seed import seed
from app.services.security import set_refresh_cookie

REPO = Path(__file__).resolve().parents[3]
SERVER = Path(__file__).resolve().parents[2]

STRONG_JWT = "j" * 64
STRONG_AI = "a" * 64


def prod_settings(tmp_path, **overrides):
    values = {
        "_env_file": None,
        "environment": "production",
        "database_url": "sqlite:///" + (tmp_path / "prod.sqlite").as_posix(),
        "jwt_secret": STRONG_JWT,
        "ai_key_enc_secret": STRONG_AI,
        "mail_console": False,
        "public_origin": "https://example.com",
        "cors_origins": "https://example.com",
    }
    values.update(overrides)
    return Settings(**values)


# --- 10+12 ENVIRONMENT 与生产不变量 -------------------------------------


@pytest.mark.parametrize("bad", ["prodution", "prod", "staging", "", "production2"])
def test_environment_typo_fails_fast(bad):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment=bad)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("development", "development"), ("test", "test"), (" Production ", "production")],
)
def test_environment_valid_values_and_normalization(raw, expected):
    assert Settings(_env_file=None, environment=raw).environment == expected


def test_commerce_payment_mode_typo_fails_fast():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, commerce_payment_mode="sandboz")


def test_production_invariants_accept_valid_config(tmp_path):
    validate_production_invariants(prod_settings(tmp_path))


def test_production_invariants_skip_non_production():
    validate_production_invariants(Settings(_env_file=None, environment="development"))
    validate_production_invariants(Settings(_env_file=None, environment="test"))


@pytest.mark.parametrize(
    "overrides",
    [
        {"jwt_secret": "short"},
        {"jwt_secret": "REPLACE_WITH_A_LONG_RANDOM_VALUE_0123456789abcdef"},
        {"ai_key_enc_secret": "short"},
        {"ai_key_enc_secret": STRONG_JWT},
        {"mail_console": True},
        {"public_origin": "http://example.com"},
        {"cors_origins": "https://example.com,http://localhost:5173"},
        {"commerce_payment_mode": "sandbox"},
        {"ai_allow_private_hosts": True},
        {"sms_provider": "console"},
    ],
)
def test_production_invariants_reject_dangerous_config(tmp_path, overrides):
    with pytest.raises(RuntimeError, match="生产配置不变量"):
        validate_production_invariants(prod_settings(tmp_path, **overrides))


def test_create_app_rejects_weak_production_config(tmp_path):
    with pytest.raises(RuntimeError, match="生产配置不变量"):
        create_app(prod_settings(tmp_path, jwt_secret="weak"))


def test_refresh_cookie_secure_in_production(tmp_path):
    captured = {}

    class FakeResponse:
        def set_cookie(self, **kwargs):
            captured.update(kwargs)

    set_refresh_cookie(FakeResponse(), "token", prod_settings(tmp_path))
    assert captured["secure"] is True
    assert captured["httponly"] is True


# --- 14 单 worker 锁 ------------------------------------------------------


def test_production_sqlite_single_worker_lock(tmp_path):
    settings = prod_settings(tmp_path)
    app = create_app(settings)
    try:
        with pytest.raises(RuntimeError, match="单 worker"):
            create_app(prod_settings(tmp_path))
    finally:
        app.state.single_worker_lock.close()
        app.state.engine.dispose()
    # 锁释放后可重新启动（重启不留死锁）。
    app2 = create_app(prod_settings(tmp_path))
    app2.state.single_worker_lock.close()
    app2.state.engine.dispose()


def test_compose_locks_single_api_instance():
    for path in ("deploy/aliyun/compose.yaml", "deploy/azure/compose.yaml"):
        text_content = (REPO / path).read_text(encoding="utf-8")
        assert "container_name: yanshi-api" in text_content
        assert "replicas: 1" in text_content


# --- 11 seed 幂等 ---------------------------------------------------------


def test_seed_rerun_preserves_operator_data_and_restores_missing(tmp_path):
    url = "sqlite:///" + (tmp_path / "seed.sqlite").as_posix()
    engine, sessions = make_database(url)
    Base.metadata.create_all(bind=engine)
    settings = Settings(
        _env_file=None,
        database_url=url,
        admin_email="admin@test.com",
        admin_password="AdminPass2028",
    )
    with sessions() as db:
        seed(db, settings, echo=lambda *a: None)
        admin_hash = db.scalar(select(User.password_hash))
        # 运营改动：配置值、SKU 价格；并删掉一个 SKU 与一个配置键模拟新版本新增。
        db.get(DbConfig, "site_name").config_value = json.dumps("运营站名")
        product = db.scalar(select(CommerceProduct).where(CommerceProduct.sku == "vip_monthly"))
        product.price_cents = 12345
        product.active = 0
        db.delete(db.scalar(select(CommerceProduct).where(CommerceProduct.sku == "vip_yearly")))
        db.delete(db.get(DbConfig, "exam_year"))
        db.commit()

        seed(db, settings, echo=lambda *a: None)

        assert db.scalar(select(User.password_hash)) == admin_hash  # 不重置管理员密码
        assert json.loads(db.get(DbConfig, "site_name").config_value) == "运营站名"
        product = db.scalar(select(CommerceProduct).where(CommerceProduct.sku == "vip_monthly"))
        assert (product.price_cents, product.active) == (12345, 0)  # 不覆盖价格/上下架
        assert db.scalar(
            select(CommerceProduct).where(CommerceProduct.sku == "vip_yearly")
        )  # 补齐缺失 SKU
        assert db.get(DbConfig, "exam_year") is not None  # 补齐缺失配置键
        assert len(db.scalars(select(User)).all()) == 1  # 不重复建管理员
    engine.dispose()


def test_deploy_script_seeds_on_every_release():
    script = (REPO / "deploy/aliyun/deploy.sh").read_text(encoding="utf-8")
    assert "needs_seed" not in script
    assert "python -m app.seed --quiet" in script


# --- 13 迁移坏数据防御 ----------------------------------------------------


def _alembic_config(url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(SERVER / "alembic.ini"))
    config.set_main_option("script_location", str(SERVER / "alembic"))
    return config


def _seeded_head(url, monkeypatch):
    config = _alembic_config(url, monkeypatch)
    command.upgrade(config, "head")
    engine, sessions = make_database(url)
    with sessions() as db:
        seed(
            db,
            Settings(
                _env_file=None,
                database_url=url,
                admin_email="migration@test.com",
                admin_password="Migration2028",
            ),
            echo=lambda *a: None,
        )
    return config, engine, sessions


def test_migration_survives_bad_json_bodies(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "badjson.sqlite").as_posix()
    config, engine, sessions = _seeded_head(url, monkeypatch)
    command.downgrade(config, "a0c2e4f6b8d0")
    bodies = {
        "good": '{"type": "task", "id": "good"}',
        "broken": "not-json{",
        "list": "[]",
        "number": "123",
        "badtype": '{"type": 123}',
        "longtype": json.dumps({"type": "x" * 40}),
    }
    with sessions() as db:
        for record_id, body in bodies.items():
            db.execute(
                text(
                    "INSERT INTO learning_records"
                    " (user_id,id,body,revision,deleted,updated_at)"
                    " VALUES (1,:id,:body,1,0,'2026-01-01')"
                ),
                {"id": record_id, "body": body},
            )
            db.execute(
                text("INSERT INTO learning_changes (user_id,record_id,revision) VALUES (1,:id,1)"),
                {"id": record_id},
            )
        db.commit()
    # b1d3（session facts）+ c2e4（record_type 回填）都不得被坏数据崩掉。
    command.upgrade(config, "c2e4f6a8b0d2")
    with sessions() as db:
        rows = dict(db.execute(text("SELECT record_id,record_type FROM learning_changes")).all())
    assert rows["good"] == "task"
    for record_id in ("broken", "list", "number", "badtype", "longtype"):
        assert rows[record_id] is None
    command.upgrade(config, "head")
    engine.dispose()


def test_migration_dedupes_duplicate_school_keys(tmp_path, monkeypatch):
    url = "sqlite:///" + (tmp_path / "dupschool.sqlite").as_posix()
    config, engine, sessions = _seeded_head(url, monkeypatch)
    command.downgrade(config, "e8a0c2d4f6b8")
    engine.dispose()  # 避免连接池持有降级前的 schema 快照
    engine, sessions = make_database(url)
    with sessions() as db:
        # 模拟手工改库：删唯一索引后插入重复 key。
        db.execute(text("DROP INDEX ix_schools_key"))
        db.execute(
            text(
                "INSERT INTO schools"
                " (key,name,short,logo_key,album_keys,info,is_builtin,sort_order,"
                "  created_at,updated_at)"
                " SELECT key,name,short,logo_key,album_keys,info,is_builtin,sort_order,"
                "  created_at,updated_at FROM schools ORDER BY id LIMIT 1"
            )
        )
        db.commit()
        total = db.execute(text("SELECT COUNT(*) FROM schools")).scalar()
    command.upgrade(config, "f9b1d3e5a7c9")
    with sessions() as db:
        keys = db.execute(text("SELECT key FROM schools ORDER BY id")).scalars().all()
    assert len(keys) == total  # 不删数据
    assert len(set(keys)) == len(keys)  # key 已去重
    assert any("#dup" in key for key in keys)
    command.upgrade(config, "head")
    engine.dispose()
