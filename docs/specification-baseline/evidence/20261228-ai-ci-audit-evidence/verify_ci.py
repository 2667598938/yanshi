"""Run from the checkout root with PyYAML to verify the release gates."""

from pathlib import Path

import yaml

jobs = yaml.safe_load(Path(".github/workflows/ci.yml").read_text())["jobs"]
backend = jobs["backend"]
audit = jobs["backend-audit"]
assert "needs" not in audit and "needs" not in backend
for job in (backend, audit):
    assert not job.get("continue-on-error") and "if" not in job
    assert job["defaults"]["run"]["working-directory"] == "server"
    assert not any(step.get("continue-on-error") for step in job["steps"])
steps = [step.get("run", "") for step in backend["steps"]]
assert backend["timeout-minutes"] == 35
assert "python -m pytest -q" in steps
assert any("python -m alembic check" in step for step in steps)
assert any("pillow_backport.py install" in step for step in steps)
scans = [step for step in audit["steps"] if "pip_audit" in step.get("run", "")]
assert len(scans) == 1
assert "if" not in scans[0]
assert scans[0]["run"].splitlines() == [
    "pip install pip-audit==2.10.1",
    'python -m pip_audit -r requirements.lock --progress-spinner off --format json -o "$RUNNER_TEMP/pip-audit.json"',
]
upload = audit["steps"][-1]
assert upload["uses"].startswith("actions/upload-artifact@")
assert upload["if"] == "${{ !cancelled() }}"
assert upload["with"]["if-no-files-found"] == "error"
assert upload["with"]["path"] == "${{ runner.temp }}/pip-audit.json"
print("PASS independent strict audit, evidence upload, full tests, native and migrations")
