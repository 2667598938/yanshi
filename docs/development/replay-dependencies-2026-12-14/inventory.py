#!/usr/bin/env python3
"""Reproduce the 2026-12-14 dependency PR handoff without changing refs."""

import json
import subprocess
import sys


MAIN = "89aee4c75d0fcfc61aec987359e27d28b3112d67"
PRS = {
    "#239": (
        "7bd71cab7f9f213368a413f8d21b9a029eda951c",
        {"web/package.json", "web/package-lock.json"},
    ),
    "#240": (
        "f827ec1a911aa3e45b1121f966442fa2e23fe262",
        {"web/package.json", "web/package-lock.json"},
    ),
    "#241": (
        "c71ce2d969191f4747f5be661d4694345f9993e8",
        {"server/requirements.txt"},
    ),
}
TARGETS = {
    "#235": "f05eaab35e87ac58437124024354ac01ea995c52",
    "#236": "9a89aa829fca8bf29982ea04f6562b4abd1bd34e",
    "#237": "caa509e921e071d6bf28f5706c5544162b1552a2",
    "#238": "24f1703ba29d62fe10ea28a309749f61959ada3e",
}
EXPECTED_CONFLICTS = {
    ("#239", "#235"): set(),
    ("#239", "#236"): set(),
    ("#239", "#237"): set(),
    ("#239", "#238"): set(),
    ("#240", "#235"): set(),
    ("#240", "#236"): set(),
    ("#240", "#237"): {"web/package-lock.json"},
    ("#240", "#238"): {"web/package-lock.json"},
    ("#241", "#235"): set(),
    ("#241", "#236"): set(),
    ("#241", "#237"): set(),
    ("#241", "#238"): set(),
    ("#239", "#240"): set(),
    ("#239", "#241"): set(),
    ("#240", "#241"): set(),
}


def git(*args, check=True):
    return subprocess.run(
        ["git", *args], check=check, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=False,
    )


def show(ref, path):
    return git("show", f"{ref}:{path}").stdout.decode()


def paths(left, right):
    return set(git("diff", "--name-only", left, right).stdout.decode().splitlines())


def conflicts(left, right):
    result = git(
        "merge-tree", "--write-tree", "-z", "--name-only", "--no-messages",
        left, right, check=False,
    )
    if result.returncode not in (0, 1):
        raise RuntimeError(result.stderr.decode().strip())
    fields = [field.decode() for field in result.stdout.split(b"\0") if field]
    if not fields:
        raise RuntimeError("git merge-tree did not return a tree")
    return set(fields[1:])


def package_version(ref, package):
    package_json = json.loads(show(ref, "web/package.json"))
    return package_json["dependencies"][package]


def lock_version(ref, package):
    lock = json.loads(show(ref, "web/package-lock.json"))
    return lock["packages"][f"node_modules/{package}"]["version"]


def pinned_versions(ref, path):
    result = {}
    for line in show(ref, path).splitlines():
        if "==" in line and not line.startswith((" ", "#")):
            name, version = line.split("==", 1)
            result[name] = version.split()[0]
    return result


def main():
    problems = []
    for label, (ref, expected_paths) in PRS.items():
        parents = git("show", "-s", "--format=%P", ref).stdout.decode().split()
        actual_paths = paths(MAIN, ref)
        print(f"{label}: {ref[:8]} parent={','.join(p[:8] for p in parents)} paths={sorted(actual_paths)}")
        if parents != [MAIN]:
            problems.append(f"{label}: expected parent {MAIN}, found {parents}")
        if actual_paths != expected_paths:
            problems.append(f"{label}: expected paths {sorted(expected_paths)}, found {sorted(actual_paths)}")

    versions = {
        "#239": (package_version(PRS["#239"][0], "@fontsource/inter"),
                 lock_version(PRS["#239"][0], "@fontsource/inter")),
        "#240": (package_version(PRS["#240"][0], "vue-router"),
                 lock_version(PRS["#240"][0], "vue-router")),
    }
    print(f"#239: declaration={versions['#239'][0]} lock={versions['#239'][1]}")
    print(f"#240: declaration={versions['#240'][0]} lock={versions['#240'][1]}")
    if versions["#239"] != ("^5.3.1", "5.3.1"):
        problems.append(f"#239: unexpected versions {versions['#239']}")
    if versions["#240"] != ("^5.7.0", "5.7.0"):
        problems.append(f"#240: unexpected versions {versions['#240']}")

    direct = pinned_versions(PRS["#241"][0], "server/requirements.txt")
    locked = pinned_versions(PRS["#241"][0], "server/requirements.lock")
    expected_direct = {"fastapi": "0.167.0", "uvicorn": "0.56.0", "boto3": "1.44.23"}
    expected_locked = {"fastapi": "0.165.1", "uvicorn": "0.55.0", "boto3": "1.44.19"}
    print("#241 direct: " + ", ".join(f"{name}={direct.get(name)}" for name in expected_direct))
    print("#241 lock:   " + ", ".join(f"{name}={locked.get(name)}" for name in expected_locked))
    if {name: direct.get(name) for name in expected_direct} != expected_direct:
        problems.append("#241: direct requirements changed")
    if {name: locked.get(name) for name in expected_locked} != expected_locked:
        problems.append("#241: lock no longer matches the documented old versions")

    workflow = show(MAIN, ".github/workflows/ci.yml")
    dockerfile = show(MAIN, "deploy/azure/Dockerfile.api")
    commands = (
        "pip install --require-hashes -r requirements.lock",
        "python -m pip_audit -r requirements.lock --progress-spinner off",
    )
    for command in commands:
        if command not in workflow:
            problems.append(f"workflow no longer contains: {command}")
    if "pip install --require-hashes -r requirements.lock" not in dockerfile:
        problems.append("API image no longer installs requirements.lock")
    print("#241 install source: workflow=lock, audit=lock, API image=lock")

    refs = {label: ref for label, (ref, _) in PRS.items()} | TARGETS
    for pair, expected in EXPECTED_CONFLICTS.items():
        actual = conflicts(refs[pair[0]], refs[pair[1]])
        print(f"{pair[0]} + {pair[1]}: {len(actual)} conflicts {sorted(actual)}")
        if actual != expected:
            problems.append(f"{pair[0]} + {pair[1]}: expected {sorted(expected)}, found {sorted(actual)}")

    if problems:
        print("ERROR: " + "; ".join(problems), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
