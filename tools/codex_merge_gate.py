"""Inspect PR and branch gates without requesting approval or authorizing a merge."""

import argparse
import json
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from codex_pr_status import GitHub, required_workflows

QUERY = """
query($owner:String!, $repo:String!, $number:Int!) {
  repository(owner:$owner, name:$repo) {
    defaultBranchRef { ...branch }
    pullRequest(number:$number) {
      state isDraft mergeable mergeStateStatus reviewDecision
      baseRefName baseRefOid headRefName headRefOid baseRef { ...branch }
      potentialMergeCommit { oid tree { oid } parents(first:3) { nodes { oid } } }
      reviews(first:1) { totalCount }
      reviewRequests(first:1) { totalCount }
      reviewThreads(first:100) { totalCount nodes { isResolved } }
      commits(last:1) { nodes { commit { oid statusCheckRollup {
        contexts(first:100) {
          totalCount nodes {
            ... on CheckRun {
              name conclusion isRequired(pullRequestNumber:$number)
              checkSuite { app { databaseId } }
            }
            ... on StatusContext { name:context state isRequired(pullRequestNumber:$number) }
          }
        }
      } } } }
    }
  }
}
fragment branch on Ref {
  name target { oid }
  refUpdateRule {
    pattern requiredApprovingReviewCount requiresCodeOwnerReviews requiredStatusCheckContexts
    requiresConversationResolution allowsForcePushes allowsDeletions requiresLinearHistory
    requiresSignatures blocksCreations
  }
}
"""


def query(api, repo, number):
    owner, name = repo.split("/")
    variables = {"owner": owner, "repo": name, "number": number}
    request = Request(
        "https://api.github.com/graphql",
        headers={**api.headers, "Content-Type": "application/json"},
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
    )
    with urlopen(request, timeout=20) as response:
        result = json.load(response)
    if result.get("errors"):
        raise ValueError(
            "incomplete GitHub GraphQL response: " + result["errors"][0]["message"]
        )
    return result["data"]["repository"]


def rule_summary(rule):
    """Keep the gate parameters, without copying bypass lists or reviewer identities."""
    kind = rule["type"]
    result = {"type": kind, "ruleset_id": rule.get("ruleset_id")}
    params = rule.get("parameters")
    fields = {
        "required_status_checks": (
            "required_status_checks",
            "strict_required_status_checks_policy",
        ),
        "pull_request": (
            "required_approving_review_count",
            "require_code_owner_review",
            "require_last_push_approval",
            "required_review_thread_resolution",
            "dismiss_stale_reviews_on_push",
        ),
    }
    if kind in fields and isinstance(params, dict):
        result["parameters"] = {k: params[k] for k in fields[kind] if k in params}
    return result


def branch_status(api, ref):
    name = quote(ref["name"], safe="")
    path = "/branches/" + name
    branch, _ = api.get(path)
    if branch["commit"]["sha"] != ref["target"]["oid"]:
        raise ValueError("branch moved during inspection")
    rules = list(api.pages("/rules/branches/" + name))
    result = {
        "sha": ref["target"]["oid"],
        "protected": branch["protected"],
        "ref_update_rule": ref["refUpdateRule"],
        "active_rules": [rule_summary(r) for r in rules],
    }
    # A missing administrative permission is not evidence that protection is off.
    try:
        full, _ = api.get(path + "/protection")
    except HTTPError as exc:
        if exc.code not in {403, 404}:
            raise
        result["protection_http"] = exc.code
    else:
        result["protection_http"] = 200
        result["enforce_admins"] = (full.get("enforce_admins") or {}).get("enabled")
        status = full.get("required_status_checks") or {}
        result["strict_checks"] = status.get("strict")
        result["status_checks"] = status.get("checks", [])
        result["status_contexts"] = status.get("contexts", [])
        reviews = full.get("required_pull_request_reviews") or {}
        result["dismiss_stale_reviews"] = reviews.get("dismiss_stale_reviews")
        result["review_requirements"] = {
            k: reviews[k]
            for k in (
                "required_approving_review_count",
                "require_code_owner_reviews",
                "require_last_push_approval",
            )
            if k in reviews
        }
    return result


def check_binding(entry, source):
    if not isinstance(entry, dict):
        return None
    name, app = entry.get("context"), entry.get(source)
    if not isinstance(name, str) or not name.strip():
        return None
    if app is not None:
        if type(app) is not int:
            return None
        if source == "app_id" and app == -1:
            app = None  # Classic branch protection allows any source.
        elif app <= 0:
            return None
    return name, app


def requirements(target):
    """Accumulate classic protection and all matching rulesets for this target only."""
    classic = target["ref_update_rule"] or {}
    reviews = target.get("review_requirements", {})
    needs_approval = bool(
        classic.get("requiredApprovingReviewCount")
        or classic.get("requiresCodeOwnerReviews")
        or any(reviews.values())
    )
    known = not (target["protected"] and not classic and not target["active_rules"])
    contexts = classic.get("requiredStatusCheckContexts") or []
    bindings = [
        check_binding({"context": name}, "app_id")
        for name in contexts + target.get("status_contexts", [])
    ]
    bindings.extend(check_binding(c, "app_id") for c in target.get("status_checks", []))
    for rule in target["active_rules"]:
        params = rule.get("parameters", {})
        if rule["type"] == "pull_request":
            count = params.get("required_approving_review_count")
            if type(count) is not int or count < 0:
                known = False
            elif (
                count
                or params.get("require_code_owner_review")
                or params.get("require_last_push_approval")
            ):
                needs_approval = True
        elif rule["type"] == "required_status_checks":
            entries = params.get("required_status_checks")
            if not isinstance(entries, list):
                known = False
                continue
            bindings.extend(check_binding(c, "integration_id") for c in entries)
    if None in bindings:
        known = False
    checks = {binding for binding in bindings if binding is not None}
    # Classic contexts duplicate the names in checks, without the app binding.
    bound_names = {name for name, app in checks if app is not None}
    checks.difference_update((name, None) for name in bound_names)
    return known, needs_approval, checks


