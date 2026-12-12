"""Exercise the documentation check with synthetic input and the actual checkout."""

import csv
import re
import unittest
from collections import Counter

from check_docs import ARCHIVE_INDEX, BASELINE, ROOT, audit, check


class DocumentationTests(unittest.TestCase):
    def test_relative_files_directories_fragments_and_code(self):
        docs = {
            "docs/guide.md": (
                "[home](../README.md#setup) ![icon](art/a%20b.png)\n"
                "[dir](art/) [ref](#heading) [outside](https://example.org)\n"
                "`[literal](absent)`\n~~~md\n[example](absent)\n~~~\n"
            )
        }
        errors, count, _ = check(set(docs) | {"README.md", "docs/art/a b.png"}, docs)
        self.assertEqual((errors, count), ([], 3))

    def test_case_and_directory_escape(self):
        docs = {"docs/page.md": "[x](../readme.md)\n[y](../../README.md)"}
        errors, _, _ = check(set(docs) | {"README.md"}, docs)
        self.assertEqual(len(errors), 2)
        self.assertIn("docs/page.md:2", errors[1])

    def test_new_section_article_needs_an_index_entry(self):
        docs = {"docs/operations/README.md": "", "docs/operations/new.md": "# new"}
        self.assertIn("missing entry", check(set(docs), docs)[0][0])
        docs["docs/operations/README.md"] = "[new](new.md)"
        self.assertFalse(check(set(docs), docs)[0])

    def test_development_index_covers_csv_files(self):
        docs = {"docs/development/README.md": ""}
        files = set(docs) | {"docs/development/paths.csv"}
        self.assertIn("missing entry", check(files, docs)[0][0])
        docs["docs/development/README.md"] = "[快照](paths.csv)"
        self.assertEqual(check(files, docs), ([], 1, 0))

    def test_archived_target_needs_a_real_path_and_a_working_index(self):
        source = f"{BASELINE}/review-archives/F5/README.md"
        target = f"{BASELINE}/spec/one.md"
        docs = {source: "[one](spec/one.md)", ARCHIVE_INDEX: "",
                "docs/history/README.md": "[index](source-links.md)"}
        self.assertTrue(check(set(docs) | {target}, docs)[0])
        docs[ARCHIVE_INDEX] = "[one](../specification-baseline/spec/one.md)"
        self.assertTrue(check(set(docs), docs)[0])
        self.assertEqual(check(set(docs) | {target}, docs), ([], 3, 1))

    def test_repository_documentation(self):
        errors, summary = audit()
        self.assertFalse(errors, summary + "\n" + "\n".join(errors))


