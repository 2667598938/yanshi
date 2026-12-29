"""Read a PR's GitHub review and Actions evidence as a JSON scheduling hint."""

import argparse
import json
import os
import re
import sys
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PROJECT = '2667598938/yanshi'
IDENTITY = '.github/workflows/r1-identity.yml'
MIGRATIONS = '.github/workflows/postgres-migrations.yml'

# Mirror the pull_request filters in trusted code. The status reader uses
# only the standard library and does not load workflow definitions from a PR.
PATH_FILTERS = {
    IDENTITY: (
        'rebuild/r1-01a/**',
        IDENTITY,
        'docs/specification-baseline/review-archives/R1-01A-admission/contracts/**',
    ),
    MIGRATIONS: (
        'server/alembic/**',
        'server/app/tests/postgres_room_migration_check.py',
        'server/scripts/check_postgres_room_migration.sh',
        'server/requirements*.lock',
        MIGRATIONS,
    ),
}
MIGRATION_BASES = {'main', 'dev'}


def matches_path(name, pattern):
    if pattern.endswith('/**'):
        return name.startswith(pattern[:-2])
    # GitHub's single * never matches a slash.
    return name.count('/') == pattern.count('/') and fnmatchcase(name, pattern)


def revision(pr):
    return (pr['head']['sha'], pr['base']['sha'], pr['base'].get('ref'), pr.get('changed_files'),
            pr['state'], pr['draft'], pr['merged'])


def review_state(pr, reviews):
    author = pr['user']['login'].casefold()
    latest = {}
    for review in sorted(reviews, key=lambda r: (r.get('submitted_at') or '', r['id'])):
        user = review.get('user') or {}
        login = user.get('login', '').casefold()
        if not login or login == author or user.get('type') != 'User':
            continue
        if review.get('author_association') not in {'OWNER', 'MEMBER', 'COLLABORATOR'}:
            continue
        if review['state'] in {'APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'}:
            latest[login] = review
    current = [r for r in latest.values() if r.get('commit_id') == pr['head']['sha']]
    decisions = {r['state'] for r in current}
    if 'CHANGES_REQUESTED' in decisions:
        return 'changes_requested'
    # A fix needs the reviewer who requested changes to see the new revision.
    if any(r['state'] == 'CHANGES_REQUESTED' for r in latest.values()):
        return 'awaiting_review'
    if 'APPROVED' in decisions:
        return 'approved'
    return 'awaiting_review'


def ci_summary(pr, runs, required):
    latest = {}
    for run in runs:
        if run['head_sha'] != pr['head']['sha'] or run['event'] != 'pull_request':
            continue
        # Retargeting a PR or advancing its base can change the tested merge
        # without changing the head. Require one link for the exact pair.
        if not any(item.get('number') == pr['number']
                   and (item.get('head') or {}).get('sha') == pr['head']['sha']
                   and (item.get('base') or {}).get('sha') == pr['base']['sha']
                   and item['base'].get('ref') == pr['base'].get('ref')
                   for item in run.get('pull_requests') or []):
            continue
        path = run['path']
        if path == '.github/workflows/codex-coordination.yml':
            continue  # This reporting job observes CI; it never supplies CI evidence.
        # A new run supersedes an older run; reruns increment run_attempt.
        order = (run['run_number'], run['run_attempt'], run['id'])
        if path not in latest or order > latest[path][0]:
            latest[path] = (order, run)
    workflows = {}
    for path in sorted(set(required) | set(latest)):
        if path not in latest:
            workflows[path] = {'state': 'missing'}
            continue
        run = latest[path][1]
        if run['status'] != 'completed':
            state = 'pending'
        elif run['conclusion'] == 'success':
            state = 'success'
        else:
            state = 'failed'
        workflows[path] = {'state': state, 'run_id': run['id'], 'attempt': run['run_attempt'],
                           'conclusion': run['conclusion']}
    states = {w['state'] for w in workflows.values()}
    for state in ('failed', 'missing', 'pending'):
        if state in states:
            return state, workflows
    return 'success', workflows


def summarize(pr, reviews, runs, required):
    state = 'merged' if pr['merged'] else pr['state']
    if state == 'open' and pr['draft']:
        state = 'draft'
    review = review_state(pr, reviews)
    ci, workflows = ci_summary(pr, runs, required)
    if state in {'closed', 'merged'}:
        action = 'record_' + state
    elif ci == 'failed' or review == 'changes_requested':
        action = 'return_to_owner'
    elif state == 'draft':
        action = 'continue_draft'
    elif ci == 'missing':
        action = 'verify_missing_ci'
    elif review != 'approved':
        action = 'request_independent_review'
    elif ci == 'pending':
        action = 'wait_for_ci'
    else:
        action = 'verify_audit_and_merge_requirements'
    return {'pr': pr['number'], 'head_sha': pr['head']['sha'], 'base_sha': pr['base']['sha'], 'pr_state': state,
            'review_state': review, 'ci_state': ci, 'workflows': workflows, 'next_action': action}