def missing_checks(expected, required):
    # A status context has no verified GitHub App identity. Only a check
    # run from the configured integration can satisfy a source-bound rule.
    present = set()
    for check in required:
        name = check["name"]
        app = (check.get("checkSuite") or {}).get("app") or {}
        present.add((name, None))
        if type(app.get("databaseId")) is int:
            present.add((name, app["databaseId"]))
    return [
        {"context": name, "app_id": app}
        for name, app in sorted(
            expected - present, key=lambda pair: (pair[0], pair[1] or 0)
        )
    ]


def assess(pr, status, branches):
    """Explain observable blockers. Even clean results still need a project audit."""
    head, base = status["head_sha"], status["base_sha"]
    commit = pr["commits"]["nodes"][0]["commit"]
    state = "draft" if pr["state"] == "OPEN" and pr["isDraft"] else pr["state"].lower()
    target = branches[pr["baseRefName"]]
    if (
        head != pr["headRefOid"]
        or head != commit["oid"]
        or base != pr["baseRefOid"]
        or base != target["sha"]
        or state != status["pr_state"]
    ):
        raise ValueError("inconsistent PR revision or state")
    blockers = []
    if state != "open":
        blockers.append(state)
    if pr["mergeable"] != "MERGEABLE" or pr["mergeStateStatus"] != "CLEAN":
        blockers.append("merge_state_" + pr["mergeStateStatus"].lower())
    merge = pr["potentialMergeCommit"]
    if not merge or [p["oid"] for p in merge["parents"]["nodes"]] != [base, head]:
        blockers.append("unverified_merge_parents")
    if status["ci_state"] != "success":
        blockers.append("ci_" + status["ci_state"])
    if pr["reviewDecision"] in {"REVIEW_REQUIRED", "CHANGES_REQUESTED"}:
        blockers.append(pr["reviewDecision"].lower())
    if status["review_state"] == "changes_requested":
        blockers.append("current_revision_changes_requested")
    known, needs_approval, expected = requirements(target)
    if not known:
        blockers.append("unknown_target_rules")
    if needs_approval and (
        pr["reviewDecision"] != "APPROVED" or status["review_state"] != "approved"
    ):
        blockers.append("missing_current_approval")
    threads = pr["reviewThreads"]
    checks = (commit["statusCheckRollup"] or {}).get(
        "contexts", {"totalCount": 0, "nodes": []}
    )
    if any(c["totalCount"] != len(c["nodes"]) for c in (threads, checks)):
        blockers.append("incomplete_results")
    if any(not t["isResolved"] for t in threads["nodes"]):
        blockers.append("unresolved_threads")
    required = [c for c in checks["nodes"] if c["isRequired"]]
    if any(c.get("conclusion", c.get("state")) != "SUCCESS" for c in required):
        blockers.append("required_check_not_successful")
    missing = missing_checks(expected, required)
    if missing:
        blockers.append("required_check_missing")
    return {
        **status,
        "base": pr["baseRefName"],
        "head": pr["headRefName"],
        "merge": merge,
        "mergeable": pr["mergeable"],
        "merge_state": pr["mergeStateStatus"],
        "review_decision": pr["reviewDecision"],
        "review_count": pr["reviews"]["totalCount"],
        "review_requests": pr["reviewRequests"]["totalCount"],
        "threads": threads,
        "head_checks": checks,
        "missing_checks": missing,
        "branches": branches,
        "blockers": blockers,
        "assessment": "blocked"
        if blockers
        else "verify_independent_audit_and_dependencies",
    }


def inspect(api, repo, number, expected_head, expected_base):
    before = query(api, repo, number)
    pr = before["pullRequest"]
    if pr["headRefOid"] != expected_head or pr["baseRefOid"] != expected_base:
        raise ValueError("expected head or base SHA no longer matches")
    refs = {r["name"]: r for r in (before["defaultBranchRef"], pr["baseRef"])}
    branches = {name: branch_status(api, ref) for name, ref in refs.items()}
    status = api.snapshot(number, required_workflows(repo, number, []))
    if query(api, repo, number) != before or any(
        branch_status(api, ref) != branches[name] for name, ref in refs.items()
    ):
        raise ValueError("PR, checks or branch rules changed during inspection")
    return assess(pr, status, branches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pr", type=int)
    parser.add_argument("--repo", default="2667598938/yanshi")
    parser.add_argument("--expect-head", required=True)
    parser.add_argument("--expect-base", required=True)
    args = parser.parse_args()
    if (
        args.pr < 1
        or not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo, re.ASCII)
        or not all(
            re.fullmatch("[0-9a-f]{40}", sha)
            for sha in (args.expect_head, args.expect_base)
        )
    ):
        parser.error("expected positive PR, owner/repository and full SHA values")
    try:
        data = inspect(
            GitHub(args.repo), args.repo, args.pr, args.expect_head, args.expect_base
        )
    except (URLError, OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        sys.exit(f"Unable to verify gates: {exc}")
    print(json.dumps(data, indent=2, ensure_ascii=False))
    if data["blockers"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
