"""Offline regressions for candidate binding and effective GitHub rules."""

import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from codex_merge_gate import assess, branch_status, inspect, query

HEAD, BASE = "a" * 40, "b" * 40


class GateTests(unittest.TestCase):
    def setUp(self):
        self.rule = {
            "requiredApprovingReviewCount": 0,
            "requiresCodeOwnerReviews": False,
            "requiredStatusCheckContexts": [],
        }
        self.branches = {
            "main": {
                "protected": True,
                "sha": "c" * 40,
                "ref_update_rule": self.rule,
                "active_rules": [],
            },
            "dev": {
                "protected": False,
                "sha": BASE,
                "ref_update_rule": None,
                "active_rules": [],
            },
        }
        self.status = {
            "head_sha": HEAD,
            "base_sha": BASE,
            "pr_state": "open",
            "ci_state": "success",
            "review_state": "awaiting_review",
        }
        self.check = {"name": "backend", "isRequired": False, "conclusion": "SUCCESS"}
        self.checks = {"totalCount": 1, "nodes": [self.check]}
        self.commit = {"oid": HEAD, "statusCheckRollup": {"contexts": self.checks}}
        self.pr = {
            "state": "OPEN",
            "headRefName": "candidate",
            "baseRefName": "dev",
            "isDraft": False,
            "headRefOid": HEAD,
            "baseRefOid": BASE,
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "reviewDecision": None,
            "reviews": {"totalCount": 0},
            "reviewRequests": {"totalCount": 0},
            "reviewThreads": {"totalCount": 0, "nodes": []},
            "commits": {"nodes": [{"commit": self.commit}]},
            "potentialMergeCommit": {
                "parents": {"nodes": [{"oid": BASE}, {"oid": HEAD}]}
            },
        }

    def result(self):
        return assess(self.pr, self.status, self.branches)

    def test_clean_merge_does_not_override_draft(self):
        self.pr["isDraft"] = True
        self.status["pr_state"] = "draft"
        self.assertEqual(self.result()["blockers"], ["draft"])

    def test_default_branch_requirements_do_not_apply_to_another_target(self):
        self.rule["requiredApprovingReviewCount"] = 2
        self.assertFalse(self.result()["blockers"])
        self.assertEqual(
            self.result()["assessment"], "verify_independent_audit_and_dependencies"
        )

    def test_required_reviews_need_github_decision_and_current_sha(self):
        self.branches["dev"].update(protected=True, ref_update_rule=self.rule)
        self.rule["requiredApprovingReviewCount"] = 2
        self.status["review_state"] = "approved"
        self.assertIn("missing_current_approval", self.result()["blockers"])
        self.pr["reviewDecision"] = "APPROVED"
        self.assertFalse(self.result()["blockers"])
        self.status["review_state"] = "awaiting_review"
        self.assertIn("missing_current_approval", self.result()["blockers"])

    def test_missing_or_failed_check_is_not_green(self):
        self.branches["dev"].update(protected=True, ref_update_rule=self.rule)
        self.rule["requiredStatusCheckContexts"] = ["backend"]
        self.assertIn("required_check_missing", self.result()["blockers"])
        self.check.update(isRequired=True, conclusion="CANCELLED")
        self.assertIn("required_check_not_successful", self.result()["blockers"])
        self.check["conclusion"] = "SUCCESS"
        self.status["ci_state"] = "missing"
        self.assertIn("ci_missing", self.result()["blockers"])

    def test_incomplete_threads_and_unresolved_discussions(self):
        self.pr["reviewThreads"] = {"totalCount": 101, "nodes": [{"isResolved": False}]}
        self.assertCountEqual(
            self.result()["blockers"], ["incomplete_results", "unresolved_threads"]
        )

    def test_old_merge_and_inconsistent_checks_are_rejected(self):
        self.pr["potentialMergeCommit"]["parents"]["nodes"].reverse()
        self.assertIn("unverified_merge_parents", self.result()["blockers"])
        self.commit["oid"] = BASE
        with self.assertRaises(ValueError):
            self.result()

    def test_protection_denied_preserves_effective_rule(self):
        api = Mock()
        denied = HTTPError("url", 403, "Forbidden", {}, None)
        api.get.side_effect = [
            ({"protected": True, "commit": {"sha": BASE}}, ""),
            denied,
        ]
        api.pages.return_value = []
        ref = {"name": "dev", "target": {"oid": BASE}, "refUpdateRule": self.rule}
        result = branch_status(api, ref)
        self.assertEqual(result["protection_http"], 403)
        self.assertEqual(result["ref_update_rule"], self.rule)
        self.branches["dev"].update(protected=True)
        self.assertIn("unknown_target_rules", self.result()["blockers"])

    @patch("codex_merge_gate.urlopen")
    def test_partial_graphql_response_is_not_an_empty_rule(self, open_url):
        open_url.return_value.__enter__.return_value.read.return_value = (
            b'{"errors":[{"message":"FORBIDDEN"}],"data":{"repository":null}}'
        )
        with self.assertRaisesRegex(ValueError, "FORBIDDEN"):
            query(Mock(headers={}), "example/project", 352)

    @patch("codex_merge_gate.query")
    def test_wrong_expected_sha_stops_before_inspecting_another_commit(self, lookup):
        lookup.return_value = {"pullRequest": self.pr}
        with self.assertRaisesRegex(ValueError, "expected head or base"):
            inspect(Mock(), "example/project", 352, "d" * 40, BASE)

    @patch("codex_merge_gate.branch_status")
    @patch("codex_merge_gate.query")
    def test_rules_changing_mid_read_invalidate_snapshot(self, lookup, branch):
        self.pr["baseRef"] = {"name": "dev"}
        first = {"pullRequest": self.pr, "defaultBranchRef": {"name": "main"}}
        lookup.side_effect = [
            first,
            dict(first, defaultBranchRef={"name": "main", "refUpdateRule": {}}),
        ]
        with self.assertRaisesRegex(ValueError, "changed during inspection"):
            inspect(Mock(), "example/project", 352, HEAD, BASE)
