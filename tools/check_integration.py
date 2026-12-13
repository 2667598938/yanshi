"""Preview a local merge or inspect Alembic histories without checking out code."""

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


def read_tree(root: Path, tree: str, *, migrations_only: bool = False):
    """Read only Markdown and migration blobs from Git, preserving exact file names."""
    paths = ["--", VERSIONS] if migrations_only else []
    listing = subprocess.check_output(["git", "ls-tree", "-rz", tree, *paths], cwd=root)
    files, blobs = set(), {}
    for entry in listing.rstrip(b"\0").split(b"\0"):
        if not entry:
            continue
        meta, raw_path = entry.split(b"\t", 1)
        path = raw_path.decode()
        files.add(path)
        if path.startswith(VERSIONS) and path.endswith(".py"):
            if meta.split()[0] not in {b"100644", b"100755"}:
                raise ValueError(f"{path}: expected a regular migration file")
            blobs[path] = meta.split()[2]
        elif not migrations_only and path.lower().endswith(".md"):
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


def resolve_commits(root: Path, refs: list[str]) -> list[str]:
    return [
        subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"], cwd=root
        ).decode().strip()
        for ref in refs
    ]


def report_heads(migrations: dict[str, str]) -> tuple[str, list[str]]:
    heads = migration_heads(migrations)
    summary = f"{len(migrations)} migrations, heads: {', '.join(heads) or 'none'}"
    errors = [] if len(heads) == 1 else [f"expected one migration head, got {len(heads)}"]
    return summary, errors


def preview_migrations(refs: list[str], root: Path = ROOT):
    """Overlay script changes relative to one common base, never picking a conflict winner."""
    if not refs:
        raise ValueError("specify at least one commit")
    commits = resolve_commits(root, refs)
    summary, snapshots = [], []
    for commit in commits:
        _, _, scripts = read_tree(root, commit, migrations_only=True)
        result, errors = report_heads(scripts)
        summary.append(f"{commit}: {result}")
        if len(commits) == 1:
            return summary, errors
        snapshots.append(scripts)

    bases = subprocess.check_output(
        ["git", "merge-base", "--all", "--octopus", *commits], cwd=root
    ).decode().splitlines()
    if len(bases) != 1:
        raise ValueError("a unique common ancestor is required for a migration comparison")
    summary.append(f"common ancestor: {bases[0]}")
    _, _, base = read_tree(root, bases[0], migrations_only=True)
    # Compare each input to the same base. An unchanged copy must not undo a peer's edit.
    combined = base.copy()
    conflicts = []
    for path in sorted(set(base).union(*snapshots)):
        changes = {scripts.get(path) for scripts in snapshots}
        changes.discard(base.get(path))
        if None in changes:
            conflicts.append(f"migration removed or renamed, review manually: {path}")
        elif len(changes) > 1:
            conflicts.append(f"conflicting migration edits: {path}")
        elif changes:
            combined[path] = changes.pop()
    if conflicts:
        summary.append("combined migration check skipped due to ambiguous paths")
        return summary, conflicts
    result, errors = report_heads(combined)
    return [*summary, f"combined: {result}"], errors


def document_variants(root, commits, conflicts, docs, compare_docs):
    """Only substitute whole, same-path documents. Never interpret conflict markers."""
    if not any(path.lower().endswith(".md") for path in conflicts):
        return [("", docs)]
    if not compare_docs or len(conflicts) != 1 or conflicts[0] not in docs:
        return []
    path = conflicts[0]
    variants = []
    for side, commit in zip(("left", "right"), commits):
        entry = subprocess.check_output(
            ["git", "--literal-pathspecs", "ls-tree", "-z", commit, "--", path], cwd=root
        )
        if not entry.startswith((b"100644 blob ", b"100755 blob ")):
            return []
        oid = entry.split(b"\t", 1)[0].split()[-1].decode()
        content = subprocess.check_output(["git", "cat-file", "blob", oid], cwd=root)
        variants.append((f"[{side} {commit[:12]}] ", docs | {path: content.decode("utf-8-sig")}))
    return variants


def preview(left: str, right: str, root: Path = ROOT, *, compare_docs: bool = False):
    commits = resolve_commits(root, [left, right])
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
    variants = document_variants(root, commits, conflicts, docs, compare_docs)
    if not variants:
        summary.append("documentation check skipped due to Markdown conflicts")
        if compare_docs:
            summary.append("comparison requires a single conflict in a regular Markdown file on both sides")
    else:
        # Older PR pairs predate the archive index. Still check every resolved target.
        indexed = ARCHIVE_INDEX in files or any(
            subprocess.check_output(["git", "ls-tree", commit, "--", ARCHIVE_INDEX], cwd=root)
            for commit in commits
        )
        def line_count(path: str) -> int:
            # The working tree can be unrelated to either input. Read only referenced blobs.
            contents = subprocess.check_output(["git", "cat-file", "blob", f"{tree}:{path}"], cwd=root)
            return len(contents.splitlines())

        if not indexed:
            summary.append("both inputs predate the archive index")
        if len(variants) > 1:
            summary.append(f"comparing whole-file alternatives for {conflicts[0]} (conflict unresolved)")
        for label, pages in variants:
            broken, links, _ = check(files, pages, require_archive_index=indexed, line_count=line_count)
            errors.extend(label + problem for problem in broken)
            summary.append(f"{label}{len(pages)} Markdown files, {links} local links, {len(broken)} errors")
    if any(path.startswith(VERSIONS) for path in conflicts):
        summary.append("migration check skipped due to migration conflicts")
    else:
        result, problems = report_heads(migrations)
        summary.append(result)
        errors.extend(problems)
    return summary, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--compare-docs", action="store_true",
        help="check each side of a sole Markdown conflict in the merged tree, keeping the conflict",
    )
    mode.add_argument(
        "--migrations-only", action="store_true",
        help="inspect migration scripts from one or more commits, ignoring other files",
    )
    parser.add_argument("refs", metavar="REF", nargs="+")
    args = parser.parse_args()
    if not args.migrations_only and len(args.refs) != 2:
        parser.error("use exactly two commits for a merge preview, or pass --migrations-only")
    try:
        if args.migrations_only:
            summary, errors = preview_migrations(args.refs)
        else:
            summary, errors = preview(*args.refs, compare_docs=args.compare_docs)
    except (OSError, ValueError, SyntaxError, subprocess.CalledProcessError) as exc:
        print(f"Cannot check integration: {exc}", file=sys.stderr)
        return 2
    print(*summary, sep="\n")
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
