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
BASE = "docs/specification-baseline/"
LANES = {
    "platform": [
        "AGENTS.md", "README.md", "CONTRIBUTING.md", "CHANGELOG.md", "SECURITY.md",
        "CODEOWNERS", ".github/", "deploy/", "tools/", BASE + "management/",
        BASE + "COLLABORATION-PROTOCOL.md", BASE + "ENGINEERING-INDEX.md",
        BASE + "DOUBAO-START-HERE.md",
    ],
    "backend": ["server/"],
    "web": ["web/"],
    "docs": ["docs/"],
}
LEGACY = {"codex-1", "codex-2", "codex-3", "codex-4", "codex-current"}
STATUSES = {"assigned", "working", "review", "fixing", "blocked", "done"}
ACTIVE = {"assigned", "working", "review", "fixing"}
REQUIRES_READY = {"working", "review", "fixing", "done"}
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


def owns_path(owner: str, path: str) -> bool:
    if not normalized_write_path(path):
        return False
    if owner == "docs" and any(paths_overlap(path.rstrip("/") + "/", p) for p in LANES["platform"]):
        return False
    return any(path.startswith(p) if p.endswith("/") else path == p for p in LANES[owner])


def valid_branch(owner: str, branch: object) -> bool:
    if not isinstance(branch, str) or not branch.startswith(owner + "/"):
        return False
    return (normalized_write_path(branch) and not branch.endswith(("/", "."))
            and not any(x in branch for x in (" ", "^", "..", "@{"))
            and all(not part.startswith(".") and not part.endswith(".lock")
                    for part in branch.split("/")))


def validate_queue(queue: object) -> list[str]:
    """Static checks only. Historical evidence never reserves a branch or path."""
    if not isinstance(queue, dict) or not isinstance(queue.get("tasks"), list):
        return ["根对象必须包含 tasks 数组"]
    errors: list[str] = []
    if "single_writer" in queue or "current_checkpoint" in queue:
        errors.append("禁止旧串行派工字段")
    coordination = queue.get("coordination", {})
    if "coordination" in queue or "schema_version" in queue:
        if (not isinstance(coordination, dict) or coordination.get("mode") != "parallel"
                or coordination.get("lanes") != LANES
                or coordination.get("exclusions") != {"docs": "platform"}):
            errors.append("四通道配置必须与协议一致")
    history = queue.get("history", [])
    if not isinstance(history, list):
        return errors + ["history 必须是数组"]
    branches: dict[str, str] = {}
    by_id: dict[str, dict] = {}
    valid_tasks: list[dict] = []
    for index, task in enumerate(history + queue["tasks"]):
        historical = index < len(history)
        label = f"history[{index}]" if historical else f"tasks[{index - len(history)}]"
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
        roles = LEGACY if historical else LANES
        if not isinstance(owner, str) or owner not in roles:
            errors.append(f"{task_id}: 非法 owner 角色")
        elif not historical:
            branch = task.get("target_branch")
            if not valid_branch(owner, branch):
                errors.append(f"{task_id}: 分支必须为 {owner}/<任务>")
            elif branch in branches:
                errors.append(f"{task_id}: 分支与 {branches[branch]} 重复")
            else:
                branches[branch] = task_id
            if task.get("base_branch", "main") != "main":
                errors.append(f"{task_id}: 目标必须为 main")
        pending = (historical and owner == "codex-current" and reviewer is None
                   and task.get("audit_status") != "passed" and task.get("status") != "done")
        if not pending and (not isinstance(reviewer, str) or reviewer not in roles):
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
        if historical and status not in ("review", "blocked", "done"):
            errors.append(f"{task_id}: 历史卡不得重新派工")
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

                    elif (not historical and isinstance(owner, str) and owner in LANES
                          and not owns_path(owner, value)):
                        errors.append(f"{task_id}: {owner} 越界写入 {value}")

    def dependencies(task: dict) -> list[str]:
        values = task.get("depends_on")
        return [v for v in values if isinstance(v, str)] if isinstance(values, list) else []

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

    active = [t for t in queue["tasks"] if isinstance(t, dict) and "id" in t
              and isinstance(t.get("status"), str) and t["status"] in ACTIVE]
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
    history = queue.get("history", [])
    by_id = {task["id"]: task for task in history + queue["tasks"]}
    lines = [f"研时四通道并行队列（历史卡 {len(history)} 张，仅追溯）"]
    for lane, paths in LANES.items():
        if owner is None or lane == owner:
            note = "（排除平台管理路径）" if lane == "docs" else ""
            lines.append(f"{lane}/<任务> → main: {', '.join(paths)}{note}")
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
        lines.append(f"  分支: {task['target_branch']}")
        if task["status"] == "blocked":
            lines.append("  执行条件: blocked；先处理任务卡阻断，无关且已满足条件的任务可继续。")
        elif unmet:
            lines.append("  执行条件: 预分配等待中，不得开始依赖性实施。")
        elif task["status"] == "done":
            lines.append("  执行条件: 台账标记 done；真实验收须另查证据。")
        else:
            lines.append("  执行条件: 队列内依赖已满足；仍须核验任务合同与外部阻断。")
        action = task.get("next_action", task.get("next_actions", "按 PR 跟踪"))
        if isinstance(action, list):
            action = "；".join(str(item) for item in action)
        lines.append(f"  下一动作: {action}")
        lines.append("  任务范围: " + (", ".join(task["write_paths"]) or "无（只读准备）"))
        if task.get("pr"):
            lines.append(f"  产出 PR（未远端核验）: {task['pr']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner", choices=LANES, help="只显示该通道 的任务；仍验证整个队列")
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
