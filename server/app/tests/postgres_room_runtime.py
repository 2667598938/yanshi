"""Disposable copies of the migrated database created by the room test script."""

import re
from pathlib import Path
from uuid import uuid4

from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.pool import NullPool

TEMPLATE = "yanshi_room_runtime_template"


def room_database(socket_dir: str) -> str:
    if not re.fullmatch(r"/tmp/yanshi-postgres-migration\.[A-Za-z0-9]{6}", socket_dir):
        raise ValueError("Room tests require the isolated fixture socket")
    if not (Path(socket_dir) / ".s.PGSQL.5432").is_socket():
        raise ValueError("Room test fixture is not running")
    url = URL.create(
        "postgresql+psycopg",
        username="fixture",
        database="postgres",
        query={"host": socket_dir, "port": "5432"},
    )
    engine = create_engine(url, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    # The entire cluster, including all per-case copies, is removed by the
    # script's EXIT trap. No existing database is cleared or dropped here.
    database = "room_" + uuid4().hex
    with engine.connect() as conn:
        if not conn.scalar(
            text("""
            SELECT current_user = 'fixture' AND inet_server_addr() IS NULL
                AND current_setting('server_version_num') = '170012'
                AND EXISTS (SELECT 1 FROM pg_database WHERE datname = :template)
        """),
            {"template": TEMPLATE},
        ):
            raise RuntimeError("Expected the disposable PostgreSQL 17.12 room cluster")
        conn.exec_driver_sql(f'CREATE DATABASE "{database}" TEMPLATE "{TEMPLATE}"')
    return url.set(database=database).render_as_string(hide_password=False)


def check_room_database(engine, expected_url):
    assert engine.dialect.name == "postgresql"
    assert engine.url == make_url(expected_url)
    scripts = ScriptDirectory(str(Path(__file__).resolve().parents[2] / "alembic"))
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT current_database()").scalar_one() == engine.url.database
        revision = conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
        assert revision == scripts.get_current_head()
