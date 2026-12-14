"""Compare live refs with the 2026-12-12 inventory, or rebuild its file evidence."""

from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs/development"
REPO = "2667598938/yanshi"
ORG = "chore/yanshi-repository-organization-20261212"
RECOVERY = "fix/local-candidate-recovery"
RECOVERY_SHA = "9a89aa829fca8bf29982ea04f6562b4abd1bd34e"
# Ordered stages. The #235 comparison target is historical so later #235
# commits cannot retroactively change the conflict evidence.
REVIEW_ORG = "b5875164a893849f9ea4aff225399e3ad0331de1"
REVIEW_STAGES = {
    "dev": "f778c5caa5facbd83a087724938d2beb121bf4ac",
    "extras": "f07604e28388bbe982323073aac00fa799fd7544",
    "ai-receipt": "0722af9b0fe23b54ffb787926a3d9858e15ddaad",
    "proof-privacy": "a8a4c23aab5ad4319a29e9134788130eb2d61f24",
    "qq-registration": "8589308188324fb6b6bba083d3d15eeec86091f7",
}
REVIEW_CSV = DOCS / "review-paths-2026-12-13.csv"
FOLLOWUP_STAGES = {
    "manual-refund": "ce0173b891e9acc798feb57c6e3e65af7b1e99f2",
    "manual-coupon": "bf11453b745250df9af8fd2da0fd942212fa503d",
    "focus-session": "c0bfff9c425a4fc28d894793a5123146b6ca59f6",
}
FOLLOWUP_CSV = DOCS / "review-followup-2026-12-13.csv"
GUEST_MOBILE_STAGES = {
    "guest-migration": "4b9cb1d56879118e3831b8e754716f356a27a7b2",
    "mobile-fit": "0fb4da41a97b8a457e907e0101f81b5b0265f262",
}
GUEST_MOBILE_CSV = DOCS / "review-guest-mobile-2026-12-13.csv"
REVIEW_BATCHES = (
    (REVIEW_STAGES, REVIEW_CSV, REVIEW_ORG),
    (FOLLOWUP_STAGES, FOLLOWUP_CSV, "5b0c64c35ed5cf01db398edac2c64f52e4d6ceb7"),
    (GUEST_MOBILE_STAGES, GUEST_MOBILE_CSV, "74c8b99872217d71523c4276ac10c1b25856ee64"),
)
REVIEW_HEADS = {
    f"review/yanshi-{name}-20261212": oid
    for stages, _, _ in REVIEW_BATCHES for name, oid in stages.items()
}
CONFLICT_PRS = (228, 230, 231, 232)


def git(*args, root=ROOT, allow_conflicts=False):
    p = subprocess.run(["git", "--no-replace-objects", *args], cwd=root, stdout=subprocess.PIPE)
    if not (allow_conflicts and p.returncode == 1):
        p.check_returncode()
    return p.stdout.decode("utf-8")


def rows(name):
    with (DOCS / f"{name}-2026-12-12.csv").open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate entry: {key}")
        result[key] = value
    return result


