import json
import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class SuggestedTask(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=200)
    due_date: str = ""
    estimated_min: int = Field(default=0, ge=0, le=1440, strict=True)
    subject_id: str = Field(default="other", max_length=100)
    accept_criteria: str = Field(default="", max_length=500)

    @field_validator("due_date")
    @classmethod
    def valid_date(cls, value):
        if not value:
            return ""
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("invalid date")
        return value


class CreateTasksArgs(BaseModel):
    """P3-b：create_tasks 工具参数，与 SuggestedTask 同构，严格校验。

    工具本身只返回待确认草稿，不落库；非法值直接拒绝（ValidationError）。"""

    model_config = ConfigDict(extra="forbid")
    tasks: list[SuggestedTask] = Field(min_length=1, max_length=30)


def proposals(content):
    blocks = re.findall(r"```(?:yanshi_tasks|json)\s*(.*?)```", content, re.S)
    if content.strip().startswith("{"):
        blocks.append(content.strip())
    aliases = {
        "acceptance": "accept_criteria",
        "acceptCriteria": "accept_criteria",
        "estimate_min": "estimated_min",
        "estimatedMin": "estimated_min",
        "dueDate": "due_date",
        "subjectId": "subject_id",
    }
    for block in blocks:
        if len(block) > 30000:
            continue
        try:
            data = json.loads(block)
            if not isinstance(data, dict) or set(data) != {"tasks"}:
                continue
            rows = data["tasks"]
            if not isinstance(rows, list) or not 1 <= len(rows) <= 30:
                continue
            clean = []
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError("invalid task")
                normalized = {}
                for key, value in row.items():
                    field = aliases.get(key, key)
                    if field in normalized and normalized[field] != value:
                        raise ValueError("conflicting fields")
                    normalized[field] = value
                clean.append(SuggestedTask.model_validate(normalized).model_dump())
            return clean
        except (ValueError, ValidationError, TypeError):
            continue
    return []


def draft_tasks_from_trace(tool_trace):
    """从消息 tool_trace 里取 create_tasks 留下的草稿；重校验，非法则丢弃。"""
    try:
        trace = json.loads(tool_trace) if isinstance(tool_trace, str) else (tool_trace or {})
        rows = trace.get("draft_tasks") or []
        if not isinstance(rows, list):
            return []
        return [SuggestedTask.model_validate(row).model_dump() for row in rows]
    except (ValueError, ValidationError, TypeError):
        return []


def message_tasks(content, tool_trace=None):
    """一条助手消息的可导入任务与来源。

    工具草稿优先（经 create_tasks 严格校验）；没有草稿时用回复末尾的
    yanshi_tasks 代码块作降级。返回 (tasks, source)，source 为
    'tool' / 'code_block' / 'none'。"""
    draft = draft_tasks_from_trace(tool_trace)
    if draft:
        return draft, "tool"
    tasks = proposals(content)
    return tasks, "code_block" if tasks else "none"
