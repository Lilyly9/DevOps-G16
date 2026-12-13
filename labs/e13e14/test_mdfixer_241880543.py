"""B2 HTTP-handler admission and injected remote recheck failures.

Remote calls and Git snapshot transport are injected in rollback contracts.
These contracts do not claim a live HTTP/Docker/four-container acceptance run.
"""
import copy
import hashlib
import importlib.util
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'labs/e11e12'), str(ROOT / 'labs/e8e10')]
import pipeline
from lab import fixture, run


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'labs/e13e14' / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


with patch.dict(os.environ, {'E14_ROLE': 'mdfixer'}):
    service = module('b2_mdfixer_service', 'service.py')
orchestrate = module('b2_mdfixer_orchestrate', 'orchestrate.py')


class ReportAdmissionB2(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / 'work/project'
        fixture(self.project)
        self.commit = run(['git', 'rev-parse', 'HEAD'], self.project).strip()
        self.before = (self.project / 'Makefile').read_bytes()
        self.envelope = {
            'schema_version': 'e11e12-1', 'kind': 'incremental-check',
            'status': 'SUCCEEDED', 'commit': self.commit,
            'job_id': 'job-b2', 'trace_id': 'trace-b2',
            'data': {'commit': self.commit, 'findings': [
                {'type': 'MISSING', 'target': 'main.o', 'dependency': 'config.h'},
            ]},
        }
        self.addCleanup(patch.stopall)
        patch.object(service, 'ROOT', self.root).start()

    def request(self, envelope, expected_hash=None):
        report = self.root / 'work/report.json'
        pipeline.save(report, envelope)
        return {
            'project': str(self.project), 'out': str(self.root / 'work/rejected'),
            'report': str(report),
            'report_sha256': expected_hash or hashlib.sha256(report.read_bytes()).hexdigest(),
            'target_commit': self.commit, 'job_id': 'job-b2', 'trace_id': 'trace-b2',
        }

    def unchanged(self):
        self.assertEqual((self.project / 'Makefile').read_bytes(), self.before)
        self.assertEqual(run(['git', 'rev-parse', 'HEAD'], self.project).strip(), self.commit)
        self.assertEqual(run(['git', 'status', '--porcelain'], self.project), '')
        self.assertFalse((self.root / 'work/rejected').exists())

    def test_outer_and_inner_stale_reports_are_rejected_before_output_creation(self):
        for location in ('outer', 'inner'):
            envelope = copy.deepcopy(self.envelope)
            (envelope if location == 'outer' else envelope['data'])['commit'] = '0' * 40
            with self.subTest(location=location), self.assertRaises(pipeline.Failure) as error:
                service.run(self.request(envelope))
            self.assertEqual(error.exception.code, 'STALE_REPORT')
            self.unchanged()

    def test_wrong_job_and_trace_cannot_consume_other_task_reports(self):
        for field in ('job_id', 'trace_id'):
            envelope = copy.deepcopy(self.envelope)
            envelope[field] = 'other-task'
            with self.subTest(field=field), self.assertRaises(pipeline.Failure) as error:
                service.run(self.request(envelope))
            self.assertEqual(error.exception.code, 'REPORT_IDENTITY_MISMATCH')
            self.unchanged()

    def test_tampered_report_is_rejected_with_transfer_error(self):
        request = self.request(self.envelope)
        Path(request['report']).write_bytes(Path(request['report']).read_bytes() + b' ')
        with self.assertRaises(pipeline.Failure) as error:
            service.run(request)
        self.assertEqual(error.exception.code, 'ARTIFACT_HASH_MISMATCH')
        self.unchanged()

    def test_invalid_envelope_and_data_are_schema_errors(self):
        for envelope in ([], dict(self.envelope, data=[])):
            with self.subTest(envelope=envelope), self.assertRaises(pipeline.Failure) as error:
                service.run(self.request(envelope))
            self.assertEqual(error.exception.code, 'SCHEMA_MISMATCH')
            self.unchanged()

    def test_http_handler_preserves_mdfixer_error_code_and_task_identity(self):
        envelope = copy.deepcopy(self.envelope)
        envelope['data']['commit'] = '0' * 40
        payload = self.request(envelope)
        # Exercise the real HTTP handler without requiring a host loopback socket.
        raw = json.dumps(payload).encode()
        handler = service.Handler.__new__(service.Handler)
        handler.path = '/v1/run'
        handler.headers = {'Content-Length': str(len(raw))}
        handler.rfile, handler.wfile = BytesIO(raw), BytesIO()
        handler.request_version = 'HTTP/1.1'
        handler.requestline = 'POST /v1/run HTTP/1.1'
        handler.client_address = ('127.0.0.1', 0)
        handler.do_POST()
        headers, raw_body = handler.wfile.getvalue().split(b'\r\n\r\n', 1)
        self.assertTrue(headers.startswith(b'HTTP/1.0 422'))
        body = json.loads(raw_body)
        self.assertEqual(body['error_code'], 'STALE_REPORT')
        self.assertEqual(body['role'], 'mdfixer')
        self.unchanged()


class FourServiceRollbackB2(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.repo = self.root / 'data/repo'
        fixture(self.repo)
        self.commit = run(['git', 'rev-parse', 'HEAD'], self.repo).strip()
        self.candidate = self.root / 'data/candidate.Dockerfile'
        self.candidate.write_text('FROM scratch\n', encoding='utf-8')
        self.request = {'repo': '/course/data/repo', 'candidate': '/course/data/candidate.Dockerfile',
                        'base': self.commit, 'target': self.commit}
        self.out = self.root / 'work/run'
        self.addCleanup(patch.stopall)
        patch.object(orchestrate, 'ROOT', self.root).start()
        # Snapshot transport is independent of the repair transaction. Keep real
        # isolated Git working copies without requiring Git's transport helpers.
        def snapshot(repo, revision, target, *_args):
            shutil.copytree(repo, target)
            return revision, target
        patch.object(orchestrate, 'snapshot', side_effect=snapshot).start()

    def execute(self, failure):
        def remote(role, payload, evidence):
            project = orchestrate.host_path(payload['project'])
            if role == 'draft':
                self.before = (project / 'Makefile').read_bytes()
            elif role == 'echecker':
                return {'report': '/course/work/report.json', 'sha256': 'a' * 64}
            elif role == 'mdfixer':
                (project / 'Makefile').write_bytes(self.before + b'# candidate\n')
                candidate = self.out / 'repair-work/candidate.patch'
                candidate.parent.mkdir(parents=True)
                candidate.write_bytes(b'candidate patch for injected contract\n')
                if failure == 'repair-error':
                    raise pipeline.Failure('REPAIR_REJECTED', 'injected remote validation failure')
            elif payload['out'].endswith('/final-full'):
                if failure == 'missing-file':
                    (project / 'Makefile').unlink()
                    raise OSError('injected remote loss of Makefile')
                if failure == 'timeout':
                    raise TimeoutError('injected remote recheck timeout')
                if failure == 'missing':
                    return {'result': {'findings': [
                        {'type': 'MISSING', 'target': 'main.o', 'dependency': 'config.h'},
                    ]}}
                return {'result': {'findings': [
                    {'type': 'REDUNDANT', 'target': 'main.o', 'dependency': 'unused.h'},
                ]}}
            return {'status': 'SUCCEEDED'}

        with patch.object(orchestrate, 'call', side_effect=remote):
            return orchestrate.execute(self.request, self.out)

    def assert_rollback(self, result, phase):
        self.assertEqual(result['status'], 'FAILED')
        project = self.out / 'target-project'
        self.assertEqual((project / 'Makefile').read_bytes(), self.before)
        self.assertEqual(run(['git', 'rev-parse', 'HEAD'], project).strip(), self.commit)
        self.assertEqual(run(['git', 'status', '--porcelain'], project), '')
        record = json.loads((self.out / 'rollback.json').read_text(encoding='utf-8'))
        self.assertTrue(record['rollback'])
        self.assertEqual(record['phase'], phase)
        self.assertEqual(record['commit'], self.commit)
        self.assertEqual(record['job_id'], result['job_id'])
        self.assertEqual(record['trace_id'], result['trace_id'])
        self.assertEqual(record['source_sha256_before'], record['source_sha256_after'])
        ref = next(x for x in result['artifacts'] if x['uri'] == 'rollback.json')
        self.assertEqual(ref['sha256'], orchestrate.digest(self.out / 'rollback.json'))
        self.assertNotIn('recheck', [x['name'] for x in result['stages']])

    def test_remaining_missing_dependency_restores_remote_candidate(self):
        result = self.execute('missing')
        self.assertEqual(result['error_code'], 'RECHECK_FAILED')
        self.assert_rollback(result, 'recheck')

    def test_remote_recheck_timeout_restores_remote_candidate(self):
        self.assert_rollback(self.execute('timeout'), 'recheck')

    def test_missing_makefile_during_recheck_is_recreated(self):
        result = self.execute('missing-file')
        self.assert_rollback(result, 'recheck')
        record = json.loads((self.out / 'rollback.json').read_text(encoding='utf-8'))
        self.assertIsNone(record['candidate_makefile_sha256'])

    def test_remote_repair_failure_restores_before_recheck(self):
        result = self.execute('repair-error')
        self.assertEqual(result['error_code'], 'REPAIR_REJECTED')
        self.assert_rollback(result, 'repair')

    def test_success_keeps_patch_and_five_stage_artifacts(self):
        result = self.execute(None)
        self.assertEqual(result['status'], 'SUCCEEDED')
        self.assertEqual([x['name'] for x in result['stages']],
                         ['draft', 'full-check', 'incremental-check', 'repair', 'recheck'])
        self.assertEqual((self.out / 'target-project/Makefile').read_bytes(), self.before + b'# candidate\n')
        self.assertFalse((self.out / 'rollback.json').exists())

    def test_fresh_attempt_after_failure_keeps_previous_evidence_and_new_identity(self):
        failed = self.execute('timeout')
        self.assert_rollback(failed, 'recheck')
        failed_out = self.out
        previous = (failed_out / 'result.json').read_bytes()
        rollback = (failed_out / 'rollback.json').read_bytes()
        self.out = self.root / 'work/recovered'
        recovered = self.execute(None)
        self.assertEqual(recovered['status'], 'SUCCEEDED')
        self.assertNotEqual(recovered['job_id'], failed['job_id'])
        self.assertNotEqual(recovered['trace_id'], failed['trace_id'])
        self.assertEqual((failed_out / 'result.json').read_bytes(), previous)
        self.assertEqual((failed_out / 'rollback.json').read_bytes(), rollback)

    def test_remote_http_rejection_keeps_structured_error_and_response_evidence(self):
        for code in ('STALE_REPORT', 'ARTIFACT_HASH_MISMATCH'):
            response = json.dumps({'status': 'FAILED', 'error_code': code}).encode()
            evidence = self.root / 'work' / (code + '.json')
            error = HTTPError('http://127.0.0.1/v1/run', 422, 'Rejected', {}, BytesIO(response))
            with self.subTest(code=code), \
                 patch.object(orchestrate.urllib.request, 'urlopen', side_effect=error), \
                 self.assertRaises(pipeline.Failure) as rejected:
                orchestrate.call('mdfixer', {}, evidence)
            self.assertEqual(rejected.exception.code, code)
            record = json.loads(evidence.read_text(encoding='utf-8'))
            self.assertEqual(record['http'], 422)
            self.assertEqual(json.loads(record['error'])['error_code'], code)


if __name__ == '__main__':
    unittest.main()
