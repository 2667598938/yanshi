"""Queue invariants that prevent concurrent ownership and dependency mistakes."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import codex_queue


def task(task_id="A", owner="web", **updates):
    result = {
        "id": task_id,
        "title": "任务",
        "owner": owner,
        "reviewer": "docs" if owner == "platform" else "platform",
        "target_branch": f"{owner}/{task_id}",
        "status": "assigned",
        "spec_ref": "a" * 40,
        "code_base_ref": "b" * 40,
        "depends_on": [],
        "write_paths": [f"{codex_queue.LANES.get(str(owner), [""])[-1]}{task_id}/"],
        "next_action": "执行任务合同",
    }
    result.update(updates)
    return result


def done_task(task_id="A", owner="web", **updates):
    result = task(task_id, owner, status="done", audit_status="passed", candidate_sha="c" * 40, reviewed_sha="c" * 40)
    result.update(updates)
    return result


class QueueTests(unittest.TestCase):
    def errors(self, *tasks):
        return "\n".join(codex_queue.validate_queue({"tasks": list(tasks)}))

    def test_parallel_independent_tasks_are_valid(self):
        self.assertEqual(self.errors(task(), task("B", "backend")), "")

    def test_four_simultaneous_writers(self):
        cards = [task(k, k, status="working", write_paths=[path]) for k, path in (
            ("platform", "tools/"), ("backend", "server/"),
            ("web", "web/src/"), ("docs", "docs/specification-baseline/spec/"))]
        self.assertEqual(self.errors(*cards), "")
        self.assertTrue(codex_queue.validate_queue({"tasks": cards, "single_writer": {}}))

    def test_lane_boundaries_and_reserved_ancestors(self):
        for owner, path in (("docs", "docs/"), ("docs", "docs/specification-baseline"), ("docs", codex_queue.BASE),
                            ("docs", codex_queue.BASE + "management/x"),
                            ("docs", codex_queue.BASE + "ENGINEERING-INDEX.md"),
                            ("platform", "docs/guide.md"), ("web", "server/"),
                            ("backend", "server-extra/"), ("platform", "README.md/x")):
            self.assertIn("越界", self.errors(task(owner=owner, write_paths=[path])))
        self.assertEqual(self.errors(task(owner="docs", write_paths=[
            codex_queue.BASE + "management-notes/"])), "")

    def test_branch_is_exclusive_and_canonical(self):
        for name in ("main", "web", "web/", "docs/foo", "web/../x", "web/.x",
                     "web/foo.lock", "web/x y", None, []):
            self.assertIn("分支", self.errors(task(target_branch=name)))
        self.assertIn("重复", self.errors(task(), task("B", target_branch="web/A")))
        self.assertIn("main", self.errors(task(base_branch="dev")))

    def test_repository_config_and_legacy_evidence(self):
        queue = json.loads(codex_queue.DEFAULT_QUEUE.read_text(encoding="utf-8"))
        self.assertEqual(codex_queue.validate_queue(queue), [])
        self.assertEqual(queue["coordination"]["lanes"], codex_queue.LANES)
        self.assertEqual(len(queue["history"]), 251)
        self.assertNotIn("single_writer", queue)
        self.assertNotIn("current_checkpoint", json.loads(
            codex_queue.DEFAULT_QUEUE.with_name("HANDOFF-REGISTER.json").read_text()))
        queue["history"][-1]["status"] = "working"
        self.assertIn("历史卡", str(codex_queue.validate_queue(queue)))

    def test_stacked_draft_handoffs(self):
        queue = json.loads(codex_queue.DEFAULT_QUEUE.read_text(encoding="utf-8"))
        register = codex_queue.DEFAULT_QUEUE.with_name("HANDOFF-REGISTER.json")
        handoffs = json.loads(register.read_text(encoding="utf-8"))["handoffs"]
        tasks = {t["id"]: t for t in queue["history"]}
        # The new links distinguish a tested code commit from its PR head with evidence.
        linked = [t for t in tasks.values() if t.get("handoff_id")]
        records = [h for h in handoffs if h.get("candidate_sha")]
        self.assertCountEqual([t["handoff_id"] for t in linked], [h["id"] for h in records])
        paired_ids = {t["id"] for t in linked}
        for number in range(9, 13):
            self.assertIn(f"ROOM-{number:02d}", paired_ids)
        self.assertEqual(len({t["pr"] for t in linked}), len(linked))
        for entry in records:
            task = tasks[entry["task_id"]]
            with self.subTest(task=task["id"]):
                self.assertEqual(entry["id"], task["handoff_id"])
                for key in (
                    "pr", "target_branch", "base_branch", "code_base_ref",
                    "code_candidate_sha", "candidate_sha", "evidence_path",
                ):
                    self.assertEqual(entry[key], task[key], key)
                self.assertEqual(task["write_paths"], entry["paths"])
                self.assertTrue(codex_queue.valid_sha(task["code_candidate_sha"]))
                self.assertTrue(codex_queue.valid_sha(task["candidate_sha"]))
                proof = Path(__file__).resolve().parents[1] / task["evidence_path"]
                raw = proof.read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(), entry["evidence_sha256"])
                report = raw.decode("utf-8")
                self.assertIn(task["code_candidate_sha"], report)
                self.assertIn(task["code_base_ref"], report)

    def test_duplicate_id_and_self_review_rejected(self):
        self.assertIn("重复任务", self.errors(task(), task()))
        self.assertIn("不能相同", self.errors(task(reviewer="web")))

    def test_same_lane_independent_branches(self):
        self.assertEqual(self.errors(task(), task("B")), "")
        self.assertEqual(self.errors(task(status="blocked"), task("B")), "")

    def test_waiting_for_review_releases_owner_but_keeps_paths_and_dependencies(self):
        review = task(status="review", write_paths=["web/review/"])
        self.assertEqual(self.errors(review, task("B", write_paths=["web/src/"])), "")
        self.assertIn("写入冲突", self.errors(review, task("B", write_paths=["web/review/file.md"])))
        self.assertIn("要求依赖", self.errors(review, task("B", depends_on=["A"], status="working", write_paths=["web/src/"])))

    def test_prefix_overlap_but_not_neighbor_directory(self):
        self.assertIn("写入冲突", self.errors(task(write_paths=["web/src/"]), task("B", "web", write_paths=["web/src/main.js"])))
        self.assertIn("写入冲突", self.errors(task(write_paths=["web/src/main.js"]), task("B", "web", write_paths=["web/src/main.js"])))
        self.assertEqual(self.errors(task(write_paths=["web/src/"]), task("B", "web", write_paths=["web/src-extra/main.js"])), "")

    def test_noncanonical_and_glob_paths_rejected(self):
        for value in ("/root/file", "../file", "./file", "web//src", "web/../src", "web\\src", "web/*.js", "web/[a].js", "web/{a,b}", "web/?", "C:/file", " web/src", "web/src\n", "", "/"):
            with self.subTest(value=value):
                self.assertFalse(codex_queue.normalized_write_path(value))
        for value in ("web/src/", ".github/workflows/ci.yml", "docs/中文.md"):
            self.assertTrue(codex_queue.normalized_write_path(value))

    def test_missing_and_cyclic_dependency_rejected(self):
        self.assertIn("缺失依赖", self.errors(task(depends_on=["missing"])))
        self.assertIn("循环依赖", self.errors(task(depends_on=["B"]), task("B", "backend", depends_on=["A"])))
        self.assertIn("循环依赖", self.errors(task(depends_on=["A"])))

    def test_done_requires_done_dependencies(self):
        self.assertIn("要求依赖 A 已 done", self.errors(task(status="blocked"), done_task("B", "backend", depends_on=["A"])))
        self.assertEqual(self.errors(done_task(), task("B", "backend", status="working", depends_on=["A"])), "")

    def test_done_requires_independent_audit_bound_to_candidate(self):
        self.assertIn("未审计卡不能释放", self.errors(task(status="done")))
        for updates in ({"audit_status": "outstanding"}, {"reviewed_sha": None}, {"candidate_sha": None}, {"reviewed_sha": "d" * 40}):
            with self.subTest(updates=updates):
                self.assertTrue(self.errors(done_task(**updates)))
        self.assertEqual(self.errors(done_task()), "")

    def test_new_candidate_cannot_reuse_pass_even_before_done(self):
        self.assertIn("新候选 SHA 不得沿用旧 pass", self.errors(done_task(status="review", candidate_sha="d" * 40)))
        self.assertEqual(self.errors(done_task(status="review")), "")

    def test_unaudited_done_cannot_release_downstream(self):
        self.assertIn("要求依赖 A 已 done 且审计通过", self.errors(task(status="done"), task("B", "backend", status="working", depends_on=["A"])))

    def test_assigned_can_wait_but_working_cannot_skip_dependency(self):
        first = task(status="blocked")
        second = task("B", "backend", depends_on=["A"])
        self.assertEqual(self.errors(first, second), "")
        second["status"] = "working"
        self.assertIn("要求依赖 A 已 done", self.errors(first, second))

    def test_schema_errors_are_reported_not_raised(self):
        for value in (None, [], {"tasks": None}, {"tasks": [None]}):
            self.assertTrue(codex_queue.validate_queue(value))
        for field, value in (("owner", []), ("reviewer", "nobody"), ("status", []), ("status", "passed"), ("spec_ref", "main"), ("code_base_ref", "1234"), ("depends_on", [1]), ("write_paths", "web/")):
            with self.subTest(field=field, value=value):
                self.assertTrue(codex_queue.validate_queue({"tasks": [task(**{field: value})]}))
        for malformed_status in ([], {}, True, None):
            with self.subTest(status=malformed_status):
                self.assertTrue(self.errors(task(status=malformed_status, depends_on=["B"]), task("B", "backend")))

    def test_display_shows_blocked_dependencies_and_independent_work(self):
        queue = {"tasks": [task(status="blocked"), task("B", "backend", depends_on=["A"]), task("C", "docs")]}
        output = codex_queue.display_queue(queue)
        self.assertIn("等待依赖: A (blocked)", output)
        self.assertIn("无关且已满足条件的任务可继续", output)
        self.assertIn("C [assigned]", output)
        self.assertIn("静态验证不核实真实 PR", output)

    def test_owner_filter_does_not_hide_other_tasks_validation_failure(self):
        queue = {"tasks": [task(), task("B", "backend", reviewer="backend")]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.json"
            path.write_text(json.dumps(queue), encoding="utf-8")
            with redirect_stderr(io.StringIO()) as stderr, redirect_stdout(io.StringIO()) as stdout:
                result = codex_queue.main(["--queue", str(path), "--owner", "web"])
            self.assertEqual(result, 1)
            self.assertIn("不能相同", stderr.getvalue())
            self.assertEqual(stdout.getvalue(), "")

    def test_cli_success_filters_owner_and_disclaims_pr_verification(self):
        queue = {"tasks": [task(pr="https://github.com/2667598938/yanshi/pull/1"), task("B", "backend")]}
        original = deepcopy(queue)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.json"
            path.write_text(json.dumps(queue), encoding="utf-8")
            with redirect_stdout(io.StringIO()) as stdout:
                result = codex_queue.main(["--queue", str(path), "--owner", "web"])
            self.assertEqual(result, 0)
            self.assertIn("A [assigned]", stdout.getvalue())
            self.assertNotIn("B [assigned]", stdout.getvalue())
            self.assertIn("产出 PR（未远端核验）", stdout.getvalue())
            self.assertEqual(json.loads(path.read_text()), original)


if __name__ == "__main__":
    unittest.main()
