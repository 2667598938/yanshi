"""交接表由仓库源文件重建，不接受评分反推或孤立编号。"""

import unittest
from copy import deepcopy
from unittest.mock import patch

import handoff


class HandoffTest(unittest.TestCase):
    def test_rebuild(self):
        data = handoff.collect()
        self.assertEqual(data["完成度"], "53.0%")
        self.assertEqual(data["剩余点"], 663)
        self.assertEqual(len(data["F5"]), 555)
        self.assertEqual(len(data["专题"]), 949)
        self.assertEqual(len(data["产品决策"]), 154)
        self.assertEqual(len(data["历史验收"]), 229)
        self.assertGreaterEqual(len(data["测试定位"]), 662)
        self.assertEqual(len(data["验收分组"]), 33)
        self.assertEqual(data["新增正式通过"], 0)

    def test_parent_location_does_not_grant_verification(self):
        data = handoff.collect()
        rows = {r["requirement_id"]: r for r in data["交付矩阵"]}
        for item in data["F5"]:
            self.assertTrue(item["父决策当前入口"])
            row = rows[item["编号"]]
            self.assertEqual(item["验证"], row["verification_status"])
            if not row["implementation_paths"]:
                self.assertFalse(item["本项当前入口"])
        self.assertIn(
            "server/app/routers/auth.py", rows["AUTH-D01"]["implementation_paths"]
        )
        auth = next(r for r in data["F5"] if r["编号"] == "AUTH-D01-R01")
        self.assertIn(
            "server/app/modules/account/routes/auth.py", auth["父决策当前入口"]
        )

    def test_location_is_explicit_and_must_exist(self):
        target = "server/app/modules/rooms/routes/room.py"
        old = "server/app/routers/room.py"
        redirects = {old: {"当前入口": target}}
        self.assertEqual(
            handoff.current_locations(f"{old}|{target}", redirects), target
        )
        for path in ("unknown/room.py", "../", "server/app"):
            with self.assertRaisesRegex(ValueError, "入口"):
                handoff.current_locations(path, redirects)

    def test_bad_sources(self):
        base = handoff.baseline()
        for key in ("总点数", "折算点数"):
            bad = deepcopy(base)
            bad[key] += 1
            with self.assertRaises(ValueError):
                handoff.collect(bad)
        with self.assertRaises(ValueError):
            handoff.index([{"id": "same"}] * 2, "id")

    def test_handoff_includes_current_owner_decisions_and_gates(self):
        report = handoff.summary(handoff.collect())
        self.assertIn("AUTH-OWNER-PR244-FULL", report)
        self.assertIn("refactor/yanshi-modules-20261226", report)
        self.assertIn("A25", report)
        self.assertIn("独立审查", report)
        self.assertIn("历史履约", report)
        for group in handoff.collect()["验收分组"]:
            if group["历史结论"] == "外部阻塞":
                self.assertIn(group["组"], report)

    def test_bad_evidence(self):
        entry = handoff.read(handoff.DEV / "ci-evidence.tsv")[-1]
        for field, value in [
            ("作业", "invalid"),
            ("SHA256", "123"),
            ("结论", "unknown"),
        ]:
            with self.assertRaises(ValueError):
                handoff.validate_job({**entry, field: value})

    def test_junit_names_match_artifact_ids(self):
        data = handoff.collect()
        artifacts = {j["制品"] for j in data["验收证据"] if j["制品"] != "-"}
        names = data["专项用例"]
        self.assertEqual(
            {a for r in names for a in r["通过制品"].split("|")}, artifacts
        )
        self.assertTrue(
            any(
                r["测试名"] == "test_postgres_reserves_only_one_remaining_daily_request"
                for r in names
            )
        )

    def test_job_must_not_reuse_another_jobs_artifact(self):
        read = handoff.read
        jobs = read(handoff.DEV / "ci-evidence.tsv")
        sample = next(job for job in jobs if job["制品"] != "-")
        jobs.append({**sample, "作业": "123"})

        def altered(path):
            return jobs if path.name == "ci-evidence.tsv" else read(path)

        with (
            patch.object(handoff, "read", altered),
            self.assertRaisesRegex(ValueError, "制品重复"),
        ):
            handoff.collect()

    def test_junit_summary_distinguishes_names_from_passes(self):
        data = handoff.collect()
        names = data["专项用例"]
        records = [a for case in names for a in case["通过制品"].split("|")]
        self.assertIn(
            f"{len(set(records))} 份制品，{len(names)} 个不同用例，{len(records)} 次通过",
            handoff.summary(data),
        )

    def test_progress_counts_unique_rows_and_separates_repeated_test_references(self):
        data = handoff.collect()
        counts = handoff.evidence_counts(data)
        atoms = {
            row["编号"]
            for row in data["F5"]
            if row["验证"] == "targeted_runtime_passed"
        }
        self.assertEqual(counts["定向F5"], len(atoms))
        self.assertEqual(
            sum(row["F5待对账"] for row in data["模块"]),
            sum(row["验证"] == "unreconciled" for row in data["F5"]),
        )
        data["测试定位"].append(data["测试定位"][0])
        self.assertEqual(handoff.evidence_counts(data), counts)
        self.assertIn("已核证据的变化", handoff.summary(data))