class InventorySnapshotTests(unittest.TestCase):
    """Cross-check the fixed snapshot without relying on live branches or a full clone."""

    folder = ROOT / "docs/development"

    @classmethod
    def setUpClass(cls):
        def rows(name):
            with (cls.folder / f"{name}-2026-12-12.csv").open(encoding="utf-8-sig", newline="") as f:
                return list(csv.DictReader(f, strict=True))

        cls.branches = rows("branches")
        cls.paths = rows("pr-paths")
        cls.recovery = rows("recovery-paths")

    def test_branch_targets_and_review_entries(self):
        review = (self.folder / "review-2026-12-12.md").read_text(encoding="utf-8")
        names = {row["branch"] for row in self.branches}
        self.assertEqual(len(names), len(self.branches))
        self.assertEqual(Counter(r["status"] for r in self.branches),
                         {"main": 1, "in_main": 142, "open_pr": 27, "review": 34})
        for row in self.branches:
            with self.subTest(branch=row["branch"]):
                self.assertRegex(row["head_sha"], r"^[0-9a-f]{40}$")
                if row["status"] == "open_pr":
                    self.assertIn(row["base"], names)
                if row["status"] == "review":
                    self.assertIn(f"/tree/{row['head_sha']})", review)

    def test_inventory_matches_each_pr_and_commit(self):
        inventory = (self.folder / "inventory-2026-12-12.md").read_text(encoding="utf-8")
        heads = {r["pr"]: r["head_sha"] for r in self.branches if r["status"] == "open_pr"}
        summary = re.findall(
            r"/pull/(\d+)\).*?/commit/([a-f0-9]{40})\) \| [^|]+ \| (\d+) \| (\d+) \| (\d+) \|",
            inventory,
        )
        self.assertEqual(len(summary), len(heads))
        self.assertEqual({pr: sha for pr, sha, *_ in summary}, heads)
        self.assertEqual({r["pr"] for r in self.paths}, set(heads))
        for pr, _, same, different, missing in summary:
            with self.subTest(pr=pr):
                counts = Counter(r["vs_main"] for r in self.paths if r["pr"] == pr)
                self.assertEqual(counts, Counter(match=int(same), diff=int(different),
                                                 missing=int(missing)))

    def test_file_versions_and_moved_targets(self):
        seen, main = set(), {}
        for row in self.paths:
            path, pr = row["path"], row["pr"]
            with self.subTest(pr=pr, path=path):
                self.assertNotIn((pr, path), seen)
                seen.add((pr, path))
                before, after = row["main_blob"], row["pr_blob"]
                self.assertEqual(main.setdefault(path, before), before)
                self.assertIn(row["change"], ("added", "modified", "removed"))
                self.assertEqual(row["change"] == "removed", not after)
                for oid in (before, after):
                    if oid:
                        self.assertRegex(oid, r"^[0-9a-f]{40}$")
                expected = "match" if before == after else "diff" if before else "missing"
                self.assertEqual(row["vs_main"], expected)
                target = row["path_after_organization"]
                if target:
                    self.assertEqual(target, "docs/operations/" + path.split("/")[-1])
                    self.assertTrue((ROOT / target).is_file())
        self.assertEqual((len(seen), len(main)), (713, 430))

    def test_recovery_snapshot_and_overlap_with_prior_prs(self):
        known = {}
        for row in self.paths:
            known.setdefault(row["path"], {})[row["pr"]] = row["main_blob"]
        seen, conflicts = set(), Counter()
        overlapping = unique_conflicts = 0
        for row in self.recovery:
            path, before, after = row["path"], row["main_blob"], row["pr_236_blob"]
            with self.subTest(path=path):
                self.assertNotIn(path, seen)
                seen.add(path)
                self.assertRegex(after, r"^[0-9a-f]{40}$")
                self.assertNotEqual(before, after)
                if before:
                    self.assertRegex(before, r"^[0-9a-f]{40}$")
                self.assertEqual(row["change"], "modified" if before else "added")
                prior = known.get(path, {})
                self.assertEqual(row["other_prs"].split(), sorted(prior))
                self.assertTrue(all(oid == before for oid in prior.values()))
                overlapping += bool(prior)
                affected = row["conflicts_with"].split()
                self.assertEqual(affected, sorted(set(affected) & prior.keys()))
                conflicts.update(affected)
                unique_conflicts += bool(affected)
                target = row["path_after_organization"]
                if target:
                    self.assertEqual(target, path.replace("docs/", "docs/operations/", 1))
                    self.assertTrue((ROOT / target).is_file())
        self.assertEqual((len(seen), overlapping, unique_conflicts), (265, 98, 60))
        self.assertEqual(conflicts, {"228": 11, "230": 55, "231": 3, "232": 7})
        self.assertEqual(sum(bool(row["path_after_organization"]) for row in self.recovery), 3)

    def test_three_way_results(self):
        counts = Counter()
        total = 0
        for row in self.paths:
            state, blocks = row["merge_230"], row["conflict_blocks"]
            if row["pr"] != "230":
                self.assertEqual((state, blocks), ("", ""))
                continue
            counts[state] += 1
            self.assertEqual(state == "same", row["vs_main"] == "match")
            if state in {"clean", "conflict"}:
                self.assertTrue(blocks.isdecimal())
                self.assertEqual(state == "conflict", int(blocks) > 0)
                total += int(blocks)
            else:
                self.assertEqual(blocks, "")
        self.assertEqual(counts, {"same": 81, "pr_only": 161, "clean": 9,
                                  "conflict": 52, "add_add": 6})
        self.assertEqual(total, 104)


if __name__ == "__main__":
    unittest.main()
