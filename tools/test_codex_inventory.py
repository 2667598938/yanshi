"""Offline inventory checks. The live repository and GitHub credentials are not needed."""

import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_inventory as inventory

OID = "1" * 40


def pull(number, ref, oid, base, draft=True):
    return {
        "number": number, "state": "open", "draft": draft,
        "head": {"ref": ref, "sha": oid, "repo": {"full_name": inventory.REPO}},
        "base": {"ref": base, "sha": "0" * 40, "repo": {"full_name": inventory.REPO}},
    }


class RefTests(unittest.TestCase):
    def setUp(self):
        self.heads, targets = inventory.baseline()
        self.heads["feat/me-achievement-wall"] = "caa509e921e071d6bf28f5706c5544162b1552a2"
        targets[237] = ("feat/me-achievement-wall", "main")
        self.heads["feat/campus-layout"] = "24f1703ba29d62fe10ea28a309749f61959ada3e"
        targets[238] = ("feat/campus-layout", "main")
        self.heads[inventory.ORG] = OID
        targets[235] = (inventory.ORG, "main")
        self.prs = {
            n: (inventory.REPO, branch, self.heads[branch], base, n < 230 or n in (233, 236))
            for n, (branch, base) in targets.items()
        }

    def changes(self):
        return list(inventory.ref_changes(self.heads, self.prs, OID))

    def test_complete_baseline_and_separate_organization_tip(self):
        self.assertEqual((len(self.heads), len(self.prs)), (218, 31))
        self.assertEqual(self.changes(), [])
        self.heads[inventory.ORG] = "2" * 40
        self.assertTrue(any("PR 235: head disagrees" in line for line in self.changes()))

    def test_live_increments_do_not_rewrite_path_snapshot(self):
        heads, targets = inventory.baseline()
        self.assertNotIn("feat/me-achievement-wall", heads)
        self.assertNotIn("feat/campus-layout", heads)
        self.assertNotIn(237, targets)
        self.assertNotIn(238, targets)
        self.prs[237] = (*self.prs[237][:4], True)
        self.assertEqual([line.split(":")[0] for line in self.changes()], ["PR 237"])
        self.heads["feat/me-achievement-wall"] = "3" * 40
        self.assertTrue(any("PR 237: head disagrees" in line for line in self.changes()))
        self.heads["feat/me-achievement-wall"] = "caa509e921e071d6bf28f5706c5544162b1552a2"
        self.prs[237] = (*self.prs[237][:4], False)
        self.prs[238] = (*self.prs[238][:4], True)
        self.assertEqual([line.split(":")[0] for line in self.changes()], ["PR 238"])
        self.heads["feat/campus-layout"] = "4" * 40
        self.assertTrue(any("PR 238: head disagrees" in line for line in self.changes()))

    def test_review_snapshot_counts_without_git_history(self):
        counts = self.snapshot_counts(inventory.REVIEW_STAGES, inventory.REVIEW_CSV, 378, 8)
        self.assertEqual(counts, [
            [339, 105, 4, 7, 1, 75],
            [25, 107, 4, 7, 1, 75],
            [8, 107, 4, 7, 1, 75],
            [14, 107, 4, 7, 1, 75],
            [12, 107, 4, 7, 1, 79],
        ])

    def test_followup_snapshot_keeps_inherited_conflicts(self):
        counts = self.snapshot_counts(inventory.FOLLOWUP_STAGES, inventory.FOLLOWUP_CSV, 174, 150)
        self.assertEqual(counts, [
            [8, 107, 4, 7, 1, 81],
            [9, 109, 4, 7, 1, 83],
            [10, 109, 4, 7, 1, 85],
        ])

    def test_guest_mobile_stages_retain_exact_focus_conflicts(self):
        counts = self.snapshot_counts(inventory.GUEST_MOBILE_STAGES, inventory.GUEST_MOBILE_CSV, 167, 160)
        self.assertEqual(counts, [[3, 109, 4, 7, 1, 85], [4, 109, 4, 7, 1, 85]])

        def conflicts(sheet, stages, stage):
            fields = [s + suffix for s in stages for suffix in ("_change", "_conflicts")]
            index = fields.index(stage + "_conflicts")
            return {path: values[index] for path, values in inventory.review_rows(sheet, fields)
                    if values[index]}

        focus = conflicts(inventory.FOLLOWUP_CSV, inventory.FOLLOWUP_STAGES, "focus-session")
        for stage in inventory.GUEST_MOBILE_STAGES:
            self.assertEqual(conflicts(inventory.GUEST_MOBILE_CSV, inventory.GUEST_MOBILE_STAGES, stage), focus)

    def snapshot_counts(self, stages, path, total, inherited):
        fields = [s + suffix for s in stages for suffix in ("_change", "_conflicts")]
        rows = inventory.unique(inventory.review_rows(path, fields))
        self.assertEqual(len(rows), total)
        # Conflicts may predate the first stage in the sheet.
        self.assertEqual(sum(not any(row[::2]) for row in rows.values()), inherited)
        self.assertTrue(all(any(row) for row in rows.values()))
        counts = []
        for i in range(0, len(fields), 2):
            changes = [row[i] for row in rows.values() if row[i]]
            self.assertLessEqual(set(changes), {"added", "modified", "removed"})
            conflicts = [row[i + 1].split() for row in rows.values()]
            targets = ["230", "231", "232", "235", "236"]
            for nums in conflicts:
                self.assertEqual(nums, [n for n in targets if n in nums])
            counts.append([len(changes), *(sum(n in nums for nums in conflicts) for n in targets)])
        return counts

    def test_changed_parent_in_stack_and_missing_and_added_branch(self):
        parent = self.prs[207][1]
        self.heads[parent] = "3" * 40
        del self.heads["audit/continuous"]
        self.heads["other"] = OID
        messages = "\n".join(self.changes())
        self.assertIn("PR 208: recheck target " + parent, messages)
        self.assertIn("branch audit/continuous: missing", messages)
        self.assertIn("branch other: new", messages)

    def test_review_branch_without_a_pr_is_checked(self):
        branch = "review/yanshi-extras-20261212"
        self.heads[branch] = "4" * 40
        self.assertEqual(len(self.changes()), 1)
        self.assertIn("branch " + branch, self.changes()[0])

    def test_open_set_target_and_draft_changes_without_tip_change(self):
        del self.prs[233]
        self.prs[290] = self.prs[231]
        self.prs[207] = (*self.prs[207][:3], "main", True)
        self.prs[236] = (*self.prs[236][:4], False)
        self.assertEqual([line.split(":")[0] for line in self.changes()],
                         ["PR 207", "PR 233", "PR 236", "PR 290"])

    def test_pages_ignore_old_base_sha_but_distinguish_fork(self):
        a = pull(235, inventory.ORG, OID, "main", False)
        b = pull(236, inventory.RECOVERY, inventory.RECOVERY_SHA, "main")
        b["head"]["repo"]["full_name"] = "another/yanshi"
        self.prs.update(inventory.read_pulls(json.dumps([a]) + "\n" + json.dumps([b])))
        self.assertEqual(len(self.changes()), 1)
        self.assertIn("PR 236:", self.changes()[0])

    def test_wrong_repository_not_compared_as_same_pr_number(self):
        item = pull(231, "test", OID, "main")
        item["base"]["repo"]["full_name"] = "other/repo"
        with self.assertRaisesRegex(ValueError, "wrong target repository"):
            inventory.read_pulls(json.dumps([item]))

    def test_malformed_or_duplicate_inputs_do_not_pass(self):
        line = OID + "\trefs/heads/main\n"
        for text in ("", line * 2, line[1:], line.replace("heads", "tags")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                inventory.read_heads(text)
        item = pull(1, "a", OID, "main")
        for text in ("", "{}", "[", json.dumps([item, item]), json.dumps([dict(item, state="closed")])):
            with self.subTest(text=text), self.assertRaises(ValueError):
                inventory.read_pulls(text)

    def test_refs_cli_reports_scope_and_distinct_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as log:
            path = Path(tmp) / "heads"
            args = ["refs", "--heads", str(path), "--organization-ref", "HEAD"]
            self.heads[inventory.ORG] = inventory.git("rev-parse", "HEAD").strip()
            path.write_text("".join(f"{oid}\trefs/heads/{b}\n" for b, oid in self.heads.items()))
            self.assertEqual(inventory.main(args), 0)
            self.assertIn("PR metadata NOT checked", log.getvalue())
            path.write_text(OID + "\trefs/heads/main\n")
            self.assertEqual(inventory.main(args), 1)
            path.write_text("")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(inventory.main(args), 2)


class HistoryTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root).decode().strip()

    def commit(self):
        self.git("add", "-A")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        for name in ("old", "说明 书.md"):
            (self.root / name).write_text("v1")
        self.base = self.commit()
        (self.root / "only-main").write_text("not in PR")
        (self.root / "说明 书.md").write_text("main")
        self.target = self.commit()
        self.git("switch", "-q", "--detach", self.base)
        (self.root / "old").rename(self.root / "new")
        (self.root / "说明 书.md").write_text("candidate")
        self.head = self.commit()

    def test_uses_common_ancestor_and_preserves_unrelated_work(self):
        (self.root / "new").write_text("local")
        before = self.git("write-tree")
        base, changes = inventory.changed_paths(self.target, self.head, self.root)
        self.assertEqual(base, self.base)
        self.assertEqual(changes, {"说明 书.md": "modified", "old": "removed", "new": "added"})
        self.assertEqual(inventory.tree(self.head, self.root)["new"], self.git("rev-parse", "HEAD:new"))
        self.assertEqual(inventory.conflict_paths(self.target, self.head, self.root), {"说明 书.md"})
        self.assertEqual(self.git("write-tree"), before)
        self.assertEqual((self.root / "new").read_text(), "local")

    def test_csv_mismatch_and_conflict_scope(self):
        # Only the recovery branch changed the file called new. The conflict
        # on the Chinese path is outside the scope of that one-row CSV.
        heads = {"main": self.base, "a": self.target, "b": self.head}
        prs = {228: ("a", "main"), 236: ("b", "main")}
        def entries(name):
            if name == "pr-paths":
                return []
            return [{"path": "new", "change": "added", "main_blob": "",
                     "pr_236_blob": OID, "conflicts_with": "228"}]
        with (
            patch.object(inventory, "baseline", return_value=(heads, prs)),
            patch.object(inventory, "RECOVERY_SHA", self.head),
            patch.object(inventory, "CONFLICT_PRS", (228,)),
            patch.object(inventory, "rows", side_effect=entries),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            changes = list(inventory.verify_paths(self.root))
        self.assertTrue(any("(236, 'new')" in line and OID in line for line in changes))
        self.assertTrue(any("only-main" in line for line in changes))
        self.assertEqual([line for line in changes if "conflict" in line],
                         ["PR 228 + 236: new conflict in Git=False, CSV=True"])

    def test_review_chain_keeps_inherited_conflicts_and_files_outside_the_delta(self):
        (self.root / "extra").write_text("next")
        later = self.commit()
        stages = {"first": self.head, "second": later}
        # The target diverged before the first review. Even a comparison
        # starting at self.head must keep its older conflicts.
        matrix = inventory.review_matrix(self.base, stages, {236: self.target}, self.root)
        self.assertEqual(matrix["extra"], {"second_change": "added", "second_conflicts": ""})
        self.assertEqual(matrix["说明 书.md"]["first_conflicts"], "236")
        self.assertEqual(matrix["说明 书.md"]["second_change"], "")
        self.assertEqual(matrix["说明 书.md"]["second_conflicts"], "236")
        with self.assertRaisesRegex(ValueError, "strict descendant"):
            inventory.review_matrix(self.target, stages, {}, self.root)

    def test_review_csv_rejects_truncated_rows_and_ambiguous_columns(self):
        path = self.root / "matrix.csv"
        for content in ("path,a,a\nx,,", "path,a\nx", "path,a\nx,,", "path,a\n,added"):
            path.write_text(content)
            with self.subTest(content=content), self.assertRaises(ValueError):
                list(inventory.review_rows(path, ["a"]))

    def test_shallow_side_history_cannot_be_silently_ignored(self):
        self.git("switch", "-q", "--orphan", "side")
        (self.root / "side").write_text("one")
        self.commit()
        (self.root / "side").write_text("two")
        side = self.commit()
        mixed = self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                         "commit-tree", self.git("write-tree"), "-p", self.head, "-p", side, "-m", "mix")
        (self.root / ".git/shallow").write_text(side + "\n")
        self.assertEqual(inventory.merge_base(self.head, self.target, self.root), self.base)
        with self.assertRaisesRegex(ValueError, "shallow boundary"):
            inventory.merge_base(mixed, self.target, self.root)
