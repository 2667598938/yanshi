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


def task(task_id="A", owner="codex-2", **updates):
    result = {
        "id": task_id,
        "title": "任务",
        "owner": owner,
        "reviewer": "codex-1",
        "status": "assigned",
        "spec_ref": "a" * 40,
        "code_base_ref": "b" * 40,
        "depends_on": [],
        "write_paths": [f"evidence/{task_id}/"],
        "next_action": "执行任务合同",
    }
    result.update(updates)
    return result


def done_task(task_id="A", owner="codex-2", **updates):
    result = task(task_id, owner, status="done", audit_status="passed", candidate_sha="c" * 40, reviewed_sha="c" * 40)
    result.update(updates)
    return result


def idle_writer():
    return dict(mode="serial", state="idle", executor="codex-current",
                previous_dispatch="suspended_by_owner", task_id=None,
                workspace=None, target_branch=None, spec_ref=None, code_base_ref=None)


class QueueTests(unittest.TestCase):
    def errors(self, *tasks):
        return "\n".join(codex_queue.validate_queue({"tasks": list(tasks)}))

    def test_parallel_independent_tasks_are_valid(self):
        self.assertEqual(self.errors(task(), task("B", "codex-3")), "")

    def test_serial_cli_does_not_dispatch_legacy_assignments(self):
        with redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(codex_queue.main(["--owner", "codex-3"]), 0)
        output = stdout.getvalue()
        self.assertIn("4C-LEARN-038 [done]", output)
        self.assertIn("保留原任务记录", output)
        self.assertIn("历史范围: web/src/views/FocusView.vue", output)
        self.assertNotIn("按固定基线开展并提交候选完整 SHA", output)
        self.assertNotIn("下一动作:", output)
        self.assertNotIn("可写路径:", output)

    def test_serial_claim_preserves_historical_assignment(self):
        writer = {
            "mode": "serial",
            "previous_dispatch": "suspended_by_owner",
            "task_id": "A",
            "executor": "codex-current",
            "workspace": "/workspace/yanshi",
            "target_branch": "docs/cutover",
            "current_action": "核对当前切片",
            "spec_ref": "a" * 40,
            "code_base_ref": "b" * 40,
        }
        queue = {"tasks": [task()], "single_writer": writer}
        self.assertEqual(codex_queue.validate_queue(queue), [])
        rendered = codex_queue.display_queue(queue, owner="codex-2")
        self.assertIn("当前唯一执行者：codex-current｜A｜docs/cutover", rendered)
        self.assertIn("原并行派工已暂停", rendered)
        self.assertIn("负责人: codex-2", rendered)
        self.assertIn("原派工已暂停，等待串行领取", rendered)
        self.assertIn("历史范围: evidence/A/", rendered)
        self.assertNotIn("执行任务合同", rendered)
        self.assertNotIn("核对当前切片", rendered)
        self.assertIn("当前领取下一动作: 核对当前切片", codex_queue.display_queue(queue, owner="codex-current"))
        writer["next_action"] = "复验后续切片"
        current = codex_queue.display_queue(queue, owner="codex-current")
        self.assertIn("当前进展: 核对当前切片", current)
        self.assertIn("当前领取下一动作: 复验后续切片", current)
        queue["tasks"].append(task("B", "codex-current", status="review", write_paths=["evidence/A/"]))
        self.assertEqual(codex_queue.validate_queue(queue), [])
        queue["tasks"][1]["status"] = "working"
        self.assertIn("串行模式只允许当前领取任务", "\n".join(codex_queue.validate_queue(queue)))
        writer["task_id"] = "missing"
        self.assertIn("single_writer.task_id", "\n".join(codex_queue.validate_queue(queue)))

    def test_serial_task_must_match_writer_before_handoff(self):
        fields = dict(target_branch="fix/queue", workspace="/workspace/yanshi",
                      spec_ref="a" * 40, code_base_ref="b" * 40)
        writer = dict(mode="serial", previous_dispatch="suspended_by_owner",
                      executor="codex-current", task_id="A", **fields)
        record = task(owner="codex-current", **fields)
        queue = {"tasks": [record], "single_writer": writer}
        self.assertEqual(codex_queue.validate_queue(queue), [])
        for key in fields:
            with self.subTest(key=key):
                queue["tasks"] = [{**record, key: "c" * 40}]
                self.assertIn(f"single_writer.{key}", "\n".join(codex_queue.validate_queue(queue)))
        record["branch"] = record.pop("target_branch")
        queue["tasks"] = [record]
        self.assertIn("single_writer.target_branch", "\n".join(codex_queue.validate_queue(queue)))

    def test_serial_checkpoint_matches_queue(self):
        queue = json.loads(codex_queue.DEFAULT_QUEUE.read_text(encoding="utf-8"))
        register = codex_queue.DEFAULT_QUEUE.with_name("HANDOFF-REGISTER.json")
        checkpoint = json.loads(register.read_text(encoding="utf-8"))["current_checkpoint"]
        self.assertEqual(codex_queue.validate_queue(queue), [])
        self.assert_checkpoint_matches(queue, checkpoint)

    def assert_checkpoint_matches(self, queue, checkpoint):
        writer = queue["single_writer"]
        self.assertEqual(checkpoint.get("state", "claimed"), writer.get("state", "claimed"))
        if writer.get("state") == "idle":
            for key in ("task_id", "target_branch", "workspace", "spec_ref", "code_base_ref"):
                self.assertIsNone(writer[key], key)
                self.assertIsNone(checkpoint[key], key)
            self.assertIsNone(checkpoint["next_action"])
            return
        task = next(t for t in queue["tasks"] if t["id"] == writer["task_id"])
        self.assertEqual(checkpoint.get("task_id"), task["id"])
        for key in ("target_branch", "spec_ref", "code_base_ref", "workspace"):
            self.assertEqual(checkpoint[key], writer[key], key)
            self.assertEqual(task[key], writer[key], key)
        self.assertEqual(checkpoint["next_action"], writer["next_action"])

    def test_idle_can_resume_only_with_a_consistent_claim(self):
        fields = dict(target_branch="fix/next", workspace="/work", spec_ref="a" * 40,
                      code_base_ref="b" * 40)
        record = task(owner="codex-current", status="working", **fields)
        writer = dict(idle_writer(), state="claimed", task_id="A", next_action="检查", **fields)
        queue = {"tasks": [record], "single_writer": writer}
        self.assertEqual(codex_queue.validate_queue(queue), [])
        self.assert_checkpoint_matches(queue, dict(writer))
        self.assertIn("可写路径:", codex_queue.display_queue(queue))
        for key in ("state", "target_branch", "task_id", "workspace", "spec_ref",
                    "code_base_ref", "next_action"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.assert_checkpoint_matches(queue, {**writer, key: None})

    def test_idle_has_no_claim_even_with_review_history(self):
        queue = {"tasks": [task(owner="codex-current", status="review",
                                audit_status="pending", target_branch="fix/old")],
                 "single_writer": idle_writer()}
        self.assertEqual(codex_queue.validate_queue(queue), [])
        for owner in (None, "codex-current", "codex-3"):
            output = codex_queue.display_queue(queue, owner)
            self.assertIn("当前空闲", output)
            self.assertIn("原并行派工已暂停", output)
            for label in ("当前唯一执行者", "当前工作目录", "可写路径:", "下一动作:", "fix/old"):
                self.assertNotIn(label, output)
        self.assertFalse(codex_queue.dependency_completed(queue["tasks"][0]))
        self.assertIn("历史范围:", codex_queue.display_queue(queue))

    def test_idle_rejects_stale_fields_and_implicit_release(self):
        writer = idle_writer()
        queue = {"tasks": [task(status="review")], "single_writer": writer}
        self.assert_checkpoint_matches(queue, dict(writer, next_action=None))
        for field in ("task_id", "workspace", "target_branch", "spec_ref", "code_base_ref"):
            with self.subTest(field=field):
                for value in ("", "a" * 40):
                    queue["single_writer"] = {**writer, field: value}
                    self.assertIn("single_writer." + field, "\n".join(codex_queue.validate_queue(queue)))
                queue["single_writer"] = {k: v for k, v in writer.items() if k != field}
                self.assertTrue(codex_queue.validate_queue(queue))
                queue["single_writer"] = writer
                with self.assertRaises(AssertionError):
                    self.assert_checkpoint_matches(queue, {**writer, "next_action": None, field: "old"})
        for key, value in (("state", "typo"), ("state", None), ("state", "claimed"),
                           ("mode", "parallel"), ("previous_dispatch", "running"),
                           ("executor", ""), ("current_action", "write"), ("scope", "old"),
                           ("next_action", "write")):
            with self.subTest(key=key, value=value):
                queue["single_writer"] = {**writer, key: value}
                self.assertTrue(codex_queue.validate_queue(queue))
        queue["single_writer"] = {k: v for k, v in writer.items() if k != "state"}
        self.assertTrue(codex_queue.validate_queue(queue))

    def test_idle_preserves_exclusivity_and_audit_gates(self):
        queue = {"single_writer": idle_writer()}
        for owner in ("codex-current", "codex-2"):
            for status in ("assigned", "working", "fixing"):
                with self.subTest(owner=owner, status=status):
                    queue["tasks"] = [task(owner=owner, status=status)]
                    self.assertIn("空闲时不得", "\n".join(codex_queue.validate_queue(queue)))
        queue["tasks"] = [task(status="done", audit_status="pending")]
        self.assertIn("未审计卡不能释放", "\n".join(codex_queue.validate_queue(queue)))

    def test_stacked_draft_handoffs(self):
        queue = json.loads(codex_queue.DEFAULT_QUEUE.read_text(encoding="utf-8"))
        register = codex_queue.DEFAULT_QUEUE.with_name("HANDOFF-REGISTER.json")
        handoffs = json.loads(register.read_text(encoding="utf-8"))["handoffs"]
        tasks = {t["id"]: t for t in queue["tasks"]}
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

    def test_serial_pending_review_has_no_reviewer_until_assignment(self):
        record = task(owner="codex-current", reviewer=None, status="review", audit_status="pending")
        self.assertEqual(self.errors(record), "")
        record.update(audit_status="passed", candidate_sha="d" * 40, reviewed_sha="d" * 40)
        self.assertIn("非法 reviewer 角色", self.errors(record))

    def test_duplicate_id_and_self_review_rejected(self):
        self.assertIn("重复任务", self.errors(task(), task()))
        self.assertIn("不能相同", self.errors(task(reviewer="codex-2")))

    def test_assigned_is_active_and_blocked_releases_slot(self):
        self.assertIn("同时有活动任务", self.errors(task(), task("B")))
        self.assertEqual(self.errors(task(status="blocked"), task("B")), "")

    def test_waiting_for_review_releases_owner_but_keeps_paths_and_dependencies(self):
        review = task(status="review", write_paths=["docs/review/"])
        self.assertEqual(self.errors(review, task("B", write_paths=["web/src/"])), "")
        self.assertIn("写入冲突", self.errors(review, task("B", write_paths=["docs/review/file.md"])))
        self.assertIn("要求依赖", self.errors(review, task("B", depends_on=["A"], status="working", write_paths=["web/src/"])))

    def test_prefix_overlap_but_not_neighbor_directory(self):
        self.assertIn("写入冲突", self.errors(task(write_paths=["web/src/"]), task("B", "codex-3", write_paths=["web/src/main.js"])))
        self.assertIn("写入冲突", self.errors(task(write_paths=["web/src/main.js"]), task("B", "codex-3", write_paths=["web/src/main.js"])))
        self.assertEqual(self.errors(task(write_paths=["web/src/"]), task("B", "codex-3", write_paths=["web/src-extra/main.js"])), "")

    def test_noncanonical_and_glob_paths_rejected(self):
        for value in ("/root/file", "../file", "./file", "web//src", "web/../src", "web\\src", "web/*.js", "web/[a].js", "web/{a,b}", "web/?", "C:/file", " web/src", "web/src\n", "", "/"):
            with self.subTest(value=value):
                self.assertFalse(codex_queue.normalized_write_path(value))
        for value in ("web/src/", ".github/workflows/ci.yml", "docs/中文.md"):
            self.assertTrue(codex_queue.normalized_write_path(value))

    def test_missing_and_cyclic_dependency_rejected(self):
        self.assertIn("缺失依赖", self.errors(task(depends_on=["missing"])))
        self.assertIn("循环依赖", self.errors(task(depends_on=["B"]), task("B", "codex-3", depends_on=["A"])))
        self.assertIn("循环依赖", self.errors(task(depends_on=["A"])))

    def test_done_requires_done_dependencies(self):
        self.assertIn("要求依赖 A 已 done", self.errors(task(status="blocked"), done_task("B", "codex-3", depends_on=["A"])))
        self.assertEqual(self.errors(done_task(), task("B", "codex-3", status="working", depends_on=["A"])), "")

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
        self.assertIn("要求依赖 A 已 done 且审计通过", self.errors(task(status="done"), task("B", "codex-3", status="working", depends_on=["A"])))

    def test_assigned_can_wait_but_working_cannot_skip_dependency(self):
        first = task(status="blocked")
        second = task("B", "codex-3", depends_on=["A"])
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
                self.assertTrue(self.errors(task(status=malformed_status, depends_on=["B"]), task("B", "codex-3")))

    def test_display_shows_blocked_dependencies_and_independent_work(self):
        queue = {"tasks": [task(status="blocked"), task("B", "codex-3", depends_on=["A"]), task("C", "codex-4")]}
        output = codex_queue.display_queue(queue)
        self.assertIn("等待依赖: A (blocked)", output)
        self.assertIn("无关且已满足条件的任务可继续", output)
        self.assertIn("C [assigned]", output)
        self.assertIn("静态验证不核实真实 PR", output)

    def test_owner_filter_does_not_hide_other_tasks_validation_failure(self):
        queue = {"tasks": [task(), task("B", "codex-3", reviewer="codex-3")]}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.json"
            path.write_text(json.dumps(queue), encoding="utf-8")
            with redirect_stderr(io.StringIO()) as stderr, redirect_stdout(io.StringIO()) as stdout:
                result = codex_queue.main(["--queue", str(path), "--owner", "codex-2"])
            self.assertEqual(result, 1)
            self.assertIn("不能相同", stderr.getvalue())
            self.assertEqual(stdout.getvalue(), "")

    def test_cli_success_filters_owner_and_disclaims_pr_verification(self):
        queue = {"tasks": [task(pr="https://github.com/2667598938/yanshi/pull/1"), task("B", "codex-3")]}
        original = deepcopy(queue)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "queue.json"
            path.write_text(json.dumps(queue), encoding="utf-8")
            with redirect_stdout(io.StringIO()) as stdout:
                result = codex_queue.main(["--queue", str(path), "--owner", "codex-2"])
            self.assertEqual(result, 0)
            self.assertIn("A [assigned]", stdout.getvalue())
            self.assertNotIn("B [assigned]", stdout.getvalue())
            self.assertIn("产出 PR（未远端核验）", stdout.getvalue())
            self.assertEqual(json.loads(path.read_text()), original)


if __name__ == "__main__":
    unittest.main()
