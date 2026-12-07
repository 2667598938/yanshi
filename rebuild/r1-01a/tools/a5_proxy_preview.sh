#!/usr/bin/env bash
set -euo pipefail

output=${1:?Pass the public summary path}
candidate_sha=${GITHUB_SHA:?Set the checked-out candidate SHA}
test_file=rebuild/r1-01a/tests/browser_session_check.py
legacy_python=${YANSHI_A5_LEGACY_PYTHON:?Set the isolated legacy interpreter}
test -x "$legacy_python"
test -x /usr/bin/chromium

# Use the existing browser fixture's immutable image reference.
nginx_image=$(python - "$test_file" <<'PY'
import ast
from pathlib import Path
import re
import sys

tree = ast.parse(Path(sys.argv[1]).read_text())
for statement in tree.body:
    if isinstance(statement, ast.Assign) and any(
        isinstance(target, ast.Name) and target.id == "NGINX_IMAGE" for target in statement.targets
    ):
        image = ast.literal_eval(statement.value)
        if re.fullmatch(r"nginx@sha256:[0-9a-f]{64}", image):
            print(image)
            break
else:
    raise SystemExit("The proxy preview requires the fixture's pinned Nginx image")
PY
)
docker pull "$nginx_image"

private_dir=$(mktemp -d "${RUNNER_TEMP:-/tmp}/a5-proxy-preview.XXXXXX")
trap 'rm -rf -- "$private_dir"' EXIT
raw_junit="$private_dir/raw.xml"
pytest_status=0
registration_case=test_a5_entry_proxy_registration_login_refresh_and_upstream_failure
legacy_case=test_a5_entry_proxy_preserves_legacy_account_during_rollback

YANSHI_A5_PROXY_PREVIEW=1 YANSHI_A5_LEGACY_PYTHON="$legacy_python" \
  python -m pytest -q --tb=no --show-capture=no --junitxml="$raw_junit" \
  "$test_file::$registration_case" "$test_file::$legacy_case" \
  >"$private_dir/pytest.log" 2>&1 || pytest_status=$?

# Public output contains only numeric outcomes and immutable identifiers.
python - "$raw_junit" "$output" "$candidate_sha" "$nginx_image" "$pytest_status" "$registration_case" "$legacy_case" <<'PY'
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

source, destination, candidate, image, status, *expected = sys.argv[1:]
if not re.fullmatch(r"[0-9a-f]{40}", candidate):
    raise SystemExit("Expected a complete candidate SHA")
if not Path(source).is_file():
    raise SystemExit("The proxy preview did not produce a test report")

suite = ET.parse(source).getroot().find("testsuite")
if suite is None:
    raise SystemExit("The proxy preview test report has no suite")
counts = {key: int(suite.attrib[key]) for key in ("tests", "failures", "errors", "skipped")}
summary = {
    "candidate_sha": candidate,
    "nginx_image": image,
    **counts,
    "passed": counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"],
    "exit_code": int(status),
}
Path(destination).write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary))

actual = sorted(case.get("name") for case in suite.findall("testcase"))
if actual != sorted(expected) or summary["passed"] != len(expected) or summary["exit_code"] != 0:
    raise SystemExit("Both proxy preview checks must run and pass, including the legacy control")
PY
