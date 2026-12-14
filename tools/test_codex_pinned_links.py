"""Exercise historical link validation with a disposable Git repository."""

import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from check_pinned_links import check, main


class PinnedLinkTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        (self.root / "docs").mkdir()
        self.path = self.root / "docs" / "A B.md"
        self.path.write_text("# 接手\n# 接手\n", encoding="utf-8")
        self.git("add", "docs")
        self.tree = self.git("write-tree")
        self.sha = self.git("-c", "user.name=Test", "-c", "user.email=test@example.org",
                            "commit-tree", self.tree, "-m", "fixture")
        self.base = "https://github.com/2667598938/yanshi"
        self.blob = f"{self.base}/blob/{self.sha}/docs/A%20B.md"
        self.path.write_text("# New\n", encoding="utf-8")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, text=True).strip()

    def run_check(self, *urls):
        return check(self.root, {"input.md": "\n".join(f"[x]({url})" for url in urls)})

    def test_historical_file_even_after_worktree_change(self):
        self.assertEqual(self.run_check(
            self.blob + "#L1-L2", self.blob + "#%E6%8E%A5%E6%89%8B-1",
            f"{self.base}/commit/{self.sha}", f"{self.base}/tree/{self.sha}/docs/",
            f"{self.base}/tree/{self.sha}",
        ), ([], {}, "pinned links: 5, revisions: 1"))

    def test_invalid_ranges_and_heading_report_source(self):
        errors, missing, _ = self.run_check(*(self.blob + frag for frag in
                                             ("#L0", "#L2-L1", "#L3", "#new")))
        self.assertFalse(missing)
        self.assertEqual(len(errors), 4)
        self.assertIn("input.md:3:", errors[2])
        self.assertIn("file length: 2", errors[2])
        self.assertIn("missing heading", errors[3])

    def test_wrong_object_types_and_nonliteral_paths(self):
        urls = [self.blob.replace("/blob/", "/tree/"), self.blob.rsplit("/", 1)[0],
                self.blob.replace("A%20B", "a%20b"), self.blob.replace("A%20B", "*"),
                self.blob.replace("docs/", "docs/../docs/"), f"{self.base}/commit/{self.tree}"]
        errors, missing, _ = self.run_check(*urls)
        self.assertFalse(missing)
        self.assertEqual(len(errors), len(urls))

    def test_skip_code_unpinned_and_other_hosts(self):
        docs = {"input.md": f"`[bad]({self.blob}#L9)`\n~~~\n[x]({self.blob}#L9)\n~~~"}
        self.assertEqual(check(self.root, docs)[2], "pinned links: 0, revisions: 0")
        self.assertEqual(self.run_check(
            self.blob.replace(self.sha, "main"), self.blob.replace("github.com", "github.com.test"),
            self.blob.replace("yanshi", "other"), f"{self.base}/pull/235",
        )[2], "pinned links: 0, revisions: 0")

    def test_pr_body_and_missing_revision_are_distinct_from_broken_links(self):
        body = self.root / "body.md"
        args = ["--pr-body", str(body)]
        unavailable = "a" * 40
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(self.root, []), 0)
            body.write_text(f"[bad]({self.blob}#L3)\n", encoding="utf-8")
            self.assertEqual(main(self.root, args), 1)
            self.assertIn("<PR>:1:", err.getvalue())
            with body.open("a", encoding="utf-8") as stream:
                stream.write(f"[unknown]({self.base}/commit/{unavailable})\n" * 2)
            self.assertEqual(main(self.root, args), 2)
            self.assertEqual(err.getvalue().count(f"unavailable revision {unavailable}"), 1)
