"""Regression scenarios for review dispatch; no GitHub credentials required."""

import unittest
from unittest.mock import Mock

from codex_pr_status import GitHub, summarize

SHA = 'a' * 40
CI = '.github/workflows/ci.yml'
IDENTITY = '.github/workflows/r1-identity.yml'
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


if __name__ == '__main__':
    unittest.main()