class GitHub:
    def __init__(self, repo):
        self.repo = repo
        self.base = 'https://api.github.com/repos/' + repo
        self.headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'yanshi-codex-pr-status',
                        'X-GitHub-Api-Version': '2022-11-28'}
        token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
        if token:
            self.headers['Authorization'] = 'Bearer ' + token

    def get(self, path):
        with urlopen(Request(self.base + path, headers=self.headers), timeout=15) as response:
            return json.load(response), response.headers.get('Link', '')

    def pages(self, path, key=None):
        separator = '&' if '?' in path else '?'
        page = 1
        while True:
            body, links = self.get(f'{path}{separator}per_page=100&page={page}')
            yield from body[key] if key else body
            if 'rel="next"' not in links:
                return
            page += 1

    def missing_workflows(self, pr, accounted):
        """Look up changed files only for project checks with no requirement or matching run."""
        if self.repo.casefold() != PROJECT:
            return set()
        base = pr['base']['ref']
        if not isinstance(base, str) or not base:
            raise ValueError('missing PR base branch')
        possible = {IDENTITY}
        if base in MIGRATION_BASES:
            possible.add(MIGRATIONS)
        possible.difference_update(accounted)
        if not possible:
            return set()

        matched, seen = set(), set()
        for change in self.pages(f"/pulls/{pr['number']}/files"):
            name = change['filename']
            if not isinstance(name, str) or not name:
                raise ValueError('missing PR filename')
            if name in seen:
                raise ValueError('duplicate file during PR pagination')
            seen.add(name)
            names = (name, change.get('previous_filename'))
            for workflow in possible - matched:
                if any(matches_path(path, pattern) for path in names if path
                       for pattern in PATH_FILTERS[workflow]):
                    matched.add(workflow)
            if possible <= matched:
                return possible
        # GitHub caps this endpoint at 3,000 files. An unseen path may require a check.
        if len(seen) != pr['changed_files']:
            raise ValueError('incomplete PR file list')
        return possible & matched

    def snapshot(self, number, required):
        path = f'/pulls/{number}'
        pr, _ = self.get(path)
        sha = pr['head']['sha']
        for ref in ('head', 'base'):
            if not re.fullmatch('[0-9a-f]{40}', pr[ref]['sha']):
                raise ValueError(f'unexpected {ref} SHA')
        reviews = list(self.pages(path + '/reviews'))
        runs = list(self.pages('/actions/runs?event=pull_request&head_sha=' + sha, 'workflow_runs'))
        snapshot = summarize(pr, reviews, runs, required)
        missing = self.missing_workflows(pr, snapshot['workflows'])
        if missing:
            snapshot = summarize(pr, reviews, runs, [*required, *missing])
        end, _ = self.get(path)
        if revision(pr) != revision(end):
            raise ValueError('PR changed during this read; retry')
        return snapshot


def required_workflows(repo, number, additional):
    path = Path(__file__).resolve().parents[1] / 'docs/specification-baseline/management/FOUR-CODEX-QUEUE.json'
    queue = json.loads(path.read_text(encoding='utf-8'))
    registered = (queue['required_workflows_by_pr'].get(str(number), [])
                  if repo.casefold() == queue['repository'].casefold() else [])
    return list(dict.fromkeys(['.github/workflows/ci.yml', *registered, *(additional or [])]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pr', type=int)
    parser.add_argument('--repo', default=PROJECT)
    parser.add_argument('--require-workflow', metavar='PATH', action='append',
                        help='Required workflow path; repeat for additional workflows. Default: .github/workflows/ci.yml')
    args = parser.parse_args()
    if args.pr < 1 or not re.fullmatch(r'[\w.-]+/[\w.-]+', args.repo, re.ASCII):
        parser.error('expected a positive PR number and owner/repository')
    try:
        snapshot = GitHub(args.repo).snapshot(args.pr, required_workflows(args.repo, args.pr, args.require_workflow))
    except HTTPError as exc:
        sys.exit(f'GitHub returned HTTP {exc.code}; verify repository access, token and rate limit')
    except (URLError, OSError, ValueError, KeyError, TypeError) as exc:
        sys.exit(f'Unable to verify PR state: {exc}')
    print(json.dumps(snapshot, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
