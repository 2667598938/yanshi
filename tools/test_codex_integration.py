"""Test integration checks using a tiny local repo. No remote refs or application required."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from check_integration import VERSIONS, migration_heads, preview, preview_migrations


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

    def test_compare_docs_checks_both_versions_in_merged_context(self):
        path = "说明 文档.md"
        left = self.commit({path: "# New\n[ok](other.md)\n"})
        self.git("switch", "-q", "--detach", self.base)
        right = self.commit({path: "# Old\n[broken](gone.md)\n",
                             "other.md": "[incoming](说明%20文档.md#new)\n"})
        (self.root / path).write_text("local edit")
        index = self.git("write-tree")
        for a, b, bad_side in ((left, right, "right"), (right, left, "left")):
            summary, errors = preview(a, b, self.root, compare_docs=True)
            self.assertIn("conflict: " + path, errors)
            self.assertTrue(any("2 local links, 0 errors" in item for item in summary))
            self.assertEqual(len(errors), 3)
            for problem in errors[1:]:
                self.assertTrue(problem.startswith(f"[{bad_side} {right[:12]}] "))
            self.assertIn("missing gone.md", "\n".join(errors))
            self.assertIn("missing heading", "\n".join(errors))
            self.assertIn("heads: v1", summary[-1])
        self.assertEqual((self.root / path).read_text(), "local edit")
        self.assertEqual(self.git("write-tree"), index)
        self.assertEqual(self.git("rev-parse", "HEAD"), right)

    def test_both_sides_valid_still_reports_conflict(self):
        right = self.commit({"说明 文档.md": "right"})
        summary, errors = preview(self.left, right, self.root, compare_docs=True)
        self.assertEqual(errors, ["conflict: 说明 文档.md"])
        self.assertEqual(sum("0 errors" in line for line in summary), 2)

    def test_compare_docs_skips_delete_modify_and_mixed_conflicts(self):
        self.git("rm", "-q", "说明 文档.md")
        deleted = self.commit({"note.txt": "removed"})
        self.git("switch", "-q", "--detach", self.base)
        mixed = self.commit({"说明 文档.md": "right", VERSIONS + "a.py": "broken"})
        for right in (deleted, mixed):
            summary, errors = preview(self.left, right, self.root, compare_docs=True)
            self.assertIn("conflict: 说明 文档.md", errors)
            self.assertIn("documentation check skipped", "\n".join(summary))
            self.assertFalse(any("local links" in item for item in summary))

    def test_compare_docs_clean_path_uses_normal_checks(self):
        right = self.commit({"README.md": "[missing](gone.md)"})
        self.assertEqual(preview(self.left, right, self.root, compare_docs=True),
                         preview(self.left, right, self.root))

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

    def test_renamed_section_and_shorter_file_in_preview_use_merged_contents(self):
        shared = self.commit({"guide.md": "## Old\n", "src.txt": "first\nsecond\n"})
        left = self.commit({"guide.md": "## New\n", "src.txt": "first"})
        self.git("switch", "-q", "--detach", shared)
        right = self.commit({"index.md": "[topic](guide.md#old) [source](src.txt#L2)"})
        # Both links resolve in the current checkout, but break in the merged tree.
        _, errors = preview(left, right, self.root)
        self.assertEqual(len(errors), 2)
        self.assertIn("guide.md#old: missing heading", errors[0])
        self.assertIn("src.txt#L2: invalid line range (file length: 1)", errors[1])
        self.assertEqual((self.root / "src.txt").read_text(), "first\nsecond\n")

    def test_three_independent_heads_ignore_other_conflicts_and_input_order(self):
        second = self.commit({VERSIONS + "b.py": migration("b", "v1"), "说明 文档.md": "right"})
        self.git("switch", "-q", "--detach", self.base)
        third = self.commit({VERSIONS + "c.py": migration("c", "v1") + "raise RuntimeError()\n"})
        (self.root / "untracked.md").write_text("leave alone")
        status = self.git("status", "--porcelain")
        for refs in ([self.left, second, third], [third, self.left, second]):
            summary, errors = preview_migrations(refs, self.root)
            self.assertEqual(summary[-1], "combined: 4 migrations, heads: a, b, c")
            self.assertIn(f"common ancestor: {self.base}", summary)
            self.assertEqual(errors, ["expected one migration head, got 3"])
        self.assertEqual(self.git("rev-parse", "HEAD"), third)
        self.assertEqual(self.git("status", "--porcelain"), status)

    def test_shared_additions_and_one_sided_edits_preserve_a_join(self):
        right = self.commit({
            VERSIONS + "a.py": migration("a", "v1"),
            VERSIONS + "v1.py": migration("v1", None) + "# historical edit\n",
            VERSIONS + "b.py": migration("b", "v1"),
            VERSIONS + "join.py": migration("join", ("a", "b")),
        })
        summary, errors = preview_migrations([right, self.left, self.base], self.root)
        self.assertEqual((summary[-1], errors), ("combined: 4 migrations, heads: join", []))

    def test_different_edits_of_one_script_require_review(self):
        right = self.commit({VERSIONS + "a.py": migration("a", "v1") + "# different SQL\n"})
        summary, errors = preview_migrations([self.left, right], self.root)
        self.assertEqual(errors, ["conflicting migration edits: " + VERSIONS + "a.py"])
        self.assertIn("skipped", summary[-1])

    def test_deleted_script_is_not_silently_restored(self):
        self.git("mv", VERSIONS + "v1.py", VERSIONS + "renamed.py")
        right = self.commit({})
        _, errors = preview_migrations([self.left, right], self.root)
        self.assertEqual(errors, ["migration removed or renamed, review manually: " + VERSIONS + "v1.py"])

    def test_distinct_paths_cannot_introduce_the_same_revision(self):
        right = self.commit({VERSIONS + "other.py": migration("a", "v1")})
        with self.assertRaisesRegex(ValueError, "duplicate revision a"):
            preview_migrations([self.left, right], self.root)

    def test_symlink_is_not_a_migration_script(self):
        path = VERSIONS + "v1.py"
        blob = self.git("rev-parse", self.base + ":" + path)
        self.git("update-index", "--cacheinfo", f"120000,{blob},{path}")
        tree = self.git("write-tree")
        head = self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit-tree", tree, "-p", self.base, "-m", "link")
        with self.assertRaisesRegex(ValueError, "regular migration file"):
            preview_migrations([head], self.root)

    def test_migration_cli_requires_opt_in_and_uses_distinct_exit_codes(self):
        tools = self.root / "tools"
        tools.mkdir()
        for filename in ("check_docs.py", "check_integration.py"):
            shutil.copyfile(Path(__file__).with_name(filename), tools / filename)
        script = tools / "check_integration.py"
        right = self.commit({VERSIONS + "b.py": migration("b", "v1")})

        def cli(*args):
            return subprocess.run([sys.executable, script, *args], cwd=self.root,
                                  capture_output=True, text=True)

        self.assertEqual(cli("--migrations-only", self.left).returncode, 0)
        fork = cli("--migrations-only", self.left, right, self.base)
        self.assertEqual(fork.returncode, 1)
        self.assertIn("heads: a, b", fork.stdout)
        self.assertEqual(cli(self.left, right, self.base).returncode, 2)
        self.assertEqual(cli("--migrations-only", "missing-ref").returncode, 2)


if __name__ == "__main__":
    unittest.main()
