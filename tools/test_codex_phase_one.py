"""防止首发索引漏项或失去测试定位。运行结果与独立审查在 PR 另验。"""

import csv
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "development"


class PhaseOneIndexTests(unittest.TestCase):
    def test_unique_evidence_matches_checklist_and_group_scope(self):
        checklist = (ROOT / "docs/qa/acceptance-checklist.md").read_text(
            encoding="utf-8"
        )
        cases = re.findall(r"^\|\s*(T[0-9]+)\s*\|", checklist, re.MULTILINE)
        self.assertEqual(len(cases), 229)
        assignments = {}
        for line in (
            (DOCS / "backend-readiness.md").read_text(encoding="utf-8").splitlines()
        ):
            if not re.match(r"^\| A\d\d \| [\d–,]+ \|", line):
                continue
            group, ranges, _, priority, _, status, _ = map(
                str.strip, line.strip("|").split("|")
            )
            for part in ranges.split(","):
                nums = list(map(int, part.split("–")))
                for n in range(nums[0], nums[-1] + 1):
                    key = f"T{n:02d}"
                    self.assertNotIn(key, assignments)
                    assignments[key] = (group, priority, status)
        with (DOCS / "release-evidence.tsv").open(encoding="utf-8") as stream:
            rows = list(csv.reader(stream, delimiter="\t"))[1:]
        self.assertCountEqual(cases, assignments.keys())
        self.assertCountEqual(cases, [row[0] for row in rows])
        for key, group, priority, status, refs, scope in rows:
            with self.subTest(case=key):
                self.assertEqual((group, priority, status), assignments[key])
                self.assertTrue(scope.strip())
                for ref in refs.split(" | "):
                    if ref.endswith(".test.js"):
                        self.assertTrue((ROOT / "web/tests" / ref).is_file(), ref)
                        continue
                    module, test = ref.split("::")
                    if module.startswith("PG/"):
                        module = module.removeprefix("PG/") + ".py"
                    source = (ROOT / "server/app/tests" / module).read_text(
                        encoding="utf-8"
                    )
                    self.assertIn(f"def {test.partition('[')[0]}(", source, ref)
