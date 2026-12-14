"""Test #235 verification without depending on the runner's checkout history."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import check_handoff as check


class HistoryTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def commit(self):
        self.register.write_text(json.dumps({"current_checkpoint": {"references": self.rows}}))
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def record(self, text):
        self.doc.write_bytes(text.encode())
        self.rows.append({
            "task_id": check.TASK, "code_base_ref": self.git("rev-parse", "HEAD"),
            "spec_ref": self.base, "pr": 235, "file_paths": [self.path],
            "sha256": {self.path: hashlib.sha256(text.encode()).hexdigest()},
        })

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.register = self.root / check.REGISTER
        self.register.parent.mkdir(parents=True)
        self.path = "docs/示 例.md"
        self.doc = self.root / self.path
        self.rows = [{"task_id": "older"}]
        self.base = self.commit()
        self.record("one\n")
        del self.rows[-1]["pr"]
        self.rows.reverse()
        (self.root / "README.md").write_text("historical omission")
        self.first = self.commit()
        mocks = patch.multiple(check, ROOT=self.root, BASE=self.base, FIRST=self.first)
        mocks.start()
        self.addCleanup(mocks.stop)
        self.record("two\n")

    def verify(self, ref="HEAD"):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            check.verify(ref)
        return out.getvalue()

    def test_historical_blobs_and_second_commit_supplement(self):
        self.rows[0].update(pr=235, candidate_sha=self.first, ci_url="link", ci_result="success")
        self.rows[0], self.rows[1] = self.rows[1], self.rows[0]
        second = self.commit()
        self.record("three")
        self.commit()
        self.doc.write_text("staged")
        self.git("add", ".")
        index = self.git("write-tree")
        self.doc.write_text("dirty")
        with patch.object(check, "SECOND", second):
            self.assertIn("3 commits, 3 hashes, 1 unlisted path changes", self.verify())
        self.assertEqual(index, self.git("write-tree"))
        self.assertEqual("dirty", self.doc.read_text())

    def test_wrong_hash_reports_original_commit_and_path(self):
        self.doc.write_text("changed")
        bad = self.commit()
        self.record("later")
        self.commit()
        with self.assertRaisesRegex(ValueError, bad + ".*SHA-256 mismatch.*示 例"):
            self.verify()

    def test_duplicate_parent(self):
        self.rows.append(self.rows[-1])
        self.commit()
        with self.assertRaisesRegex(ValueError, "duplicate code_base_ref"):
            self.verify()

    def test_lost_legacy_record(self):
        del self.rows[1]
        self.commit()
        with self.assertRaisesRegex(ValueError, "earlier references changed"):
            self.verify()

    def test_rewritten_evidence(self):
        self.rows[0]["sha256"][self.path] = "0" * 64
        self.commit()
        with self.assertRaisesRegex(ValueError, "earlier references changed"):
            self.verify()

    def test_omitted_change_after_first_commit(self):
        (self.root / "README.md").write_text("missing")
        self.commit()
        with self.assertRaisesRegex(ValueError, "unrecorded changes.*README"):
            self.verify()

    def test_out_of_scope_even_if_hashed(self):
        (self.root / "server").mkdir()
        (self.root / "server/app.py").write_bytes(b"")
        self.rows[-1]["file_paths"].append("server/app.py")
        self.rows[-1]["sha256"]["server/app.py"] = hashlib.sha256(b"").hexdigest()
        self.commit()
        with self.assertRaisesRegex(ValueError, "outside organization scope"):
            self.verify()

    def test_missing_history_and_option_like_ref(self):
        for ref in (self.base, "missing-ref", "--help"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                self.verify(ref)
