"""Shared read rules for text-encoded learning records."""

from sqlalchemy import JSON, cast, func

from app.models import LearningRecord


def record_type(db):
    """Do not cast text to JSON on SQLite, which coerces objects to the number 0."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        return cast(LearningRecord.body, JSON)["type"].as_string()
    value = func.json_extract(LearningRecord.body, "$.type")
    return func.json_unquote(value) if dialect in {"mysql", "mariadb"} else value


def task_day(record: dict) -> str:
    return record.get("scheduledDay") or record.get("dueDate") or ""
