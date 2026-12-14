"""Reproduce the #18 archive counts from fixed Git objects without extracting ZIPs."""

import csv
import hashlib
import io
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = "89aee4c75d0fcfc61aec987359e27d28b3112d67"
ROUND = "44b998928b7d97142bce4cc0f833376b47e954d4"
FOUNDATION = "b0d6890084e7aafdd37fdee7c362078150bdc97a"
BASE = "docs/specification-baseline/review-archives"
ORIGINALS = f"{BASE}/historical-originals"
EVIDENCE = f"{BASE}/R-HIST-round2"
F4 = "yanshi-F4-04-review.zip"


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=ROOT,
        env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
    )


def blob(path, ref=MAIN):
    return git("cat-file", "blob", f"{ref}:{path}")


def table(name):
    data = blob(f"{ORIGINALS}/inventory/{name}-inventory.csv")
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def signature(row):
    return int(row["bytes"]), row["sha256"]


def verify_bytes(data, row, label):
    require((len(data), hashlib.sha256(data).hexdigest()) == signature(row), label)


def verify_archives(archives):
    folder = f"{ORIGINALS}/zips"
    paths = git("ls-tree", "-rz", "--name-only", MAIN, "--", folder).decode().split("\0")[:-1]
    verified = set()
    for path in paths:
        name = path.removeprefix(folder + "/")
        verify_bytes(blob(path), archives[name], f"ZIP mismatch: {name}")
        verified.add(name)
    require(len(verified) == 38, "expected 38 original ZIPs")

    delta = json.loads(blob(f"{EVIDENCE}/remote-readback-delta.json"))["checks"]
    require(Counter(r["ref"] for r in delta) == {ROUND: 3, FOUNDATION: 4}, "unexpected source refs")
    for row in delta:
        name = row["name"]
        data = blob(row["path"], row["ref"])
        verify_bytes(data, archives[name], f"round 2 ZIP mismatch: {name}")
        size, digest = signature(archives[name])
        require(row["pass_"] and row["observed_bytes"] == size and
                row["expected_sha256"] == row["observed_sha256"] == digest,
                f"round 2 record mismatch: {name}")
        if row["ref"] == ROUND:
            require(data == blob(row["path"]), f"main copy changed: {name}")
        verified.add(name)
    require(len(verified) == 45 and F4 not in verified, "unexpected set of ZIPs")
    print("ZIP records verified: 38 + 7 = 45/49. Original F4-04 and 3 restricted entries pending.")
    return verified


def verify_members(inventory, verified, archives):
    rows = table("archive-member")
    expected = {r["name"]: int(r["member_count"]) for r in inventory["archives"]}
    require(Counter(r["archive"] for r in rows) == expected, "member count mismatch")
    # Count standalone rows, not distinct hashes or the number of matching members.
    standalone = [signature(r) for r in inventory["standalone"]]

    def count(parents):
        keys = {signature(r) for r in rows if r["archive"] in parents}
        return sum(key in keys for key in standalone)

    counts = count(expected), count(verified | {F4}), count(verified)
    require(len(standalone) == 96 and counts == (78, 78, 77), "standalone matches changed")
    print("Standalone rows matching member metadata: 78/96 overall, 77/96 with verified ZIPs.")

    mapping = json.loads(blob(f"{BASE}/path-map-F4-04.json"))
    source, = [r for r in mapping["source_archives"] if r["version"] == "F4-04"]
    require(source["sha256"] == archives[F4]["sha256"] and source["entries"] == 47,
            "F4-04 source inventory mismatch")
    mapped = [r for r in mapping["mappings"] if r["version"] == "F4-04"]
    members = Counter((r["member"], signature(r)) for r in rows if r["archive"] == F4)
    targets = Counter(("yanshi-F4-04-review/" + r["source"], signature(r)) for r in mapped)
    require(targets == members and len({r["target"] for r in mapped}) == len(mapped) == 47,
            "F4-04 member mapping mismatch")
    for row in mapped:
        path = row["target"]
        require(git("rev-parse", f"{MAIN}:{path}").decode().strip() == row["git_blob_sha"],
                f"F4-04 blob mismatch: {path}")
        verify_bytes(blob(path), row, f"F4-04 digest mismatch: {path}")
    print("F4-04 mapped files: 47/47. This does not verify the original ZIP.")


def verify_round():
    entries = blob(f"{EVIDENCE}/SHA256SUMS.txt").decode().splitlines()
    available = git("ls-tree", "-z", "--name-only", f"{MAIN}:{EVIDENCE}").decode().split("\0")
    missing = []
    for line in entries:
        digest, name = line.split()
        if name not in available:
            missing.append(name)
        else:
            require(hashlib.sha256(blob(f"{EVIDENCE}/{name}")).hexdigest() == digest,
                    f"round 2 file mismatch: {name}")
    require(len(entries) == 6 and missing == ["disposition.json"], "round 2 coverage changed")
    print("Round 2 files: 5/6. disposition.json missing. HIST remains open.")


def main():
    for ref in (MAIN, ROUND, FOUNDATION):
        git("cat-file", "-e", ref + "^{commit}")
    inventory = json.loads(blob(f"{BASE}/unified-inventory-20261202/inventory.json"))
    archives = {r["name"]: r for r in inventory["archives"]}

    def index(rows):
        return Counter((r["name"], signature(r), int(r["member_count"])) for r in rows)

    require(len(archives) == 49 and index(archives.values()) == index(table("archive")),
            "archive inventories differ")
    verified = verify_archives(archives)
    verify_members(inventory, verified, archives)
    verify_round()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit(2)
    except (KeyError, ValueError) as exc:
        print(f"Evidence mismatch: {exc}", file=sys.stderr)
        sys.exit(1)
