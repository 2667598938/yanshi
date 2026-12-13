"""Check Yanshi commit, blob and tree permalinks against local Git history."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from functools import cache
from pathlib import Path
from urllib.parse import unquote, urlsplit

from check_docs import INLINE, LINE_RANGE, LINK, ROOT, heading_ids, markdown_lines

PIN = re.compile(r"/2667598938/yanshi/(commit|blob|tree)/([0-9a-fA-F]{40})(?:/(.*))?")


def links(source):
    for number, line in markdown_lines(source):
        for match in LINK.finditer(INLINE.sub("", line)):
            url = urlsplit(match[1] or match[2])
            if url.scheme not in ("http", "https") or url.netloc.lower() != "github.com":
                continue
            pin = PIN.fullmatch(url.path)
            if pin:
                kind, sha, path = pin.groups()
                yield number, kind, sha.lower(), unquote(path or ""), unquote(url.fragment)


def git(root, *args, optional=False):
    result = subprocess.run(
        ["git", "--no-replace-objects", "--literal-pathspecs", *args],
        cwd=root, capture_output=True, env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )
    if result.returncode:
        if optional:
            return None
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result.stdout


def check(root, documents):
    @cache
    def kind_of(sha):
        return git(root, "cat-file", "-t", sha, optional=True)

    @cache
    def entry(sha, path):
        raw = git(root, "ls-tree", "-z", sha, "--", path)
        if not raw:
            return None, None
        meta, name = raw.rstrip(b"\0").split(b"\t", 1)
        if name != path.encode():
            return None, None
        _, kind, oid = meta.decode().split()
        return kind, oid

    @cache
    def contents(oid):
        return git(root, "cat-file", "blob", oid)

    @cache
    def headings(oid):
        return heading_ids(contents(oid).decode("utf-8-sig"))

    errors, missing, commits = [], {}, set()
    count = 0
    for page, source in sorted(documents.items()):
        for line, kind, sha, path, fragment in links(source):
            count += 1
            commits.add(sha)
            location = f"{page}:{line}: {sha}"
            if kind_of(sha) is None:
                missing.setdefault(sha, f"{page}:{line}")
                continue
            if kind_of(sha) != b"commit\n":
                errors.append(f"{location}: expected commit")
                continue
            if kind == "commit":
                if path:
                    errors.append(f"{location}: unexpected commit suffix /{path}")
                continue
            if kind == "tree":
                path = path.removesuffix("/")
                if not path:
                    continue
            location += f":{path}"
            if "\0" in path or any(part in ("", ".", "..") for part in path.split("/")):
                errors.append(f"{location}: invalid path")
                continue
            actual, oid = entry(sha, path)
            if actual != kind:
                errors.append(f"{location}: expected {kind}, found {actual or 'no entry'}")
                continue
            if not fragment or kind != "blob":
                continue
            location += f"#{fragment}"
            if span := LINE_RANGE.fullmatch(fragment):
                first, last = int(span[1]), int(span[2] or span[1])
                total = len(contents(oid).splitlines())
                if not 1 <= first <= last <= total:
                    errors.append(f"{location}: invalid line range (file length: {total})")
            elif path.lower().endswith(".md") and fragment not in headings(oid):
                errors.append(f"{location}: missing heading or anchor")
    return errors, missing, f"pinned links: {count}, revisions: {len(commits)}"


def main(root=ROOT, argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pr-body", type=Path, help="also check a local Markdown copy of the PR body")
    args = parser.parse_args(argv)
    try:
        paths = git(root, "ls-files", "-z", "--cached").decode().split("\0")
        docs = {path: (root / path).read_text(encoding="utf-8-sig")
                for path in paths if path.lower().endswith(".md")}
        if args.pr_body:
            docs["<PR>"] = args.pr_body.read_text(encoding="utf-8-sig")
        errors, missing, summary = check(root, docs)
    except (OSError, ValueError) as exc:
        print(f"Cannot check pinned links: {exc}", file=sys.stderr)
        return 2
    print(f"{summary}, {len(errors)} errors, {len(missing)} unavailable revisions")
    for error in errors:
        print(error, file=sys.stderr)
    for sha, source in sorted(missing.items()):
        print(f"{source}: unavailable revision {sha}", file=sys.stderr)
    return 2 if missing else int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
