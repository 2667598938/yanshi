"""Shared read rules for text-encoded learning records."""

import json

from sqlalchemy import JSON, cast, func, select

from app.models import LearningRecord
from app.modules.sync.services.sync import canonical_signature


def record_type(db):
    """Do not cast text to JSON on SQLite, which coerces objects to the number 0."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        return cast(LearningRecord.body, JSON)["type"].as_string()
    value = func.json_extract(LearningRecord.body, "$.type")
    return func.json_unquote(value) if dialect in {"mysql", "mariadb"} else value


def overlap_operation_id(group_id: str, versions: dict[str, int], keep_ids: list[str]) -> str:
    """Bound the operation key to 72 characters even with 200 retained sessions."""
    return "overlap-" + canonical_signature(
        {"group": group_id, "versions": versions, "keep": sorted(keep_ids)}
    )


def task_day(record: dict) -> str:
    return record.get("scheduledDay") or record.get("dueDate") or ""


DEFAULT_SUBJECTS = {
    "math": "数学",
    "cs408": "408",
    "english": "英语",
    "politics": "政治",
    "algo": "算法刷题",
    "project": "项目开发",
    "recite": "八股背诵",
    "other": "其他",
}


def subject_catalog(db, user_id):
    rows = db.scalars(
        select(LearningRecord).where(
            LearningRecord.user_id == user_id,
            LearningRecord.deleted == 0,
            record_type(db) == "subject",
        )
    ).all()
    subjects = [json.loads(row.body) for row in rows]
    # Legacy unsynced clients use built-ins; a synced catalog is authoritative.
    if not subjects:
        return [{"id": key, "name": name} for key, name in DEFAULT_SUBJECTS.items()]
    result = [
        {"id": str(s["id"]), "name": str(s.get("name", ""))[:40]}
        for s in subjects
        if not s.get("archived")
    ]
    if not any(s["id"] == "other" for s in result):
        result.append({"id": "other", "name": "其他"})
    return sorted(result, key=lambda s: s["id"])
