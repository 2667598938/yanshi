import json

from app.models import (
    Config,
)


def config_get(db, key, default=None):
    row = db.get(Config, key)
    if row is None:
        return default
    try:
        return json.loads(row.config_value)
    except (ValueError, TypeError):
        return row.config_value
