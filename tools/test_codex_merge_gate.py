"""Offline regressions for candidate binding and effective GitHub rules."""

import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from codex_merge_gate import assess, branch_status, inspect, query

HEAD, BASE = "a" * 40, "b" * 40
NO_APPROVAL = {
    "required_approving_review_count": 0,
    "require_code_owner_review": False,
    "require_last_push_approval": False,
}


class GateFixture(unittest.TestCase):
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


class GateTests(GateFixture):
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
        self.branches["dev"].update(
            protected=True,
            ref_update_rule=self.rule,
            protection_http=200,
            review_requirements={
                "required_approving_review_count": 2,
                "require_code_owner_reviews": False,
                "require_last_push_approval": False,
            },
        )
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


class RulesetTests(GateFixture):
    def setUp(self):
        super().setUp()
        self.check.update(isRequired=True, checkSuite={"app": {"databaseId": 17}})
        self.ref = {"name": "dev", "target": {"oid": BASE}, "refUpdateRule": None}
        self.required = {
            "type": "required_status_checks",
            "ruleset_id": 41,
            "parameters": {
                "strict_required_status_checks_policy": True,
                "required_status_checks": [
                    {"context": "backend", "integration_id": 17}
                ],
            },
        }

    def result(self, rules, protection=None, classic=None, *, denied=None):
        api = Mock()
        api.pages.return_value = rules
        full = (
            (protection or {}, "")
            if denied is None
            else HTTPError("url", denied, "Unavailable", {}, None)
        )
        api.get.side_effect = [({"protected": True, "commit": {"sha": BASE}}, ""), full]
        ref = dict(self.ref, refUpdateRule=classic)
        self.branches["dev"] = branch_status(api, ref)
        return assess(self.pr, self.status, self.branches)

    def test_capture_required_source_even_without_admin_access(self):
        result = self.result([self.required], denied=403)
        target = result["branches"]["dev"]
        self.assertEqual(target["protection_http"], 403)
        self.assertEqual(target["active_rules"], [self.required])
        self.assertEqual(result["blockers"], ["unknown_target_rules"])
        self.assertEqual(result["missing_checks"], [])
        self.assertCountEqual(
            result["unverified_requirements"]["dev"],
            ["check_sources", "approval_conditions"],
        )

    def test_successful_name_from_another_app_does_not_count(self):
        for suite in (None, {"app": None}, {"app": {"databaseId": 50}}):
            with self.subTest(suite=suite):
                self.check["checkSuite"] = suite
                result = self.result([self.required])
                self.assertIn("required_check_missing", result["blockers"])

    def test_each_rule_adds_requirements_without_overwriting_classic_checks(self):
        other = {
            "type": "required_status_checks",
            "ruleset_id": 45,
            "parameters": {"required_status_checks": [{"context": "identity"}]},
        }
        classic = {
            "requiredStatusCheckContexts": ["migration"],
            "requiredApprovingReviewCount": 0,
            "requiresCodeOwnerReviews": False,
        }
        result = self.result([self.required, other], classic=classic)
        self.assertEqual(
            result["missing_checks"],
            [
                {"context": "identity", "app_id": None},
                {"context": "migration", "app_id": None},
            ],
        )
        self.assertCountEqual(
            result["blockers"], ["unknown_target_rules", "required_check_missing"]
        )

    def test_classic_protection_app_binding_also_applies(self):
        full = {
            "required_status_checks": {
                "strict": True,
                "contexts": ["backend"],
                "checks": [{"context": "backend", "app_id": 50}],
            }
        }
        self.assertIn(
            "required_check_missing", self.result([self.required], full)["blockers"]
        )

    def test_optional_check_or_omitted_status_rollup_cannot_satisfy_requirement(self):
        self.check["isRequired"] = False
        self.assertIn(
            "required_check_missing", self.result([self.required])["blockers"]
        )
        commit = self.pr["commits"]["nodes"][0]["commit"]
        commit["statusCheckRollup"] = None
        self.assertIn(
            "required_check_missing", self.result([self.required])["blockers"]
        )

    def test_active_pull_request_rules_require_both_platform_and_current_review(self):
        for key, value in [
            ("required_approving_review_count", 2),
            ("require_code_owner_review", True),
            ("require_last_push_approval", True),
        ]:
            with self.subTest(key=key):
                params = {**NO_APPROVAL, key: value}
                rules = [
                    {"type": "pull_request", "ruleset_id": 22, "parameters": params}
                ]
                self.status["review_state"] = "approved"
                self.pr["reviewDecision"] = None
                self.assertIn(
                    "missing_current_approval", self.result(rules)["blockers"]
                )
                self.pr["reviewDecision"] = "APPROVED"
                self.assertFalse(self.result(rules)["blockers"])
                self.status["review_state"] = "awaiting_review"
                self.assertIn(
                    "missing_current_approval", self.result(rules)["blockers"]
                )

    def test_unreadable_required_parameters_cannot_clear_a_gate(self):
        for kind in ("pull_request", "required_status_checks"):
            for parameters in (None, {}):
                with self.subTest(kind=kind, parameters=parameters):
                    rule = {"type": kind, "ruleset_id": 23, "parameters": parameters}
                    self.assertIn(
                        "unknown_target_rules", self.result([rule])["blockers"]
                    )

    def test_no_approval_requirement_and_unrelated_rules(self):
        self.assertFalse(
            self.result([{"type": "non_fast_forward", "ruleset_id": 4}])["blockers"]
        )
        self.assertFalse(
            self.result(
                [
                    {
                        "type": "pull_request",
                        "parameters": NO_APPROVAL,
                    }
                ]
            )["blockers"]
        )

    @patch("codex_merge_gate.branch_status")
    @patch("codex_merge_gate.query")
    def test_changed_rest_rules_invalidate_snapshot_even_if_graphql_did_not_change(
        self, lookup, branch
    ):
        self.pr["baseRef"] = self.ref
        lookup.return_value = {"pullRequest": self.pr, "defaultBranchRef": self.ref}
        old = self.branches["dev"]
        branch.side_effect = [old, dict(old, active_rules=[self.required])]
        api = Mock()
        api.snapshot.return_value = self.status
        with self.assertRaisesRegex(ValueError, "changed during inspection"):
            inspect(api, "example/project", 42, HEAD, BASE)

    def test_named_context_and_source_bound_requirement_report_one_missing_check(self):
        self.check["name"] = "other"
        full = {
            "required_status_checks": {
                "contexts": ["backend"],
                "checks": [{"context": "backend", "app_id": 17}],
            }
        }
        result = self.result([self.required], full)
        self.assertEqual(
            result["missing_checks"], [{"context": "backend", "app_id": 17}]
        )

    def test_status_context_may_satisfy_unbound_check_only(self):
        self.check.clear()
        self.check.update(name="backend", state="SUCCESS", isRequired=True)
        full = {
            "required_status_checks": {
                "contexts": ["backend"],
                "checks": [{"context": "backend", "app_id": -1}],
            }
        }
        self.assertFalse(self.result([], full, self.rule)["blockers"])
        self.assertIn(
            "required_check_missing", self.result([self.required], full)["blockers"]
        )

    def test_confirmation_of_last_push_in_classic_rule_and_hidden_identities(self):
        full = {
            "required_pull_request_reviews": {
                "require_last_push_approval": True,
                "dismissal_restrictions": {"users": [{"login": "not-for-output"}]},
            }
        }
        result = self.result([], full, self.rule)
        self.assertNotIn("not-for-output", str(result))
        self.assertIn("missing_current_approval", result["blockers"])

    def test_required_source_parameters_must_be_well_formed(self):
        entries = self.required["parameters"]["required_status_checks"]
        for value in (
            None,
            {},
            {"context": "  "},
            {"context": "backend", "integration_id": True},
        ):
            with self.subTest(value=value):
                entries[:] = [value]
                self.assertIn(
                    "unknown_target_rules", self.result([self.required])["blockers"]
                )

    def test_reader_compares_effective_rules_twice_and_retains_draft(self):
        self.pr.update(isDraft=True, baseRef=self.ref)
        self.status["pr_state"] = "draft"
        api = Mock()
        api.snapshot.return_value = self.status
        api.get.side_effect = [
            ({"protected": True, "commit": {"sha": BASE}}, ""),
            HTTPError("url", 403, "Forbidden", {}, None),
        ] * 2
        api.pages.return_value = [self.required]
        with patch(
            "codex_merge_gate.query",
            return_value={"pullRequest": self.pr, "defaultBranchRef": self.ref},
        ):
            result = inspect(api, "example/project", 42, HEAD, BASE)
        self.assertEqual(api.pages.call_count, 2)
        self.assertCountEqual(result["blockers"], ["draft", "unknown_target_rules"])
        self.assertEqual(result["assessment"], "blocked")

    def test_name_only_success_when_protection_is_unreadable_is_not_verified(self):
        classic = dict(self.rule, requiredStatusCheckContexts=["backend"])
        for status in (403, 404):
            with self.subTest(status=status):
                result = self.result([], classic=classic, denied=status)
                self.assertEqual(result["assessment"], "blocked")
                self.assertEqual(result["missing_checks"], [])
                self.assertCountEqual(
                    result["unverified_requirements"]["dev"],
                    ["check_sources", "approval_conditions"],
                )

    def test_classic_context_needs_explicit_app_or_explicit_unbound_entry(self):
        classic = dict(self.rule, requiredStatusCheckContexts=["backend"])
        for checks in (
            [],
            [{"context": "backend"}],
            [{"context": "unrelated", "app_id": 17}],
        ):
            with self.subTest(checks=checks):
                full = {
                    "required_status_checks": {
                        "contexts": ["backend"],
                        "checks": checks,
                    }
                }
                result = self.result([self.required], full, classic)
                self.assertIn("unknown_target_rules", result["blockers"])
                self.assertEqual(
                    result["unverified_requirements"]["dev"], ["check_sources"]
                )
        for app_id in (None, -1, 17):
            with self.subTest(app_id=app_id):
                full = {
                    "required_status_checks": {
                        "contexts": ["backend"],
                        "checks": [{"context": "backend", "app_id": app_id}],
                    }
                }
                self.assertFalse(self.result([], full, classic)["blockers"])

    def test_partial_approval_rule_remains_unknown_after_an_approval(self):
        self.status["review_state"] = "approved"
        self.pr["reviewDecision"] = "APPROVED"
        for field in NO_APPROVAL:
            for value in (None, "false"):
                with self.subTest(field=field, value=value):
                    params = dict(NO_APPROVAL)
                    if value is None:
                        del params[field]
                    else:
                        params[field] = value
                    result = self.result(
                        [{"type": "pull_request", "parameters": params}]
                    )
                    self.assertIn("unknown_target_rules", result["blockers"])
                    self.assertEqual(
                        result["unverified_requirements"]["dev"],
                        ["approval_conditions"],
                    )

    def test_incomplete_classic_review_and_known_blockers_are_both_reported(self):
        classic = dict(self.rule, requiredApprovingReviewCount=1)
        incomplete = {
            "required_pull_request_reviews": {"required_approving_review_count": 1}
        }
        result = self.result([], incomplete, classic)
        self.assertCountEqual(
            result["blockers"], ["missing_current_approval", "unknown_target_rules"]
        )
        self.assertEqual(
            result["unverified_requirements"]["dev"], ["approval_conditions"]
        )

    def test_partial_default_protection_does_not_block_a_different_target(self):
        self.branches["main"]["protection_http"] = 403
        result = self.result([self.required])
        self.assertTrue(result["unverified_requirements"]["main"])
        self.assertFalse(result["unverified_requirements"]["dev"])
        self.assertFalse(result["blockers"])

    def test_invalid_approval_flag_is_unknown_without_inventing_a_requirement(self):
        params = dict(NO_APPROVAL, require_last_push_approval="false")
        result = self.result([{"type": "pull_request", "parameters": params}])
        self.assertEqual(result["blockers"], ["unknown_target_rules"])
        classic = {
            "required_pull_request_reviews": {"require_code_owner_reviews": "no"}
        }
        self.assertEqual(
            self.result([], classic, self.rule)["blockers"], ["unknown_target_rules"]
        )

    def test_partial_protection_preserves_a_missing_source_bound_check(self):
        self.check["checkSuite"]["app"]["databaseId"] = 18
        result = self.result([self.required], denied=403)
        self.assertEqual(
            result["missing_checks"], [{"context": "backend", "app_id": 17}]
        )
        self.assertCountEqual(
            result["blockers"], ["unknown_target_rules", "required_check_missing"]
        )
