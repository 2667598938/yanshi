"""Preview a pair of local commits without touching branches, the index or the worktree."""

from __future__ import annotations

import argparse
import ast
import graphlib
import io
import subprocess
import sys
from pathlib import Path

from check_docs import ARCHIVE_INDEX, ROOT, check

VERSIONS = "server/alembic/versions/"


def migration_heads(sources: dict[str, str]) -> list[str]:
    """Read Alembic literals without importing unreviewed modules or opening a DB."""
    graph = {}
    for path, source in sources.items():
        fields = {}
        for stmt in ast.parse(source, filename=path).body:
            if isinstance(stmt, ast.AnnAssign):
                targets = [stmt.target]
            elif isinstance(stmt, ast.Assign):
                targets = stmt.targets
            else:
                continue
            for target in targets:
                if isinstance(target, ast.Name) and target.id in {"revision", "down_revision", "depends_on"}:
                    if target.id in fields:
                        raise ValueError(f"{path}: repeated {target.id}")
                    fields[target.id] = ast.literal_eval(stmt.value)
        revision = fields.get("revision")
        if not isinstance(revision, str) or not revision or "down_revision" not in fields:
            raise ValueError(f"{path}: missing revision or down_revision")
        if revision in graph:
            raise ValueError(f"{path}: duplicate revision {revision}")
        if fields.get("depends_on") is not None:
            raise ValueError(f"{path}: verify depends_on with Alembic")
        parents = fields["down_revision"]
        if parents is None:
            parents = ()
        if isinstance(parents, str):
            parents = (parents,)
        if not isinstance(parents, (list, tuple)) or not all(isinstance(p, str) and p for p in parents):
            raise ValueError(f"{path}: invalid down_revision")
        graph[revision] = parents

    referenced = {parent for parents in graph.values() for parent in parents}
    missing = referenced - graph.keys()
    if missing:
        raise ValueError(f"missing parents: {sorted(missing)}")
    graphlib.TopologicalSorter(graph).prepare()  # Also rejects cycles outside the live chain.
    return sorted(graph.keys() - referenced)


def read_tree(root: Path, tree: str):
    """Read only Markdown and migration blobs from Git, preserving exact file names."""
    listing = subprocess.check_output(["git", "ls-tree", "-rz", tree], cwd=root)
    files, blobs = set(), {}
    for entry in listing.rstrip(b"\0").split(b"\0"):
        if not entry:
            continue
        meta, raw_path = entry.split(b"\t", 1)
        path = raw_path.decode()
        files.add(path)
        if path.lower().endswith(".md") or (path.startswith(VERSIONS) and path.endswith(".py")):
            blobs[path] = meta.split()[2]
    data = subprocess.check_output(
        ["git", "cat-file", "--batch"], cwd=root, input=b"".join(oid + b"\n" for oid in blobs.values())
    )
    stream = io.BytesIO(data)
    docs, migrations = {}, {}
    for path, oid in blobs.items():
        actual, kind, size = stream.readline().split()
        if actual != oid or kind != b"blob":
            raise ValueError(f"{path}: expected a Git blob")
        contents = stream.read(int(size)).decode("utf-8-sig")
        if stream.read(1) != b"\n":
            raise ValueError(f"{path}: incomplete blob")
        if path.lower().endswith(".md"):
            docs[path] = contents
        elif not path.endswith("/__init__.py"):
            migrations[path] = contents
    return files, docs, migrations


def preview(left: str, right: str, root: Path = ROOT):
    commits = [
        subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], cwd=root
        ).decode().strip()
        for ref in (left, right)
    ]
    result = subprocess.run(
        ["git", "merge-tree", "--write-tree", "-z", "--name-only", "--no-messages", *commits],
        cwd=root, stdout=subprocess.PIPE,
    )
    if result.returncode not in (0, 1):
        result.check_returncode()
    tree, *conflicts = result.stdout.decode().rstrip("\0").split("\0")
    if not tree or (result.returncode and not conflicts):
        raise ValueError("Git could not produce a usable comparison")
    files, docs, migrations = read_tree(root, tree)
    errors = [f"conflict: {path}" for path in conflicts]
    summary = [f"{commits[0]} + {commits[1]}", f"{len(conflicts)} conflicting paths"]
    if any(path.lower().endswith(".md") for path in conflicts):
        summary.append("documentation check skipped due to Markdown conflicts")
    else:
        # Older PR pairs predate the archive index. Still check every resolved target.
        indexed = ARCHIVE_INDEX in files or any(
            subprocess.check_output(["git", "ls-tree", commit, "--", ARCHIVE_INDEX], cwd=root)
            for commit in commits
        )
        broken, links, _ = check(files, docs, require_archive_index=indexed)
        if not indexed:
            summary.append("both inputs predate the archive index")
        errors.extend(broken)
        summary.append(f"{len(docs)} Markdown files, {links} local links, {len(broken)} errors")
    if any(path.startswith(VERSIONS) for path in conflicts):
        summary.append("migration check skipped due to migration conflicts")
    else:
        heads = migration_heads(migrations)
        summary.append(f"{len(migrations)} migrations, heads: {', '.join(heads) or 'none'}")
        if len(heads) != 1:
            errors.append(f"expected one migration head, got {len(heads)}")
    return summary, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left")
    parser.add_argument("right")
    args = parser.parse_args()
    try:
        summary, errors = preview(args.left, args.right)
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as exc:
        print(f"Cannot check integration: {exc}", file=sys.stderr)
        return 2
    print(*summary, sep="\n")
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
