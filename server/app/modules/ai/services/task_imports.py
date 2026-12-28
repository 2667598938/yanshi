import json
from datetime import UTC

from sqlalchemy import select

from app.errors import ApiError
from app.models import (
    AIConversation,
    AIMessage,
    AITaskImport,
    LearningOperation,
    LearningRecord,
    User,
)
from app.modules.ai.services.ai_context import subject_catalog
from app.modules.ai.services.ai_stream import ACTIVE, assistant_message_state
from app.modules.ai.services.ai_tasks import message_tasks
from app.modules.sync.services.sync import execute_commands, sync_write_lock


def owned_message(db, user, mid):
    m = db.get(AIMessage, mid)
    c = db.get(AIConversation, m.conversation_id) if m else None
    if not m or m.role != "assistant" or not c or c.user_id != user.id:
        raise ApiError(404, 40401, "消息不存在")
    return m


def legacy_tasks(db, uid, mid):
    # Old imports used the public sync operation namespace. The name alone
    # cannot establish that an unrelated learning record belongs to this plan.
    old = db.get(LearningOperation, (uid, f"ai-task-import-{mid}"))
    if not old:
        return []
    changed = json.loads(old.result)["changed"]
    prefix = f"ai-task-{mid}-"
    for item in changed:
        key = item["id"]
        record = item.get("record")
        if not key.startswith(prefix) or not key.removeprefix(prefix).isdecimal():
            return []
        if record is not None and not belongs_to_plan(record, mid):
            return []
    return [{"id": item["id"], "revision": item["revision"]} for item in changed]


def belongs_to_plan(record, mid):
    return (
        record.get("type") == "task"
        and record.get("source") == "ai"
        and record.get("source_message_id") == mid
    )


def status(db, uid, mid):
    receipt = db.get(AITaskImport, (uid, mid))
    if receipt:
        return receipt_state(receipt)
    tasks = legacy_tasks(db, uid, mid)
    return (
        {"state": "imported", "imported_count": len(tasks), "legacy": True}
        if tasks
        else {"state": "not_imported", "imported_count": 0}
    )


def receipt_state(row):
    return {
        "state": "undone" if row.undo_result else "imported",
        "imported_count": len(json.loads(row.tasks)),
        "task_ids": [t["id"] for t in json.loads(row.tasks)],
        "undo": json.loads(row.undo_result) if row.undo_result else None,
    }


def legacy_receipt(db, user, mid):
    tasks = legacy_tasks(db, user.id, mid)
    if not tasks:
        return None
    row = AITaskImport(user_id=user.id, message_id=mid, selection="null", tasks=json.dumps(tasks))
    db.add(row)
    return row


def import_tasks(db, user, mid, selected, edits=None):
    with sync_write_lock:
        # Serialize with normal sync writes and use a single transaction for records+receipt.
        db.scalar(select(User).where(User.id == user.id).with_for_update())
        m = owned_message(db, user, mid)
        trace = json.loads(m.tool_trace or "{}")
        state = assistant_message_state(trace)
        if state in ACTIVE:
            raise ApiError(400, 40001, "该回答仍在生成，请等待完成后再导入")
        if state != "succeeded" or trace.get("interrupted"):
            raise ApiError(400, 40001, "该回答已中断，请重新生成完整任务计划后导入")
        tasks, _source = message_tasks(m.content, trace)
        if not tasks:
            raise ApiError(400, 40001, "没有有效的结构化任务，请重新生成可导入计划")
        indexes = list(range(len(tasks))) if selected is None else selected
        if (
            not indexes
            or len(set(indexes)) != len(indexes)
            or any(i < 0 or i >= len(tasks) for i in indexes)
        ):
            raise ApiError(400, 40001, "选择的任务无效")
        indexes = sorted(indexes)
        edited = {
            row["index"]: {k: v for k, v in row.items() if k != "index"} for row in (edits or [])
        }
        if len(edited) != len(edits or []) or any(i not in indexes for i in edited):
            raise ApiError(400, 40001, "修正项必须与选中的任务对应且不可重复")
        selection = (
            {"indexes": indexes, "edits": sorted(edits, key=lambda r: r["index"])}
            if edits
            else indexes
        )
        receipt = db.get(AITaskImport, (user.id, mid)) or legacy_receipt(db, user, mid)
        if receipt:
            if receipt.selection != "null" and json.loads(receipt.selection) != selection:
                raise ApiError(409, 40901, "该回复已导入，不能更换选项或修正内容再次导入")
            db.commit()
            return receipt_state(receipt)
        stamp = int(m.created_at.replace(tzinfo=UTC).timestamp() * 1000)
        changes = []
        catalog = subject_catalog(db, user.id)
        valid_ids = {s["id"] for s in catalog}

        def resolve_subject(value):
            if value in valid_ids:
                return value
            matches = [s["id"] for s in catalog if s["name"] == value]
            return matches[0] if len(matches) == 1 else "other"

        for i in indexes:
            task = edited.get(i, tasks[i])
            key = f"ai-task-{mid}-{i}"
            record = {
                "id": key,
                "type": "task",
                "title": task["title"],
                "subjectId": resolve_subject(task["subject_id"]),
                "dueDate": task["due_date"],
                "estimatedMin": task["estimated_min"],
                "acceptCriteria": task["accept_criteria"],
                "phase": "custom",
                "done": 0,
                "doneAt": None,
                "createdAt": stamp,
                "source": "ai",
                "source_message_id": mid,
            }
            changes.append({"id": key, "expectedRevision": 0, "record": record})
        receipt = AITaskImport(
            user_id=user.id,
            message_id=mid,
            selection=json.dumps(selection, ensure_ascii=False, sort_keys=True),
            tasks="[]",
        )

        def save(result):
            receipt.tasks = json.dumps(result["changed"])
            db.add(receipt)

        execute_commands(
            db,
            user.id,
            {"operationId": f"ai-import-v2-{mid}", "changes": changes},
            before_commit=save,
        )
        return receipt_state(receipt)


def undo_import(db, user, mid):
    with sync_write_lock:
        db.scalar(select(User).where(User.id == user.id).with_for_update())
        row = db.get(AITaskImport, (user.id, mid)) or legacy_receipt(db, user, mid)
        if not row:
            raise ApiError(404, 40401, "导入记录不存在")
        if row.undo_result:
            return receipt_state(row)
        changes = []
        kept = []
        for item in json.loads(row.tasks):
            record = db.get(LearningRecord, (user.id, item["id"]))
            if not record or record.deleted:
                kept.append({"id": item["id"], "reason": "已删除"})
                continue
            body = json.loads(record.body)
            if body.get("done") or record.revision != item["revision"]:
                kept.append(
                    {"id": item["id"], "reason": "已完成" if body.get("done") else "已修改"}
                )
                continue
            if not belongs_to_plan(body, mid):
                kept.append({"id": item["id"], "reason": "无法核实任务来源"})
                continue
            changes.append({"id": item["id"], "expectedRevision": record.revision, "record": None})
        result = {"deleted": len(changes), "kept": kept}

        def save(_):
            row.undo_result = json.dumps(result, ensure_ascii=False)
            db.add(row)

        execute_commands(
            db,
            user.id,
            {"operationId": f"ai-undo-v2-{mid}", "changes": changes},
            before_commit=save,
        )
        return receipt_state(row)
