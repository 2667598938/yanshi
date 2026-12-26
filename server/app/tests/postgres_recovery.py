"""Native backup for the private PostgreSQL HTTP fixture only, never an application DSN."""

import os
import re
import subprocess
from contextlib import contextmanager
from uuid import uuid4

from sqlalchemy import make_url


def fixture_schema(url):
    socket = url.query.get("host", "")
    options = url.query.get("options", "")
    if (
        url.drivername != "postgresql+psycopg"
        or url.database != "yanshi_commerce_synthetic"
        or url.username != "fixture"
        or url.host is not None
        or url.port is not None
        or url.password is not None
        or set(url.query) != {"host", "options"}
        or not isinstance(socket, str)
        or not re.fullmatch(r"/tmp/yanshi-postgres-migration\.[a-zA-Z0-9]{6}", socket)
        or not isinstance(options, str)
    ):
        raise ValueError("Expected a private PostgreSQL fixture")
    match = re.fullmatch(r"-csearch_path=([a-z_]+[0-9a-f]{32}) -clock_timeout=10s", options)
    if not match:
        raise ValueError("Expected an isolated test schema")
    return match[1]


@contextmanager
def restored_postgres_url(database_url):
    source = make_url(database_url)
    schema = fixture_schema(source)
    socket = source.query["host"]
    prefix = []
    # The pinned CI image contains clients matching the server major version.
    container = os.environ.get("YANSHI_TEST_POSTGRES_CONTAINER")
    if container:
        if not re.fullmatch("[0-9a-f]{64}", container):
            raise ValueError("Expected the disposable PostgreSQL container ID")
        prefix = ["docker", "exec", "-i", container]
        socket = "/fixture-socket"

    def run(tool, *args, data=None):
        return subprocess.run(
            [*prefix, tool, "-h", socket, "-p", "5432", "-U", "fixture", "-w", *args],
            input=data,
            stdout=subprocess.PIPE,
            check=True,
            timeout=60,
            env={k: v for k, v in os.environ.items() if not k.startswith("PG")},
        ).stdout

    archive = run("pg_dump", "-Fc", "--strict-names", "-n", schema, source.database)
    target = "yanshi_restore_" + uuid4().hex
    run("createdb", "-T", "template0", target)
    try:
        run("pg_restore", "--single-transaction", "--exit-on-error", "-d", target, data=archive)
        yield source.set(database=target).render_as_string(hide_password=False)
    finally:
        run("dropdb", target)
