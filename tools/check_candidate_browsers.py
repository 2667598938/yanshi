"""Run the cross-channel Chromium checks after building web/dist.

From the repository root, use Docker and the server browser-test Python environment:
    python tools/check_candidate_browsers.py

Strict by default. Draft PRs can run only integrated slices. Never
report a partial branch run as a combined candidate or an independent audit.
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
IMAGES = "web/tests/mistake_recovery_browser_check.py"
SFU = "web/tests/sfu_disabled_browser_check.py"
ORDERS = "tools/confirmed_queue_browser_check.py"
REVIEWS = "tools/pending_reviews_browser_check.py"
REVIEW_INPUTS = (
    "server/app/services/review_pages.py",
    "web/src/composables/useReviewQueue.js",
)
PENDING = "server/alembic/versions/4ec0fdf293ac_pending_mistake_uploads.py"
EXPECTED = {
    IMAGES: {
        "test_reclaim_while_another_device_is_offline",
        "test_backup_restores_both_images_after_reclaim",
        "test_current_slot_survives_cross_device_cleanup",
    },
    SFU: {"test_disabled_legacy_room[390]", "test_disabled_legacy_room[1366]"},
    ORDERS: {"test_confirmed[390]", "test_confirmed[1280]"},
    REVIEWS: {"test_pending_reviews[refund]", "test_pending_reviews[marketing]"},
}


def select_checks(root, current_tree):
    def contains(path, marker):
        return marker in (root / path).read_text(encoding="utf-8")

    selected = []
    if (
        not current_tree
        or (root / IMAGES).exists()
        or contains("web/src/sync/attachments.js", "function releaseUploads(")
    ):
        selected.append(IMAGES)
    if (
        not current_tree
        or (root / SFU).exists()
        or contains("web/src/views/RoomsView.vue", "sfuUnavailable")
    ):
        selected.append(SFU)
    if not current_tree or (
        contains("server/app/routers/admin.py", "MANUAL_PENDING")
        and contains("web/src/views/AdminCockpitView.vue", "confirmed-orders")
    ):
        selected.append(ORDERS)
    if not current_tree or all((root / name).is_file() for name in REVIEW_INPUTS):
        selected.append(REVIEWS)
    required = selected + list(REVIEW_INPUTS) if REVIEWS in selected else selected
    missing = [name for name in required if not (root / name).is_file()]
    require_pending = not current_tree or (root / PENDING).is_file()
    if IMAGES in selected and require_pending and not (root / PENDING).is_file():
        missing.append(PENDING)
    if missing:
        raise SystemExit(f"Missing candidate inputs: {missing}")
    return selected, require_pending


def verify_report(path, selected):
    report = ElementTree.parse(path)
    for tag in ("failure", "error", "skipped"):
        if report.find(f".//{tag}") is not None:
            raise SystemExit(f"Candidate browser report contains {tag}")
    for name in selected:
        cases = {
            c.get("name")
            for c in report.findall(".//testcase")
            if c.get("classname", "").split(".")[-1] == Path(name).stem
        }
        missing = EXPECTED[name] - cases
        if missing:
            raise SystemExit(f"{name} missing cases: {sorted(missing)}")
        print(f"{name}: {len(cases)} passed")


def run_queue_postgres(env, report, checks):
    # An additional, targeted run of the repository's disposable 17.12 fixture.
    # The normal wallet and browser jobs still run their entire suites in CI.
    subprocess.run(
        [
            "bash",
            "server/scripts/check_postgres_room_migration.sh",
            "--runtime",
            "--rootdir=..",
            *("../" + path for path in checks),
            "-k",
            " or ".join(Path(path).stem for path in checks),
            "-vv",
            "--tb=short",
            f"--junitxml={report}",
        ],
        cwd=ROOT,
        env=dict(env, REVIEW_TEST_DATABASE="postgresql"),
        check=True,
    )
    verify_report(report, checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--current-tree",
        action="store_true",
        help="only for draft PRs, not for release acceptance",
    )
    args = parser.parse_args()
    selected, pending = select_checks(ROOT, args.current_tree)
    for name in EXPECTED:
        if name not in selected:
            print(f"Not integrated in this tree: {name}")
    if not selected:
        return
    if not (ROOT / "web/dist/index.html").is_file():
        raise SystemExit("Build web/dist first")
    if "YANSHI_TEST_ROOM_SOCKET" in os.environ:
        raise SystemExit("Run separately from the PostgreSQL fixture")
    env = dict(
        os.environ,
        REVIEW_TEST_DATABASE="sqlite",
        ROOM_SFU_ENABLED="false",
        COMMERCE_ONLINE_ENABLED="false",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
        MISTAKE_REQUIRE_PENDING="1" if pending else "0",
    )
    if IMAGES in selected:
        print("Require stable pending slots:", pending, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "results.xml"
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-vv",
                "--tb=short",
                f"--junitxml={xml}",
                *(str(ROOT / name) for name in selected),
            ],
            check=True,
            cwd=ROOT / "server",
            env=env,
        )
        verify_report(xml, selected)
        queues = [path for path in (REVIEWS, ORDERS) if path in selected]
        if queues:
            run_queue_postgres(env, Path(tmp) / "reviews-postgres.xml", queues)
    if not args.current_tree:
        print("Strict candidate browser checks passed (SQLite + PostgreSQL).")


if __name__ == "__main__":
    main()
