"""Offline checks for audit evidence. No repository history or registry required."""

import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_dependency_audit as audit

LOG = """5 moderate severity vulnerabilities
##[group]Run npm audit --audit-level=high --registry=https://registry.npmjs.org
##[endgroup]
# npm audit report
glob  <=14.0.5
Severity: moderate
example GHSA-qxr8-q827-836c
example GHSA-c6wh-w8c3-cv3g
node_modules/glob
  node_modules/js-beautify
    node_modules/@vue/test-utils
minimatch  7.0.0 - 11.0.7
Severity: moderate
example GHSA-g3hv-75wg-m249
example GHSA-c859-jr93-m5j4
node_modules/minimatch
  node_modules/editorconfig
5 moderate severity vulnerabilities
##[group]Run npm run build
"""


class AuditTests(unittest.TestCase):
    def test_actions_and_gh_logs_ignore_install_summary(self):
        for prefix in ("", "frontend\t审计\t"):
            log = "\n".join(prefix + "2026-12-12T23:09:22.1234567Z " + line
                            for line in LOG.splitlines())
            self.assertEqual(audit.report(log), audit.BASELINE)

    def test_same_count_changes(self):
        for before, after, field in (
            ("qxr8", "aaaa", "advisories"),
            ("glob  <=", "other  <=", "advisories"),
            ("node_modules/glob", "node_modules/other", "paths"),
            ("Severity: moderate", "Severity: high", "severity"),
            ("level=high", "level=critical", "command"),
        ):
            with self.subTest(field=field):
                result = audit.report(LOG.replace(before, after, 1))
                self.assertNotEqual(result[field], audit.BASELINE[field])

    def test_changed_totals_including_zero(self):
        for summary in ("found 0 vulnerabilities", "1 high severity vulnerability",
                        "6 vulnerabilities (5 moderate, 1 high)"):
            header = "" if summary.startswith("found") else "# npm audit report\n"
            result = audit.report(f"{audit.COMMAND}\n{header}{summary}")
            self.assertEqual(result["summary"], summary)
            self.assertNotEqual(result, audit.BASELINE)

    def test_incomplete_or_ambiguous(self):
        for log in ("found 0 vulnerabilities", LOG + LOG, LOG.split("  node_modules/editor")[0],
                    LOG.replace("# npm audit report", "npm error 500"),
                    LOG.replace("# npm audit report", "found 0 vulnerabilities"),
                    LOG.replace("# npm audit report", "##[group]Run something else")):
            with self.assertRaises(ValueError):
                audit.report(log)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(audit, "ROOT", Path(folder)):
            def git(*args):
                subprocess.run(["git", *args], cwd=folder, capture_output=True, check=True)

            git("init")
            path = Path(folder) / "file"
            path.write_text("one")
            git("add", "file")
            git("-c", "user.email=test@example.org", "-c", "user.name=test", "commit", "-m", "test")
            blobs = {"file": audit.git("rev-parse", "HEAD:file")}
            log = Path(folder) / "job.log"
            log.write_text(LOG)
            with patch.object(audit, "BLOBS", blobs), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                path.write_text("uncommitted")
                self.assertEqual(audit.main(["--log", str(log)]), 0)
                log.write_text(LOG.replace("editorconfig", "other"))
                self.assertEqual(audit.main(["HEAD", "--log", str(log)]), 1)
                log.write_text("found 0 vulnerabilities")
                self.assertEqual(audit.main(["--log", str(log)]), 2)
                self.assertEqual(audit.main(["--", "--help"]), 2)
                blobs["missing"] = "0" * 40
                self.assertEqual(audit.main([]), 1)


if __name__ == "__main__":
    unittest.main()
