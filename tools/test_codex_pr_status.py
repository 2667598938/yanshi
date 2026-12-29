"""Regression scenarios for review dispatch; no GitHub credentials required."""

import re
import unittest
from pathlib import Path
from unittest.mock import Mock

from codex_pr_status import (
    MIGRATION_BASES,
    PATH_FILTERS,
    GitHub,
    required_workflows,
    summarize,
)

SHA = 'a' * 40
CI = '.github/workflows/ci.yml'
IDENTITY = '.github/workflows/r1-identity.yml'
MIGRATIONS = '.github/workflows/postgres-migrations.yml'
PROJECT = '2667598938/yanshi'
PR = {'number': 32, 'head': {'sha': SHA}, 'base': {'sha': 'b' * 40}, 'state': 'open',
      'draft': False, 'merged': False, 'user': {'login': 'developer'}}


def review(i, state='APPROVED', login='reviewer', **extra):
    return {'id': i, 'state': state, 'commit_id': SHA, 'user': {'login': login, 'type': 'User'},
            'author_association': 'COLLABORATOR', 'submitted_at': f'2026-12-06T07:00:{i:02d}Z', **extra}


def run(i, path=CI, **extra):
    link = {key: PR[key] for key in ('number', 'head', 'base')}
    return {'id': i, 'path': path, 'status': 'completed', 'conclusion': 'success', 'head_sha': SHA,
            'run_number': i, 'run_attempt': 1, 'event': 'pull_request', 'pull_requests': [link], **extra}


