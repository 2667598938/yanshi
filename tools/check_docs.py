"""Validate tracked Markdown file links and the Yanshi document indexes offline."""

from __future__ import annotations

import html
import posixpath
import re
import subprocess
import sys
from collections.abc import Callable
from functools import cache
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
LINE_RANGE = re.compile(r"L([0-9]+)(?:-L?([0-9]+))?")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+)")
ANCHOR = re.compile(r"""<a\s+[^>]*?\b(?:id|name)=["']([^"']+)["']""", re.I)


def markdown_lines(source: str):
    """Keep source line numbers but ignore fenced examples."""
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
        if not fence:
            yield number, line


def local_links(source: str):
    """Yield decoded file paths and fragments, including same-page links."""
    for number, line in markdown_lines(source):
        for match in LINK.finditer(INLINE.sub("", line)):
            url = urlsplit(match[1] or match[2])
            if not url.scheme and not url.netloc and (url.path or url.fragment):
                yield number, unquote(url.path), unquote(url.fragment)


def heading_ids(source: str) -> set[str]:
    """Resolve the hash-style headings and explicit anchors used in this repository."""
    ids, explicit = set(), set()
    for _, line in markdown_lines(source):
        explicit.update(ANCHOR.findall(INLINE.sub("", line)))
        match = HEADING.match(line)
        if not match:
            continue
        text = re.sub(r"[ \t]+#+[ \t]*$", "", match[1]).strip()
        text = html.unescape(re.sub(r"<[^>]+>", "", LINK.sub("", text)))
        slug = re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")
        anchor = slug
        suffix = 0
        while anchor in ids:
            suffix += 1
            anchor = f"{slug}-{suffix}"
        ids.add(anchor)
    return ids | explicit


def check(
    files: set[str],
    documents: dict[str, str],
    *,
    require_archive_index=True,
    line_count: Callable[[str], int] | None = None,
):
    @cache
    def headings(path: str):
        return heading_ids(documents[path])

    @cache
    def length(path: str):
        if path in documents:
            return len(documents[path].splitlines())
        if line_count is None:
            raise ValueError(f"{path}: cannot check source lines without file contents")
        return line_count(path)

    targets = files | {str(d) for f in files for d in PurePosixPath(f).parents}
    errors = []
    count = 0
    remapped = set()
    outbound = {}
    for page, source in sorted(documents.items()):
        links = outbound[page] = set()
        for line, path, fragment in local_links(source):
            count += 1
            target = posixpath.normpath(posixpath.join(posixpath.dirname(page), path)) if path else page
            if target not in targets and page in PACKAGE_INDEXES and path.startswith(("spec/", "contracts/")):
                target = posixpath.normpath(posixpath.join(BASELINE, path))
                remapped.add(target)
            if target not in targets:
                errors.append(f"{page}:{line}: missing {path} (resolved to {target})")
                continue
            if path:
                links.add(target)
            if not fragment or target not in files:
                continue
            location = f"{page}:{line}: {target}#{fragment}"
            if span := LINE_RANGE.fullmatch(fragment):
                first, last = int(span[1]), int(span[2] or span[1])
                total = length(target)
                if not 1 <= first <= last <= total:
                    errors.append(f"{location}: invalid line range (file length: {total})")
            elif target in documents and fragment not in headings(target):
                errors.append(f"{location}: missing heading or anchor")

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

    def line_count(path: str) -> int:
        dest = root / path
        if dest.is_symlink() or not dest.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"{path}: cannot count lines outside the checkout or via a symlink")
        with dest.open("rb") as stream:
            return sum(1 for _ in stream)

    errors, count, archived = check(files, documents, line_count=line_count)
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
