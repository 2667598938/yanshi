"""Run #234 against local Git objects. Never migrate a caller-supplied database."""

import argparse
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SOURCE = "b45d41461066a55b39070834ddd1bcc3e39f40c5"
TARGETS = {
    "main": "89aee4c75d0fcfc61aec987359e27d28b3112d67",
    "230": "82329decb6ee7ae238042fa256ab4f87926cc8eb",
    "236": "9a89aa829fca8bf29982ea04f6562b4abd1bd34e",
}


def unpack(commit, dest):
    with tempfile.TemporaryFile() as stream:
        subprocess.run(
            ["git", "archive", "--format=tar", commit, "server"],
            cwd=ROOT, stdout=stream, check=True,
        )
        stream.seek(0)
        with tarfile.open(fileobj=stream) as archive:
            archive.extractall(dest, filter="data")
    server = dest / "server"
    if (server / ".env").exists():
        raise ValueError("Refusing to load an archived .env")
    return server


def exercise(folder, commit, env, source=None):
    server = unpack(commit, folder)
    database = folder / "fixture.sqlite"
    if source:
        with sqlite3.connect(source) as old, sqlite3.connect(database) as new:
            old.backup(new)
        shutil.copyfile(source.parent / "orders.json", folder / "orders.json")
    isolated = dict(env, DATABASE_URL="sqlite:///" + database.as_posix())
    for args in (["upgrade", "head"], ["check"]):
        subprocess.run(
            [sys.executable, "-I", "-m", "alembic", *args],
            cwd=server, env=isolated, check=True,
        )
    stage = "check" if source else "seed"
    result = subprocess.run(
        [sys.executable, "-I", str(HERE / "orders.py"), stage],
        cwd=server, env=isolated,
    )
    if stage == "check" and result.returncode == 3:
        return False
    result.check_returncode()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", help="Full SHA of a reviewed, trusted local commit")
    parser.add_argument("--page-fixture", type=Path, help="New JSON file for a single candidate's Vue tests")
    args = parser.parse_args()
    if args.page_fixture and not args.candidate:
        parser.error("--page-fixture requires --candidate")
    if args.page_fixture and args.page_fixture.exists():
        parser.error("--page-fixture must point to a new file")
    targets = TARGETS
    if args.candidate is not None:
        if not re.fullmatch("[0-9a-f]{40}", args.candidate):
            parser.error("expected a full lowercase commit SHA")
        targets = {"candidate": args.candidate}
    for sha in (SOURCE, *targets.values()):
        subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=ROOT, check=True)

    with tempfile.TemporaryDirectory(prefix="yanshi-234-") as tmp:
        root = Path(tmp).resolve()
        env = {
            "PATH": os.defpath,
            "HOME": str(root),
            "ENVIRONMENT": "test",
            "JWT_SECRET": secrets.token_hex(32),
            "AI_KEY_ENC_SECRET": secrets.token_hex(32),
        }
        exercise(root / "old", SOURCE, env)
        if args.page_fixture:
            env["REPLAY_234_PAGES"] = "1"
        failed = []
        for name, sha in targets.items():
            print(name, sha, flush=True)
            if not exercise(root / name, sha, env, root / "old/fixture.sqlite"):
                failed.append(name)
        if args.page_fixture:
            pages = json.loads((root / "candidate/pages.json").read_text(encoding="utf-8"))
            with args.page_fixture.open("x", encoding="utf-8") as output:
                json.dump({"commit": args.candidate, "modes": pages}, output, indent=2)
                output.write("\n")
        print("Legacy coupon checks failed:", ", ".join(failed) or "none")
        return 3 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
