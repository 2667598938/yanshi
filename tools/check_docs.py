"""Validate tracked Markdown file links and the Yanshi document indexes offline."""

from __future__ import annotations

import posixpath
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "docs/specification-baseline"
ARCHIVE_INDEX = "docs/history/source-links.md"
# These original package indexes retain their package-relative paths and hashes.
PACKAGE_INDEXES = {
    f"{BASELINE}/review-archives/F5/README.md",
    f"{BASELINE}/review-archives/v2.7.15/README.md",
    f"{BASELINE}/spec/104-f3-v2.7.7-review.md",
}
SECTIONS = ("docs/development", "docs/operations", "docs/product", "docs/history")
LINK = re.compile(r'\]\(\s*(?:<([^>\n]+)>|((?:[^()\s]|\([^()\n]*\))+))(?:\s+["\'][^"\']*["\'])?\s*\)')
INLINE = re.compile(r"(`+).*?\1")


def local_links(source: str):
    """Yield line number and path for inline links and images, excluding code."""
    fence = None
    for number, line in enumerate(source.splitlines(), 1):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker[1]
            if not fence:
                fence = token
            elif token.startswith(fence) and not line[marker.end():].strip():
                fence = None
            continue
        if fence:
            continue
        for match in LINK.finditer(INLINE.sub("", line)):
            url = urlsplit(match[1] or match[2])
            if not url.scheme and not url.netloc and url.path:
                yield number, unquote(url.path)


def check(files: set[str], documents: dict[str, str], *, require_archive_index=True):
    targets = files | {str(d) for f in files for d in PurePosixPath(f).parents}
    errors = []
    count = 0
    remapped = set()
    outbound = {}
    for page, source in sorted(documents.items()):
        links = outbound[page] = set()
        for line, path in local_links(source):
            count += 1
            target = posixpath.normpath(posixpath.join(posixpath.dirname(page), path))
            if target not in targets and page in PACKAGE_INDEXES and path.startswith(("spec/", "contracts/")):
                target = posixpath.normpath(posixpath.join(BASELINE, path))
                remapped.add(target)
            if target not in targets:
                errors.append(f"{page}:{line}: missing {path} (resolved to {target})")
            links.add(target)

    if require_archive_index:
        for target in sorted(remapped - outbound.get(ARCHIVE_INDEX, set())):
            errors.append(f"{ARCHIVE_INDEX}: missing original package link to {target}")
    for folder in SECTIONS:
        index = f"{folder}/README.md"
        pages = {
            path for path in files
            if posixpath.dirname(path) == folder and path.lower().endswith((".md", ".csv"))
        }
        for page in sorted(pages - {index} - outbound.get(index, set())):
            errors.append(f"{index}: missing entry for {page}")
    return errors, count, len(remapped)


def audit(root: Path = ROOT):
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    files = set(raw.decode("utf-8").strip("\0").split("\0"))
    documents = {
        path: (root / path).read_text(encoding="utf-8-sig")
        for path in files if path.lower().endswith(".md")
    }
    errors, count, archived = check(files, documents)
    return errors, f"{len(documents)} Markdown files, {count} local links, {archived} package targets"


def main() -> int:
    try:
        errors, summary = audit()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Cannot check documentation: {exc}", file=sys.stderr)
        return 2
    print(f"{summary}, {len(errors)} errors")
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
