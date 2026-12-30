#!/usr/bin/env python3
"""Display and statically validate the Yanshi queue."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys


DEFAULT_QUEUE = (
    Path(__file__).resolve().parents[1]
    / "docs/specification-baseline/management/FOUR-CODEX-QUEUE.json"
)
ROLES = {
    "codex-1": "总控、集成与独立审查",
    "codex-2": "身份基础端到端实施",
    "codex-3": "学习功能端到端实施",
    "codex-4": "协作与 AI 端到端实施",
    "codex-current": "单执行者研发",
}
STATUSES = {"assigned", "working", "review", "fixing", "blocked", "done"}
ACTIVE = {"assigned", "working", "review", "fixing"}
REQUIRES_READY = {"working", "review", "fixing", "done"}
CLAIM_FIELDS = ("task_id", "target_branch", "workspace", "spec_ref", "code_base_ref")
SHA = re.compile(r"[0-9a-fA-F]{40}\Z")


def valid_sha(value: object) -> bool:
    return isinstance(value, str) and bool(SHA.fullmatch(value))


def audit_matches_candidate(task: dict) -> bool:
    candidate, reviewed = task.get("candidate_sha"), task.get("reviewed_sha")
    return (
        task.get("audit_status") == "passed"
        and valid_sha(candidate)
        and valid_sha(reviewed)
        and candidate.lower() == reviewed.lower()
    )


def dependency_completed(task: dict) -> bool:
    return task.get("status") == "done" and audit_matches_candidate(task)


def normalized_write_path(value: object) -> bool:
    """Accept a relative POSIX file path or a directory ending in '/'."""
    if not isinstance(value, str) or not value or value != value.strip():
        return False
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        return False
    if value.startswith(("/", "~")) or any(char in value for char in "\\:*?[]{}"):
        return False
    path = value[:-1] if value.endswith("/") else value
    return bool(path) and all(part not in {"", ".", ".."} for part in path.split("/"))


def paths_overlap(left: str, right: str) -> bool:
    return (
        left.rstrip("/") == right.rstrip("/")
        or (left.endswith("/") and right.startswith(left))
        or (right.endswith("/") and left.startswith(right))
    )


def validate_queue(queue: object) -> list[str]:
    """Return errors without treating static status as PR/CI/audit evidence."""
    if not isinstance(queue, dict) or not isinstance(queue.get("tasks"), list):
        return ["根对象必须包含 tasks 数组"]
    errors: list[str] = []
    by_id: dict[str, dict] = {}
    valid_tasks: list[dict] = []
    for index, task in enumerate(queue["tasks"]):
        label = f"tasks[{index}]"
        if not isinstance(task, dict):
            errors.append(f"{label}: 必须是对象")
            continue
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id.strip() or task_id != task_id.strip():
            errors.append(f"{label}: id 必须是非空字符串且不含首尾空白")
            continue
        if task_id in by_id:
            errors.append(f"{task_id}: 重复任务 ID")
            continue
        by_id[task_id] = task
        valid_tasks.append(task)
        owner, reviewer = task.get("owner"), task.get("reviewer")
        if not isinstance(owner, str) or owner not in ROLES:
            errors.append(f"{task_id}: 非法 owner 角色")
        pending_serial_reviewer = (
            owner == "codex-current" and reviewer is None
            and task.get("audit_status") != "passed" and task.get("status") != "done"
        )
        if not pending_serial_reviewer and (not isinstance(reviewer, str) or reviewer not in ROLES):
            errors.append(f"{task_id}: 非法 reviewer 角色")
        if owner == reviewer:
            errors.append(f"{task_id}: owner 与 reviewer 不能相同")
        status = task.get("status")
        if not isinstance(status, str) or status not in STATUSES:
            errors.append(f"{task_id}: 非法 status")
        for field in ("spec_ref", "code_base_ref"):
            value = task.get(field)
            if not valid_sha(value):
                errors.append(f"{task_id}: {field} 必须是完整 40 位 Git SHA")
        for field in ("candidate_sha", "reviewed_sha"):
            if task.get(field) is not None and not valid_sha(task[field]):
                errors.append(f"{task_id}: {field} 必须为空或完整 40 位 Git SHA")
        if status == "done" and task.get("audit_status") != "passed":
            errors.append(f"{task_id}: done 必须 audit_status=passed；未审计卡不能释放下游依赖")
        if (status == "done" or task.get("audit_status") == "passed") and not audit_matches_candidate(task):
            errors.append(f"{task_id}: 审计通过必须有完整 candidate_sha/reviewed_sha 且一致；新候选 SHA 不得沿用旧 pass")
        for field in ("depends_on", "write_paths"):
            values = task.get(field)
            if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
                errors.append(f"{task_id}: {field} 必须是非空字符串组成的数组（可以为空数组）")
                continue
            if len(values) != len(set(values)):
                errors.append(f"{task_id}: {field} 有重复项")
            if field == "write_paths":
                for value in values:
                    if not normalized_write_path(value):
                        errors.append(f"{task_id}: 非规范相对写路径 {value!r}")

    def dependencies(task: dict) -> list[str]:
        values = task.get("depends_on")
        return [v for v in values if isinstance(v, str)] if isinstance(values, list) else []

    if "single_writer" in queue:
        writer = queue["single_writer"]
        if not isinstance(writer, dict):
            errors.append("single_writer 必须是对象")
        else:
            if writer.get("mode") != "serial":
                errors.append("single_writer.mode 必须为 serial")
            if writer.get("previous_dispatch") != "suspended_by_owner":
                errors.append("single_writer 必须记录原并行派工已暂停")
            if not isinstance(writer.get("executor"), str) or not writer["executor"].strip():
                errors.append("single_writer.executor 必须为非空字符串")
            # Older serial queues omitted state. Only explicit idle releases a claim.
            state = writer.get("state", "claimed")
            if state not in ("idle", "claimed"):
                errors.append("single_writer.state 必须为 idle 或 claimed")
            if state == "idle":
                for field in CLAIM_FIELDS:
                    if field not in writer or writer[field] is not None:
                        errors.append(f"空闲时 single_writer.{field} 必须显式为 null")
                for field in ("scope", "current_action", "next_action"):
                    if writer.get(field) is not None:
                        errors.append(f"空闲时不得保留 single_writer.{field}")
            elif (not isinstance(writer.get("task_id"), str)
                    or writer["task_id"] not in by_id):
                errors.append("single_writer.task_id 必须关联现有任务")
            else:
                # Legacy assignments keep the original owner's branch and workspace.
                current = by_id[writer["task_id"]]
                if current.get("owner") == "codex-current":
                    for field in ("target_branch", "workspace", "spec_ref", "code_base_ref"):
                        if current.get(field) != writer.get(field):
                            errors.append(f"{current['id']}: {field} 必须与 single_writer.{field} 一致")
            if state != "idle":
                for field in ("workspace", "target_branch"):
                    if not isinstance(writer.get(field), str) or not writer[field].strip():
                        errors.append(f"single_writer.{field} 必须为非空字符串")
                for field in ("spec_ref", "code_base_ref"):
                    if not valid_sha(writer.get(field)):
                        errors.append(f"single_writer.{field} 必须是完整 40 位 Git SHA")

    for task in valid_tasks:
        task_id = task["id"]
        for dependency in dependencies(task):
            if dependency not in by_id:
                errors.append(f"{task_id}: 缺失依赖任务 {dependency}")
            elif isinstance(task.get("status"), str) and task["status"] in REQUIRES_READY and not dependency_completed(by_id[dependency]):
                errors.append(f"{task_id}: 状态 {task['status']} 要求依赖 {dependency} 已 done 且审计通过绑定当前候选 SHA")

    colors: dict[str, int] = {}
    trail: list[str] = []

    def visit(task_id: str) -> None:
        if colors.get(task_id) == 2:
            return
        if colors.get(task_id) == 1:
            start = trail.index(task_id)
            errors.append("循环依赖: " + " -> ".join(trail[start:] + [task_id]))
            return
        colors[task_id] = 1
        trail.append(task_id)
        for dependency in dependencies(by_id[task_id]):
            if dependency in by_id:
                visit(dependency)
        trail.pop()
        colors[task_id] = 2

    for task_id in by_id:
        visit(task_id)

    writer = queue.get("single_writer")
    if isinstance(writer, dict) and writer.get("mode") == "serial":
        for task in valid_tasks:
            if writer.get("state") == "idle" and task.get("status") in ("assigned", "working", "fixing"):
                errors.append(f"{task['id']}: 空闲时不得存在已分配或正在写入的任务")
            elif (task.get("owner") == "codex-current"
                    and task.get("status") in ("working", "fixing")
                    and task["id"] != writer.get("task_id")):
                errors.append(f"{task['id']}: 串行模式只允许当前领取任务处于写入状态")
        return errors

    active = [task for task in valid_tasks if isinstance(task.get("status"), str) and task["status"] in ACTIVE]
    owners: dict[str, str] = {}
    for task in active:
        # A submitted review retains its paths while the author can take independent work.
        if task["status"] == "review":
            continue
        owner = task.get("owner")
        if isinstance(owner, str):
            if owner in owners:
                errors.append(f"{owner}: 同时有活动任务 {owners[owner]} 和 {task['id']}（assigned 也占用）")
            else:
                owners[owner] = task["id"]
    for index, left in enumerate(active):
        left_paths = left.get("write_paths")
        if not isinstance(left_paths, list):
            continue
        for right in active[index + 1:]:
            right_paths = right.get("write_paths")
            if not isinstance(right_paths, list):
                continue
            for left_path in left_paths:
                for right_path in right_paths:
                    if normalized_write_path(left_path) and normalized_write_path(right_path) and paths_overlap(left_path, right_path):
                        errors.append(f"并行写入冲突: {left['id']} {left_path} 与 {right['id']} {right_path}")
    return errors


def display_queue(queue: dict, owner: str | None = None) -> str:
    by_id = {task["id"]: task for task in queue["tasks"]}
    writer = queue.get("single_writer")
    lines = ["研时任务队列（静态卡片）"]
    if writer is not None and writer.get("state") == "idle":
        lines.append("当前空闲，未领取任务，无可写分支。原并行派工已暂停。")
    elif writer is not None:
        lines.extend([
            f"当前唯一执行者：{writer['executor']}｜{writer['task_id']}｜{writer['target_branch']}",
            f"当前工作目录：{writer['workspace']}",
            "原并行派工已暂停。任务卡按当前串行领取显示写入范围。",
        ])
        if owner is None or owner == writer["executor"]:
            if writer.get("next_action") and writer.get("current_action"):
                lines.append(f"  当前进展: {writer['current_action']}")
            next_action = writer.get("next_action") or writer.get("current_action")
            lines.append(f"  当前领取下一动作: {next_action or '核对当前领取的合同、远端候选及交接记录。'}")
    for role, description in ROLES.items():
        if owner is None or role == owner:
            lines.append(f"{role}: {description}")
    lines.append("静态验证不核实真实 PR、CI、运行结果或独立审计；done 仅为台账声明。")
    selected = [task for task in queue["tasks"] if owner is None or task["owner"] == owner]
    if not selected:
        lines.append("当前没有分配任务。")
    for task in selected:
        lines.append("")
        lines.append(f"{task['id']} [{task['status']}] {task.get('title') or task.get('scope', '')}")
        reviewer = task.get("reviewer") or "待指派"
        lines.append(f"  负责人: {task['owner']}；审查者: {reviewer}")
        unmet = [dep for dep in task["depends_on"] if not dependency_completed(by_id[dep])]
        lines.append("  依赖: " + (", ".join(task["depends_on"]) or "无队列内依赖"))
        if unmet:
            lines.append("  等待依赖: " + ", ".join(f"{dep} ({by_id[dep]['status']})" for dep in unmet))
        claimed = writer is not None and writer.get("state") != "idle" and (
            (owner is None or owner == writer["executor"])
            and task["id"] == writer["task_id"]
            and task.get("target_branch") == writer["target_branch"]
            and task["status"] in {"assigned", "working", "fixing"}
            and not unmet
        )
        historical = writer is not None and not claimed
        if historical:
            if task["owner"] == writer["executor"]:
                lines.append("  交接状态: 当前未领取写入。")
            elif task["status"] in ACTIVE:
                lines.append("  交接状态: 原派工已暂停，等待串行领取。")
            else:
                lines.append("  交接状态: 保留原任务记录。")
        elif task["status"] == "blocked":
            lines.append("  执行条件: blocked；先处理任务卡阻断，无关且已满足条件的任务可继续。")
        elif unmet:
            lines.append("  执行条件: 预分配等待中，不得开始依赖性实施。")
        elif task["status"] == "done":
            lines.append("  执行条件: 台账标记 done；真实验收须另查证据。")
        else:
            lines.append("  执行条件: 队列内依赖已满足；仍须核验任务合同与外部阻断。")
        if writer is None:
            action = task.get("next_action", task.get("next_actions", "按任务卡和总控交接执行"))
            if isinstance(action, list):
                action = "；".join(str(item) for item in action)
            lines.append(f"  下一动作: {action}")
        path_label = "历史范围" if historical else "可写路径"
        lines.append(f"  {path_label}: " + (", ".join(task["write_paths"]) or "无（只读准备）"))
        if task.get("pr"):
            lines.append(f"  产出 PR（未远端核验）: {task['pr']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", choices=ROLES, help="只显示该 Codex 的任务；仍验证整个队列")
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE, help="队列 JSON 路径")
    args = parser.parse_args(argv)
    try:
        queue = json.loads(args.queue.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"无法读取队列: {exc}", file=sys.stderr)
        return 2
    errors = validate_queue(queue)
    if errors:
        print("队列静态验证失败:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(display_queue(queue, args.owner))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
