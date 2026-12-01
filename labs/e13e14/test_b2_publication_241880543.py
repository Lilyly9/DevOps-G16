"""Offline publication tests; no Git writes, credentials or GitHub traffic."""
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import publish_b2 as publisher


class B2Publication(unittest.TestCase):
    def pull(self):
        return {'number': 999, 'html_url': 'https://github.com/Lilyly9/DevOps-G16/pull/999', 'draft': True,
                'head': {'sha': 'a' * 40, 'ref': publisher.BRANCH, 'repo': {'full_name': publisher.REPOSITORY}},
                'base': {'ref': 'main'}}

    def test_new_draft_uses_exact_reviewed_body_and_pushed_commit(self):
        calls = []
        body = 'Actual cloud result\n\nRemaining review items\n'
        def request(method, path, value=None):
            calls.append((method, path, value))
            if path == publisher.API_ROOT:
                return {'full_name': publisher.REPOSITORY, 'default_branch': 'main'}
            if '/git/ref/' in path:
                return {'object': {'sha': 'a' * 40}}
            if method == 'GET':
                return []
            return self.pull()
        receipt = publisher.ensure_pull_request('a' * 40, body, request)
        self.assertEqual(receipt['status'], 'CREATED_DRAFT')
        sent = calls[-1][2]
        self.assertEqual(sent['body'], body)
        self.assertTrue(sent['draft'])
        self.assertEqual(sent['head'], publisher.BRANCH)
        self.assertFalse(sent['maintainer_can_modify'])

    def test_existing_pr_is_retained_without_edit_or_duplicate(self):
        methods = []
        def request(method, path, value=None):
            methods.append(method)
            if path == publisher.API_ROOT:
                return {'full_name': publisher.REPOSITORY, 'default_branch': 'main'}
            if '/git/ref/' in path:
                return {'object': {'sha': 'a' * 40}}
            return [self.pull()]
        receipt = publisher.ensure_pull_request('a' * 40, 'new body', request)
        self.assertEqual(receipt['status'], 'EXISTING')
        self.assertEqual(set(methods), {'GET'})

    def test_changed_remote_head_is_refused_before_create(self):
        methods = []
        def request(method, path, value=None):
            methods.append(method)
            if path == publisher.API_ROOT:
                return {'full_name': publisher.REPOSITORY, 'default_branch': 'main'}
            return {'object': {'sha': 'b' * 40}}
        with self.assertRaisesRegex(ValueError, 'Remote branch changed'):
            publisher.ensure_pull_request('a' * 40, 'body', request)
        self.assertEqual(set(methods), {'GET'})

    def test_latest_b2_ci_failure_cannot_be_hidden_by_old_success_or_other_commit(self):
        rows = [{'id': number, 'name': publisher.B2_WORKFLOW, 'head_sha': commit,
                 'head_branch': publisher.BRANCH, 'status': 'completed', 'conclusion': conclusion}
                for number, commit, conclusion in [(1, 'a' * 40, 'success'), (2, 'a' * 40, 'failure'), (3, 'b' * 40, 'success')]]
        result = publisher.collect_ci('a' * 40, lambda *args: {'workflow_runs': rows})
        self.assertFalse(result['b2_ci_passed'])
        self.assertEqual(result['b2_latest']['id'], 2)
        self.assertEqual(len(result['workflow_runs']), 2)
        self.assertFalse(publisher.collect_ci('a' * 40, lambda *args: {'workflow_runs': []})['b2_ci_passed'])

    def test_existing_git_login_is_used_only_in_memory_for_fixed_api_host(self):
        example = 'example-credential-value'
        completed = subprocess.CompletedProcess([], 0, ('username=example\npassword=' + example + '\n').encode(), b'')
        seen = []
        class Opener:
            def open(self, request, **kwargs):
                seen.append(request)
                return BytesIO(b'{"ok": true}')
        with patch.dict(os.environ, {}, clear=True), patch.object(publisher.subprocess, 'run', return_value=completed) as run, \
                patch.object(publisher, 'build_opener', return_value=Opener()):
            request = publisher.github_requester()
            self.assertEqual(request('GET', publisher.API_ROOT), {'ok': True})
            self.assertEqual(seen[0].full_url, 'https://api.github.com' + publisher.API_ROOT)
            self.assertEqual(seen[0].get_header('Authorization'), 'Bearer ' + example)
            self.assertNotIn(example, repr(run.call_args))
            with self.assertRaises(ValueError):
                request('GET', '/repos/another/repository')


if __name__ == '__main__':
    unittest.main()
