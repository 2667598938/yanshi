"""Verify #235's linear history against the register in each commit."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTER = "docs/specification-baseline/management/HANDOFF-REGISTER.json"
BASE = "89aee4c75d0fcfc61aec987359e27d28b3112d67"
FIRST = "6cee00653d5dfde6e6370a2cc7c078f3b8c5ab32"
SECOND = "6493019d1c835867cb6a868e9f666e8a8dac8c3e"
TASK = "REPO-ORG-20261212"


def git(*args: str) -> bytes:
    result = subprocess.run(
        ["git", "--no-replace-objects", *args], cwd=ROOT, capture_output=True,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip() or "Git read failed")
    return result.stdout


def references(commit: str) -> list[dict]:
    data = json.loads(git("cat-file", "blob", f"{commit}:{REGISTER}"))
    rows = data["current_checkpoint"]["references"]
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("invalid references")
    return rows


def added_entry(previous: list[dict], rows: list[dict], parent: str, commit: str) -> dict:
    # The first three records moved from the front to the back at 1e8fb075.
    def split(records):
        old, own = [], {}
        for row in records:
            if row.get("task_id") != TASK:
                old.append(row)
                continue
            key = row["code_base_ref"]
            if key in own:
                raise ValueError(f"duplicate code_base_ref {key}")
            own[key] = row
        return old, own

    old, before = split(previous)
    retained, after = split(rows)
    if parent in before or parent not in after:
        raise ValueError(f"expected one new {TASK} record for parent {parent}")
    entry = after.pop(parent)
    # The immutable second commit added PR and CI details to the first record.
    if commit == SECOND:
        after[BASE] = after[BASE].copy()
        for key in ("pr", "candidate_sha", "ci_url", "ci_result"):
            after[BASE].pop(key)
    if old != retained or before != after:
        raise ValueError("earlier references changed")
    if entry["spec_ref"] != BASE or (commit != FIRST and entry["pr"] != 235):
        raise ValueError("wrong spec_ref or PR")
    return entry


def check_files(parent: str, commit: str, entry: dict) -> tuple[int, int]:
    raw = git("diff-tree", "-r", "--no-commit-id", "--raw", "--no-renames",
              "--no-abbrev", "--ignore-submodules=none", "-z", parent, commit)
    fields = iter(raw.decode().split("\0")[:-1])
    changed = {}
    for header, path in zip(fields, fields):
        _, mode, _, oid, _ = header.split()
        if path == REGISTER:
            continue
        if path not in ("README.md", "CONTRIBUTING.md") and not path.startswith(("docs/", "tools/")):
            raise ValueError(f"outside organization scope: {path}")
        changed[path] = (mode, oid)

    paths, hashes = entry["file_paths"], entry["sha256"]
    if (not isinstance(paths, list) or not isinstance(hashes, dict) or not paths
            or len(paths) != len(hashes) or set(paths) != set(hashes)):
        raise ValueError("file_paths and sha256 must cover the same unique paths")
    missing = changed.keys() - hashes.keys()
    if missing and commit != FIRST:
        raise ValueError(f"unrecorded changes: {sorted(missing)}")
    for path, expected in hashes.items():
        if path not in changed or changed[path][0] not in ("100644", "100755"):
            raise ValueError(f"expected a changed regular file: {path}")
        blob = git("cat-file", "blob", changed[path][1])
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch: {path}")
    return len(paths), len(changed)


def verify(ref: str) -> None:
    head = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    chain = git("rev-list", "--reverse", "--first-parent", "--parents",
                f"{BASE}..{head}").decode().splitlines()
    if not chain:
        raise ValueError("no #235 commits after baseline")
    previous = references(BASE)
    parent = BASE
    total = changes = 0
    for line in chain:
        commit, *parents = line.split()
        if parents != [parent] or (parent == BASE and commit != FIRST):
            raise ValueError(f"{commit}: need linear history from {BASE}, check shallow clone")
        try:
            rows = references(commit)
            entry = added_entry(previous, rows, parent, commit)
            count, paths = check_files(parent, commit, entry)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{commit}: {exc}") from exc
        total += count
        changes += paths
        note = " (partial historical list)" if count < paths else ""
        print(f"{parent[:12]} -> {commit}  SHA-256 {count}/{paths}{note}")
        parent, previous = commit, rows
    print(f"Verified {len(chain)} commits, {total} hashes, {changes - total} unlisted path changes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ref", nargs="?", default="HEAD", help="local #235 commit (default HEAD)")
    args = parser.parse_args()
    try:
        verify(args.ref)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        print(f"handoff check failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
