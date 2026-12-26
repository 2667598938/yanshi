"""Safety checks for the native backup test adapter. No database is opened here."""

from unittest.mock import patch

import pytest
from sqlalchemy import make_url

from app.tests.postgres_recovery import restored_postgres_url

SOURCE = make_url(
    "postgresql+psycopg://fixture@/yanshi_commerce_synthetic"
    "?host=/tmp/yanshi-postgres-migration.Abc123"
    "&options=-csearch_path=test_commerce_0123456789abcdef0123456789abcdef+-clock_timeout=10s"
)


def test_reject_non_fixture_sources_before_running_tools():
    with patch("app.tests.postgres_recovery.subprocess.run") as run:
        for url in (
            SOURCE.set(database="postgres"),
            SOURCE.set(host="localhost"),
            SOURCE.set(username="other"),
            SOURCE.update_query_dict({"host": "/var/run/postgresql"}),
            SOURCE.update_query_dict({"hostaddr": "127.0.0.1"}),
            SOURCE.update_query_dict({"options": "-csearch_path=public"}),
        ):
            with pytest.raises(ValueError), restored_postgres_url(url):
                pytest.fail("unexpected restore")
        run.assert_not_called()
