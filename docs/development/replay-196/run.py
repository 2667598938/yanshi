"""Replay five pinned trees with a shared main toolchain. No install, fetch or checkout."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HISTORY = "129c66bd031e1f71a7d07bf8a0d578f2ffc81d89"
REFS = (
    HISTORY,
    "89aee4c75d0fcfc61aec987359e27d28b3112d67",
    "82329decb6ee7ae238042fa256ab4f87926cc8eb",
    "9a89aa829fca8bf29982ea04f6562b4abd1bd34e",
    "0fb4da41a97b8a457e907e0101f81b5b0265f262",
)


def git(*args):
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT)


def check_report(path, tag, status):
    report = json.loads(path.read_text(encoding="utf-8"))
    failures = set() if tag == HISTORY[:8] else {
        "点击矩阵格子", "从已有二刷", "不同科目", "套卷和二刷视图", "套卷在第二页", "二刷在第二页"
    }
    if tag == "82329dec":
        failures.update(["新增挖空卡片", "分数趋势是"])
    files = {"original.test.js": failures}
    if failures:
        files["selector.test.js"] = failures - {"点击矩阵格子"}
    if status != int(bool(failures)) or len(report["testResults"]) != len(files):
        raise RuntimeError(f"unexpected Vitest outcome: {path}")
    for suite in report["testResults"]:
        name = Path(suite["name"]).name
        expected = files.pop(name)
        tests = suite["assertionResults"]
        failed = [t["title"] for t in tests if t["status"] == "failed"]
        passed = sum(t["status"] == "passed" for t in tests)
        print(tag, name, f"{passed}/15")
        if (len(tests) != 15 or passed + len(failed) != 15 or len(failed) != len(expected)
                or any(sum(title.startswith(prefix) for title in failed) != 1 for prefix in expected)):
            raise RuntimeError(f"unexpected failures in {path}: {failed}")


def main():
    if not __debug__:
        raise SystemExit("run without -O")
    modules = Path(sys.argv[1]).resolve(strict=True)
    if not (modules / ".bin/vitest").is_file():
        raise SystemExit("expected web/node_modules with Vitest")
    for ref in REFS:
        git("cat-file", "-e", ref + "^{commit}")
    # #165 incorporates #166 with an identical tree.
    if git("rev-parse", HISTORY + "^{tree}").strip() != b"b8993f2e1be82f33922168ce68cdb32743f1cbb4":
        raise RuntimeError("unexpected historical tree")
    work = Path(tempfile.mkdtemp(prefix="papers-"))
    print("Evidence:", work, flush=True)
    env = dict(PATH=os.environ["PATH"], HOME=str(work), ENVIRONMENT="test",
               DATABASE_URL="sqlite:///:memory:")
    old_web = work / HISTORY[:8] / "web"
    original = git("show", HISTORY + ":web/tests/review-v3.test.js")
    for ref in REFS:
        tag = ref[:8]
        root = work / tag
        root.mkdir()
        archive = root / "source.tar"
        git("archive", "--output=" + str(archive), ref, "server", "web")
        subprocess.run(["tar", "-xf", archive], cwd=root, check=True)
        archive.unlink()
        server, web = root / "server", root / "web"
        (web / "node_modules").symlink_to(modules, target_is_directory=True)
        shutil.copyfile(HERE / "paper_api.py", server / "app/tests/paper_api.py")
        tests = ["app/tests/paper_api.py"]
        if ref == HISTORY:
            tests += ["app/tests/test_v3_endpoints.py::test_" + case for case in (
                "paper_scores_unique_and_filter", "manual_score_does_not_change_credited_historic_starlight",
                "paper_history_passes_the_legacy_window_without_mixing_accounts",
            )]
        subprocess.run([sys.executable, "-m", "pytest", "-qs", "--tb=short", *tests],
                       cwd=server, env={**env, "PAPER_REF": tag}, check=True)
        shutil.copyfile(server / "paper-pages.json", old_web / f"tests/pages-{tag}.json")
        (web / "tests/original.test.js").write_bytes(original)
        cases = ["tests/original.test.js"]
        if ref != HISTORY:
            cases.append("tests/selector.test.js")
            (web / cases[-1]).write_bytes(original.replace(
                '[aria-label="刷次"]'.encode(), b".form-grid select"
            ))
        report = root / "vitest.json"
        result = subprocess.run(["node_modules/.bin/vitest", "run", *cases, "--reporter=json",
                                 f"--outputFile={report}"], cwd=web, env=env)
        check_report(report, tag, result.returncode)

    shutil.copyfile(HERE / "paper_views.js", old_web / "tests/paper_views.test.js")
    subprocess.run(["node_modules/.bin/vitest", "run", "tests/paper_views.test.js"],
                   cwd=old_web, env=env, check=True)


if __name__ == "__main__":
    main()
