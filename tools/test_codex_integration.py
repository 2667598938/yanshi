"""Test integration checks using a tiny local repo. No remote refs or application required."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from check_integration import VERSIONS, migration_heads, preview


def migration(revision, parent):
    return f"revision: str = {revision!r}\ndown_revision = {parent!r}\n"


class MigrationTests(unittest.TestCase):
    def test_heads_and_join_without_executing_scripts(self):
        files = {
            "base.py": migration("base", None) + "raise RuntimeError()\n",
            "a.py": migration("a", "base"),
            "b.py": migration("b", "base"),
        }
        self.assertEqual(migration_heads(files), ["a", "b"])
        files["merge.py"] = migration("merge", ("a", "b"))
        self.assertEqual(migration_heads(files), ["merge"])

    def test_invalid_histories_do_not_report_a_single_head(self):
        base = {"v1.py": migration("v1", None)}
        for extra in (
            {"v2.py": migration("v1", None)},
            {"v2.py": migration("v2", "missing")},
            {"a.py": migration("a", "b"), "b.py": migration("b", "a")},
            {"a.py": "revision = get_version()\ndown_revision = None\n"},
            {"a.py": migration("a", "v1") + "depends_on = 'other'\n"},
            {"a.py": "revision = 'a'\n"},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                migration_heads(base | extra)


class IntegrationTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def commit(self, files):
        for path, content in files.items():
            dest = self.root / path
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_text(content, encoding="utf-8")
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.base = self.commit({VERSIONS + "v1.py": migration("v1", None), "说明 文档.md": "doc\n"})
        self.left = self.commit({VERSIONS + "a.py": migration("a", "v1"), "说明 文档.md": "left\n"})
        self.git("switch", "-q", "--detach", self.base)

    def test_clean_preview_preserves_index_and_worktree(self):
        right = self.commit({"README.md": "[doc](说明%20文档.md)\n"})
        (self.root / "README.md").write_text("staged")
        self.git("add", "README.md")
        (self.root / "README.md").write_text("unstaged")
        index = self.git("write-tree")
        summary, errors = preview(self.left, right, self.root)
        self.assertEqual(errors, [])
        self.assertIn("heads: a", summary[-1])
        self.assertEqual(self.git("write-tree"), index)
        self.assertEqual((self.root / "README.md").read_text(), "unstaged")
        self.assertEqual(self.git("rev-parse", "HEAD"), right)

    def test_clean_git_merge_can_still_have_multiple_heads(self):
        right = self.commit({VERSIONS + "b.py": migration("b", "v1")})
        summary, errors = preview(self.left, right, self.root)
        self.assertIn("0 conflicting paths", summary)
        self.assertEqual(errors, ["expected one migration head, got 2"])

    def test_conflicted_markdown_does_not_hide_the_migration_result(self):
        right = self.commit({"说明 文档.md": "right\n", VERSIONS + "b.py": migration("b", "v1")})
        summary, errors = preview(self.left, right, self.root)
        self.assertIn("conflict: 说明 文档.md", errors)
        self.assertIn("expected one migration head, got 2", errors)
        self.assertIn("documentation check skipped", "\n".join(summary))

    def test_conflicted_migration_is_not_parsed(self):
        right = self.commit({VERSIONS + "a.py": migration("other", "v1")})
        summary, errors = preview(self.left, right, self.root)
        self.assertIn("migration check skipped", "\n".join(summary))
        self.assertEqual(errors, ["conflict: " + VERSIONS + "a.py"])

    def test_new_link_to_deleted_file_is_detected(self):
        self.git("rm", "-q", "说明 文档.md")
        deleted = self.commit({"note.txt": "removed\n"})
        self.git("switch", "-q", "--detach", self.base)
        link = self.commit({"README.md": "[doc](说明%20文档.md)"})
        _, errors = preview(deleted, link, self.root)
        self.assertIn("missing 说明 文档.md", errors[0])


if __name__ == "__main__":
    unittest.main()