def sha(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError(f"invalid Git object ID: {value!r}")
    return value


def baseline():
    branches = list(rows("branches"))
    heads = unique((r["branch"], sha(r["head_sha"])) for r in branches)
    pulls = unique((int(r["pr"]), (r["branch"], r["base"])) for r in branches if r["pr"])
    heads.update(REVIEW_HEADS)
    heads[RECOVERY] = RECOVERY_SHA
    pulls[236] = (RECOVERY, "main")
    return heads, pulls


def read_heads(text):
    def entries():
        for line in text.splitlines():
            oid, ref = line.split("\t")
            if not ref.startswith("refs/heads/") or not ref[11:]:
                raise ValueError(f"expected refs/heads/: {ref!r}")
            yield ref[11:], sha(oid)

    result = unique(entries())
    if not result:
        raise ValueError("empty branch list")
    return result


def read_pulls(text):
    # gh api --paginate may emit consecutive JSON arrays, one per page.
    def entries():
        decoder = json.JSONDecoder()
        remaining = text.strip()
        if not remaining:
            raise ValueError("empty PR export")
        while remaining:
            page, end = decoder.raw_decode(remaining)
            if not isinstance(page, list):
                raise ValueError("expected an array of open PRs")
            remaining = remaining[end:].lstrip()
            for pr in page:
                num, head, base = pr["number"], pr["head"], pr["base"]
                if type(num) is not int or pr["state"] != "open" or type(pr["draft"]) is not bool:
                    raise ValueError(f"invalid open PR: {num!r}")
                if base["repo"]["full_name"] != REPO:
                    raise ValueError(f"wrong target repository for PR {num}")
                source = head["repo"]
                repo = source["full_name"] if source else "(unavailable)"
                yield num, (repo, head["ref"], sha(head["sha"]), base["ref"], pr["draft"])

    return unique(entries())


def differences(label, expected, actual):
    for key in sorted(expected.keys() | actual.keys()):
        if key not in actual:
            yield f"{label} {key}: missing (expected {expected[key]})"
        elif key not in expected:
            yield f"{label} {key}: new {actual[key]}"
        elif expected[key] != actual[key]:
            yield f"{label} {key}: {expected[key]} -> {actual[key]}"


def ref_changes(heads, pulls, organization_sha):
    expected, targets = baseline()
    # Live comparison only. The historical path CSVs stop at #236.
    expected["feat/me-achievement-wall"] = "caa509e921e071d6bf28f5706c5544162b1552a2"
    targets[237] = ("feat/me-achievement-wall", "main")
    expected["feat/campus-layout"] = "24f1703ba29d62fe10ea28a309749f61959ada3e"
    targets[238] = ("feat/campus-layout", "main")
    expected[ORG] = sha(organization_sha)
    targets[235] = (ORG, "main")
    yield from differences("branch", expected, heads)
    if pulls is None:
        return
    # A stacked PR's target is another branch. Use its advertised tip, not
    # the base SHA embedded in a PR response, which may be an older ancestor.
    planned = {
        num: (REPO, branch, expected[branch], base, num not in (230, 231, 232, 235, 237, 238))
        for num, (branch, base) in targets.items()
    }
    yield from differences("PR", planned, pulls)
    for num, (repo, branch, oid, base, _) in sorted(pulls.items()):
        if repo == REPO and heads.get(branch) != oid:
            yield f"PR {num}: head disagrees with remote branch {branch}, refresh both exports"
        if heads.get(base) != expected.get(base) or base not in heads:
            yield f"PR {num}: recheck target {base} at {heads.get(base, 'missing')}"


def tree(ref, root):
    result = {}
    for entry in git("ls-tree", "-rz", ref, root=root).split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            result[path] = meta.split()[-1]
    return result


def merge_base(base, head, root):
    ancestors = git("merge-base", "--all", base, head, root=root).splitlines()
    if len(ancestors) != 1:
        raise ValueError(f"expected one merge base for {base} and {head}")
    ancestor = ancestors[0]
    # A shallow boundary behind the shared ancestor cannot affect this diff.
    # A truncated side branch can hide a second, more recent merge base.
    roots = git("rev-list", "--max-parents=0", base, head, "^" + ancestor, root=root)
    for oid in roots.splitlines():
        header = git("cat-file", "-p", oid, root=root).split("\n\n", 1)[0]
        if "\nparent " in header:
            raise ValueError(f"shallow boundary {oid} inside comparison; deepen both branches")
    return ancestor


def changed_paths(base, head, root):
    ancestor = merge_base(base, head, root)
    raw = git("diff", "--no-renames", "--no-ext-diff", "--name-status", "-z",
              ancestor, head, "--", root=root)
    fields = raw.rstrip("\0").split("\0") if raw else []
    kinds = {"A": "added", "M": "modified", "D": "removed"}
    return ancestor, {path: kinds[op] for op, path in zip(fields[::2], fields[1::2], strict=True)}


def conflict_paths(left, right, root):
    merge_base(left, right, root)
    output = git("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z",
                 left, right, root=root, allow_conflicts=True)
    tree_id, *paths = output.rstrip("\0").split("\0")
    sha(tree_id)
    return set(paths)


def verify_paths(root=ROOT):
    heads, pulls = baseline()
    main = tree(heads["main"], root)
    expected = unique(
        ((int(r["pr"]), r["path"]), (r["change"], r["main_blob"], r["pr_blob"]))
        for r in rows("pr-paths")
    )
    recovery = unique((r["path"], r) for r in rows("recovery-paths"))
    for path, r in recovery.items():
        expected[236, path] = (r["change"], r["main_blob"], r["pr_236_blob"])
    actual = {}
    for num, (branch, target) in sorted(pulls.items()):
        head, base = heads[branch], heads[target]
        ancestor, changes = changed_paths(base, head, root)
        if ancestor != base:
            print(f"PR {num}: merge base {ancestor}, target {target} {base}, {len(changes)} paths")
        candidate = tree(head, root)
        for path, kind in changes.items():
            actual[num, path] = (kind, main.get(path, ""), candidate.get(path, ""))
    print(f"{len(pulls)} pinned PRs, {len(actual)} path records")
    yield from differences("path", expected, actual)

    # The CSV is scoped to #236's own paths, not the entire merged tree.
    for num in CONFLICT_PRS:
        conflicts = conflict_paths(heads[pulls[num][0]], RECOVERY_SHA, root)
        marked = {path for path, row in recovery.items() if str(num) in row["conflicts_with"].split()}
        overlap = conflicts & recovery.keys()
        print(f"PR {num} + 236: {len(overlap)} of {len(conflicts)} conflicts within #236")
        for path in sorted(marked ^ overlap):
            yield f"PR {num} + 236: {path} conflict in Git={path in overlap}, CSV={path in marked}"


def review_matrix(base, stages, targets, root=ROOT):
    """Per-stage deltas, but full pairwise conflicts (even outside the delta)."""
    result = {}
    for name, head in stages.items():
        ancestor, changes = changed_paths(base, head, root)
        if ancestor != base or head == base:
            raise ValueError(f"{name}: expected a strict descendant of {base}")
        conflicts = {}
        for num, other in sorted(targets.items()):
            for path in conflict_paths(head, other, root):
                conflicts.setdefault(path, []).append(str(num))
        for path in changes.keys() | conflicts.keys():
            row = result.setdefault(path, {})
            row[name + "_change"] = changes.get(path, "")
            row[name + "_conflicts"] = " ".join(conflicts.get(path, []))
        base = head
    return result


def review_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        if reader.fieldnames != ["path", *fields]:
            raise ValueError("unexpected review CSV columns")
        for row in reader:
            if None in row or None in row.values() or not row["path"]:
                raise ValueError(f"malformed review CSV row {reader.line_num}")
            yield row["path"], tuple(row[field] for field in fields)


def verify_reviews(root=ROOT):
    heads, pulls = baseline()
    targets = {n: heads[pulls[n][0]] for n in (230, 231, 232, 236)}
    base = heads["main"]
    for stages, path, organization in REVIEW_BATCHES:
        targets[235] = organization
        fields = [name + suffix for name in stages for suffix in ("_change", "_conflicts")]
        expected = unique(review_rows(path, fields))
        rows = review_matrix(base, stages, targets, root)
        actual = {key: tuple(row.get(field, "") for field in fields) for key, row in rows.items()}
        print(f"{path.name}: {len(stages)} stages, {len(targets)} targets, {len(actual)} paths")
        yield from differences(path.name, expected, actual)
        # A new sheet continues the same chain. Its first delta starts at the prior tip.
        base = stages[next(reversed(stages))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("paths", help="recompute historical paths and conflicts locally")
    commands.add_parser("reviews", help="verify review branch deltas and pairwise conflicts")
    refs = commands.add_parser("refs", help="compare branches and optionally open PRs")
    refs.add_argument("--heads", type=Path, help="saved git ls-remote --heads origin output")
    refs.add_argument("--pulls", type=Path, help="GitHub REST open pulls JSON, all pages")
    refs.add_argument("--organization-ref", default="HEAD", help="expected #235 commit (default HEAD)")
    args = parser.parse_args(argv)
    try:
        if args.mode == "paths":
            changes = list(verify_paths())
        elif args.mode == "reviews":
            changes = list(verify_reviews())
        else:
            text = args.heads.read_text("utf-8-sig") if args.heads else git("ls-remote", "--heads", "origin")
            heads = read_heads(text)
            pulls = read_pulls(args.pulls.read_text("utf-8-sig")) if args.pulls else None
            oid = git("rev-parse", "--verify", "--end-of-options", args.organization_ref + "^{commit}").strip()
            scope = f"{len(pulls)} open PRs" if pulls is not None else "PR metadata NOT checked"
            print(f"{len(heads)} branches, {scope}, expected #235 {oid}")
            changes = list(ref_changes(heads, pulls, oid))
    except (OSError, ValueError, TypeError, KeyError, csv.Error, subprocess.CalledProcessError) as exc:
        print(f"inventory check incomplete: {exc}", file=sys.stderr)
        return 2
    for change in changes:
        print(change)
    print(f"{len(changes)} differences")
    return int(bool(changes))


if __name__ == "__main__":
    sys.exit(main())