class DispatchTests(unittest.TestCase):
    def test_old_self_and_untrusted_approval_excluded(self):
        reviews = [review(1, commit_id='c' * 40), review(2, login='Developer'),
                   review(3, author_association='CONTRIBUTOR')]
        state = summarize(PR, reviews, [run(1)], [CI])
        self.assertEqual(state['next_action'], 'request_independent_review')

    def test_dismissal_and_comments_do_not_resurrect_an_approval(self):
        reviews = [review(3, 'DISMISSED'), review(2, 'COMMENTED'), review(1)]
        self.assertEqual(summarize(PR, reviews, [], [CI])['review_state'], 'awaiting_review')

    def test_change_request_has_priority_across_reviewers(self):
        reviews = [review(2), review(3, 'COMMENTED'), review(1, 'CHANGES_REQUESTED', 'colleague')]
        self.assertEqual(summarize(PR, reviews, [], [CI])['next_action'], 'return_to_owner')
        reviews.append(review(4, 'APPROVED', 'colleague'))
        self.assertEqual(summarize(PR, reviews, [run(1)], [CI])['next_action'],
                         'verify_audit_and_merge_requirements')

    def test_missing_required_workflow_cannot_pass_via_other_pr_sha_or_workflow(self):
        runs = [run(1), run(2, IDENTITY, head_sha='d' * 40),
                run(3, IDENTITY, pull_requests=[{'number': 18}])]
        state = summarize(PR, [], runs, [CI, IDENTITY])
        self.assertEqual(state['ci_state'], 'missing')
        self.assertEqual(state['workflows'][IDENTITY], {'state': 'missing'})

    def test_same_head_must_be_checked_again_after_base_advances(self):
        moved = dict(PR, base={'sha': 'c' * 40})
        state = summarize(moved, [review(1)], [run(1)], [CI])
        self.assertEqual(state['ci_state'], 'missing')
        self.assertEqual(state['base_sha'], moved['base']['sha'])
        current = run(2, pull_requests=[moved])
        self.assertEqual(summarize(moved, [], [run(1), current], [CI])['ci_state'], 'success')

    def test_run_requires_both_commits_on_the_same_pr_link(self):
        for link in ({'number': 32}, dict(PR, base=None), dict(PR, head={'sha': 'c' * 40})):
            with self.subTest(link=link):
                other = dict(PR, number=345)
                runs = [run(1, pull_requests=[link, other])]
                self.assertEqual(summarize(PR, [], runs, [CI])['ci_state'], 'missing')

    def test_pending_rerun_supersedes_failure_and_extra_failing_workflow_blocks(self):
        runs = [run(1, run_attempt=2, status='queued', conclusion=None), run(1, conclusion='failure')]
        self.assertEqual(summarize(PR, [review(1)], runs, [CI])['next_action'], 'wait_for_ci')
        runs.append(run(2, IDENTITY, conclusion='failure'))
        self.assertEqual(summarize(PR, [review(1)], runs, [CI])['next_action'], 'return_to_owner')

    def test_old_change_request_requires_fresh_review_even_when_colleague_approves(self):
        reviews = [review(1, 'CHANGES_REQUESTED', commit_id='d' * 40), review(2, login='colleague')]
        self.assertEqual(summarize(PR, reviews, [run(1)], [CI])['review_state'], 'awaiting_review')

    def test_reporting_workflow_never_blocks_on_its_own_run(self):
        runs = [run(1), run(2, '.github/workflows/codex-coordination.yml', status='queued', conclusion=None)]
        state = summarize(PR, [review(1)], runs, [CI])
        self.assertEqual(state['ci_state'], 'success')
        self.assertEqual(set(state['workflows']), {CI})

    def test_terminal_pr_and_draft(self):
        for pr, action in ((dict(PR, draft=True), 'continue_draft'),
                           (dict(PR, state='closed'), 'record_closed'),
                           (dict(PR, state='closed', merged=True), 'record_merged')):
            self.assertEqual(summarize(pr, [], [], [CI])['next_action'], action)

    def test_paginated_reads_and_head_changes_fail_closed(self):
        api = GitHub('owner/repo')
        api.get = Mock(side_effect=[(PR, ''), ([review(1)], '<page2>; rel="next"'),
                                     ([review(2, 'DISMISSED')], ''), ({'workflow_runs': [run(1)]}, ''),
                                     (dict(PR, head={'sha': 'd' * 40}), '')])
        with self.assertRaisesRegex(ValueError, 'PR changed'):
            api.snapshot(32, [CI])
        self.assertIn('per_page=100&page=2', api.get.call_args_list[2].args[0])

    def test_base_must_be_valid_and_remain_stable_during_read(self):
        api = GitHub('owner/repo')
        api.get = Mock(return_value=(dict(PR, base={'sha': 'main'}), ''))
        with self.assertRaisesRegex(ValueError, 'unexpected base SHA'):
            api.snapshot(32, [CI])
        api.get = Mock(side_effect=[(PR, ''), ([], ''), ({'workflow_runs': [run(1)]}, ''),
                                    (dict(PR, base={'sha': 'd' * 40}), '')])
        with self.assertRaisesRegex(ValueError, 'PR changed'):
            api.snapshot(32, [CI])


