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
            ... on CheckRun { name conclusion isRequired(pullRequestNumber:$number) }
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
        "active_rules": [
            {"type": r["type"], "ruleset_id": r["ruleset_id"]} for r in rules
        ],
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
        result["strict_checks"] = (full.get("required_status_checks") or {}).get(
            "strict"
        )
        result["dismiss_stale_reviews"] = (
            full.get("required_pull_request_reviews") or {}
        ).get("dismiss_stale_reviews")
    return result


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
    rule = target["ref_update_rule"]
    if target["protected"] and not rule and not target["active_rules"]:
        blockers.append("unknown_target_rules")
    if (
        rule
        and (rule["requiredApprovingReviewCount"] or rule["requiresCodeOwnerReviews"])
        and (pr["reviewDecision"] != "APPROVED" or status["review_state"] != "approved")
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
    if rule and set(rule["requiredStatusCheckContexts"]) - {
        c["name"] for c in required
    }:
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
    if query(api, repo, number) != before:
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
