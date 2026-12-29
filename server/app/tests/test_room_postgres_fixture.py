"""The optional PostgreSQL room fixture must fail closed outside its own cluster."""

from unittest.mock import MagicMock

import pytest

from app.tests import postgres_room_runtime as runtime


@pytest.mark.parametrize(
    "path",
    [
        "",
        "localhost",
        "/var/run/postgresql",
        "/tmp/yanshi-postgres-migration.x/../db",
        "postgresql://localhost/other",
        "/tmp/yanshi-postgres-migration.000000",
    ],
)
def test_room_runtime_rejects_unrelated_or_missing_sockets_before_connecting(monkeypatch, path):
    engine = MagicMock()
    monkeypatch.setattr(runtime, "create_engine", engine)
    monkeypatch.setattr(runtime.Path, "is_socket", lambda _: False)
    with pytest.raises(ValueError):
        runtime.room_database(path)
    engine.assert_not_called()


def test_room_runtime_refuses_an_unverified_server_before_creating_a_copy(monkeypatch):
    engine = MagicMock()
    conn = engine.connect.return_value.__enter__.return_value
    conn.scalar.return_value = False
    monkeypatch.setattr(runtime, "create_engine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(runtime.Path, "is_socket", lambda _: True)
    with pytest.raises(RuntimeError, match=r"PostgreSQL 17\.12"):
        runtime.room_database("/tmp/yanshi-postgres-migration.abc123")
    conn.exec_driver_sql.assert_not_called()