class WorkflowCoverageTests(unittest.TestCase):
    def setUp(self):
        self.pr = dict(PR, number=99999999, base=dict(PR['base'], ref='dev'))
        self.end = self.pr.copy()
        self.files = [{'filename': IDENTITY}, {'filename': MIGRATIONS}]
        self.runs = [run(1, pull_requests=[self.pr])]
        self.reads = []
        self.repo = PROJECT

    def snapshot(self, *, count=None, additional=None, split=None):
        pr = dict(self.pr, changed_files=len(self.files) if count is None else count)
        responses = iter((pr, dict(self.end, changed_files=pr['changed_files'])))

        def read(path):
            self.reads.append(path)
            if path == '/pulls/99999999':
                return next(responses), ''
            if path.startswith('/pulls/99999999/reviews?'):
                return [review(1)], ''
            if path.startswith('/actions/runs?'):
                return {'workflow_runs': self.runs}, ''
            if path.startswith('/pulls/99999999/files?'):
                if split is not None and path.endswith('page=1'):
                    return self.files[:split], '<second>; rel="next"'
                return self.files[split or 0:], ''
            self.fail(path)

        api = GitHub(self.repo)
        api.get = Mock(side_effect=read)
        return api.snapshot(99999999, required_workflows(self.repo, 99999999, additional))

    def test_unregistered_candidate_needs_both_missing_workflows(self):
        result = self.snapshot()
        self.assertEqual(result['ci_state'], 'missing')
        self.assertEqual(result['next_action'], 'verify_missing_ci')
        for path in (IDENTITY, MIGRATIONS):
            self.assertEqual(result['workflows'][path], {'state': 'missing'})

    def test_status_refresh_tracks_required_workflows_without_observing_itself(self):
        root = Path(__file__).resolve().parents[1]
        status = root / '.github/workflows/codex-coordination.yml'
        config = status.read_text(encoding='utf-8')
        trigger = config.split('  workflow_run:\n', 1)[1].split('\n\n', 1)[0]
        watched = re.search(r'^    workflows: \[([^\]]+)\]$', trigger, re.MULTILINE)[1].split(', ')
        for path in (CI, *PATH_FILTERS):
            name = (root / path).read_text(encoding='utf-8').splitlines()[0].removeprefix('name: ')
            with self.subTest(workflow=path):
                self.assertIn(name, watched)
        self.assertNotIn(config.splitlines()[0].removeprefix('name: '), watched)
        self.assertIn('types: [in_progress, completed]', trigger)
        self.assertIn("github.event.workflow_run.event == 'pull_request'", config)
        self.assertIn('ref: ${{ github.event.repository.default_branch }}', config)
        self.assertIn('persist-credentials: false', config)
        self.assertNotIn(': write', config)

    def test_last_migration_run_changes_status_after_failure_and_retry(self):
        self.runs.append(run(2, IDENTITY, pull_requests=[self.pr]))
        migration = run(3, MIGRATIONS, pull_requests=[self.pr])
        self.runs.append(dict(migration, status='in_progress', conclusion=None))
        self.assertEqual(self.snapshot()['next_action'], 'wait_for_ci')
        self.runs[-1] = dict(migration, conclusion='failure')
        self.assertEqual(self.snapshot()['next_action'], 'return_to_owner')
        self.runs.append(dict(migration, run_attempt=2, status='in_progress', conclusion=None))
        self.assertEqual(self.snapshot()['ci_state'], 'pending')
        self.runs[-1] = dict(migration, run_attempt=2)
        result = self.snapshot()
        self.assertEqual(result['ci_state'], 'success')
        self.assertEqual(result['workflows'][MIGRATIONS]['attempt'], 2)

    def test_changed_paths_match_checked_in_pull_request_filters(self):
        root = Path(__file__).resolve().parents[1]
        for workflow in (IDENTITY, MIGRATIONS):
            config = (root / workflow).read_text(encoding='utf-8')
            block = re.split(r'^  [^ ]', config.split('  pull_request:\n', 1)[1], maxsplit=1, flags=re.MULTILINE)[0]
            patterns = re.findall(r"^      - '([^']+)'$", block, re.MULTILINE)
            self.assertCountEqual(patterns, PATH_FILTERS[workflow])
            if workflow == MIGRATIONS:
                branches = re.search(r'branches: \[([^\]]+)\]', block)
                self.assertIsNotNone(branches)
                self.assertCountEqual(branches[1].split(', '), MIGRATION_BASES)
            else:
                self.assertNotIn('branches:', block)
            for pattern in patterns:
                with self.subTest(workflow=workflow, pattern=pattern):
                    name = pattern.replace('**', 'nested/example.py').replace('*', '-ci')
                    self.files = [{'filename': name}]
                    result = self.snapshot()
                    self.assertEqual(set(result['workflows']), {CI, workflow})
                    self.assertEqual(result['ci_state'], 'missing')

    def test_paginated_rename_includes_previous_path(self):
        self.files = [{'filename': 'README.md'}, {
            'filename': 'archive/old.py', 'previous_filename': 'server/alembic/versions/legacy.py',
        }]
        result = self.snapshot(split=1)
        self.assertIn(MIGRATIONS, result['workflows'])
        self.assertIn('/pulls/99999999/files?per_page=100&page=2', self.reads)

    def test_identity_applies_to_any_branch_migrations_only_main_or_dev(self):
        for base in ('main', 'dev', 'integration/example'):
            with self.subTest(base=base):
                self.pr['base']['ref'] = base
                workflows = self.snapshot()['workflows']
                self.assertIn(IDENTITY, workflows)
                self.assertEqual(MIGRATIONS in workflows, base in ('main', 'dev'))

    def test_unrelated_paths_and_manual_requirements(self):
        self.files = [{'filename': name} for name in (
            'README.md', 'server/requirements/other.lock', 'server/requirements.txt',
            'web/server/requirements.lock', 'server/alembic.ini', 'rebuild/r1-01ab/doc',
        )]
        self.assertEqual(self.snapshot()['ci_state'], 'success')
        result = self.snapshot(additional=[IDENTITY])
        self.assertEqual(result['workflows'][IDENTITY]['state'], 'missing')
        self.assertNotIn(MIGRATIONS, result['workflows'])

    def test_old_run_for_different_base_does_not_discharge_check(self):
        old = dict(self.pr, base={'sha': 'c' * 40})
        self.runs += [run(2, IDENTITY, pull_requests=[old]), run(3, MIGRATIONS, pull_requests=[self.pr])]
        self.assertEqual(self.snapshot()['workflows'][IDENTITY]['state'], 'missing')

    def test_same_commit_on_other_target_does_not_discharge_check(self):
        for ref in ('integration/other', None):
            with self.subTest(ref=ref):
                old = dict(self.pr, base=dict(self.pr['base'], ref=ref))
                self.runs = [self.runs[0], run(2, MIGRATIONS, pull_requests=[old])]
                self.assertEqual(self.snapshot()['workflows'][MIGRATIONS]['state'], 'missing')

    def test_mixed_case_project_retains_registered_and_path_requirements(self):
        self.repo = PROJECT.upper()
        self.assertIn(IDENTITY, required_workflows(self.repo, 32, []))
        self.assertEqual(self.snapshot()['ci_state'], 'missing')

    def test_detected_failures_are_not_downgraded_to_missing(self):
        self.runs.append(run(2, IDENTITY, pull_requests=[self.pr], conclusion='failure'))
        result = self.snapshot()
        self.assertEqual(result['ci_state'], 'failed')
        self.assertEqual(result['workflows'][MIGRATIONS]['state'], 'missing')
        self.assertEqual(result['next_action'], 'return_to_owner')

    def test_missing_requirements_already_proven_need_no_remaining_pages(self):
        self.files.append({'filename': 'README.md'})
        self.assertEqual(self.snapshot(split=2)['ci_state'], 'missing')
        self.assertFalse(any(path.endswith('page=2') for path in self.reads))

    def test_no_file_scan_when_both_workflows_accounted_for(self):
        self.runs += [run(2, IDENTITY, pull_requests=[self.pr]),
                      run(3, MIGRATIONS, pull_requests=[self.pr], status='queued', conclusion=None)]
        self.assertEqual(self.snapshot()['ci_state'], 'pending')
        self.assertFalse(any('/files?' in p for p in self.reads))

    def test_do_not_apply_project_requirements_to_other_projects(self):
        self.repo = 'example/repo'
        self.assertEqual(self.snapshot()['ci_state'], 'success')
        self.assertFalse(any('/files?' in p for p in self.reads))

    def test_incomplete_file_listing_cannot_establish_absence(self):
        for paths in (['README.md'], ['README.md', 'README.md']):
            with self.subTest(paths=paths):
                self.files = [{'filename': name} for name in paths]
                with self.assertRaisesRegex(ValueError, 'file'):
                    self.snapshot(count=2)

    def test_empty_paths_or_unknown_base_cannot_clear_checks(self):
        for name in (None, ''):
            with self.subTest(name=name):
                self.files = [{'filename': name}]
                with self.assertRaisesRegex(ValueError, 'file'):
                    self.snapshot()
        self.pr['base']['ref'] = ''
        self.files = [{'filename': MIGRATIONS}]
        with self.assertRaisesRegex(ValueError, 'base'):
            self.snapshot()

    def test_retargeting_to_same_sha_must_invalidate_read(self):
        self.end['base'] = dict(self.pr['base'], ref='integration/other')
        with self.assertRaisesRegex(ValueError, 'PR changed'):
            self.snapshot()


if __name__ == '__main__':
    unittest.main()
