"""Compatibility checks using B1's exact collected handler and mocked backends."""
from contextlib import contextmanager, redirect_stdout
from io import BytesIO, StringIO
import importlib.util
import json
import os
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'labs/e11e12'), str(ROOT / 'scripts')]
import b2_service
from observability_evidence import verify_metrics


@contextmanager
def original_service(role):
    fake = {}
    for name, functions in {'lab': ('scan', 'patch', 'validate'),
                            'project_profile': ('load_profile',),
                            'draft.autobuild': ('auto_build',),
                            'buildchecker.fullcheck': ('full_check',)}.items():
        module = types.ModuleType(name)
        for function in functions:
            setattr(module, function, lambda *args, **kwargs: None)
        fake[name] = module
    with patch.dict(sys.modules, fake), patch.dict(os.environ, {'E14_ROLE': role}), patch.object(sys, 'path', list(sys.path)):
        source = ROOT / 'labs/e13e14/fixtures/b1_legacy_service_74743.py'
        spec = importlib.util.spec_from_file_location('b2_test_existing_' + role, source)
        original = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(original)
        yield original


def request(handler_class, path, payload=None):
    handler = handler_class.__new__(handler_class)
    raw = json.dumps(payload).encode() if payload is not None else b''
    handler.path = path
    handler.headers = {'Content-Length': str(len(raw))}
    handler.rfile, handler.wfile = BytesIO(raw), BytesIO()
    handler.request_version = 'HTTP/1.1'
    handler.requestline = ('POST' if payload is not None else 'GET') + ' ' + path + ' HTTP/1.1'
    handler.client_address = ('127.0.0.1', 0)
    if payload is not None:
        handler.do_POST()
    else:
        handler.do_GET()
    head, body = handler.wfile.getvalue().split(b'\r\n\r\n', 1)
    return head, body


class B2ExistingEntry(unittest.TestCase):
    def test_existing_health_and_legacy_metrics_remain_available(self):
        with original_service('draft') as original:
            handler = b2_service.make_handler(original)
            head, body = request(handler, '/health')
            self.assertIn(b'200', head)
            self.assertEqual(json.loads(body), {'status': 'ok', 'role': 'draft'})
            head, body = request(handler, '/metrics')
            self.assertIn(b'text/plain; version=0.0.4', head)
            self.assertIn(b'lab_jobs_total', body)
            self.assertEqual(verify_metrics(body.decode(), 'draft')['stage_calls'], 0)

    def test_b1_final_full_path_is_recheck_and_original_business_payload_is_preserved(self):
        with original_service('buildchecker') as original:
            calls = []
            original.run = lambda data: calls.append(data.copy()) or {'status': 'SUCCEEDED', 'existing': True}
            handler = b2_service.make_handler(original)
            data = {'out': '/course/work/existing/final-full', 'job_id': 'job-fixture', 'trace_id': 'trace-fixture'}
            log = StringIO()
            with redirect_stdout(log):
                head, body = request(handler, '/v1/run', data)
            self.assertIn(b'200', head)
            self.assertTrue(json.loads(body)['existing'])
            self.assertEqual(calls, [data])
            rows = [json.loads(line) for line in log.getvalue().splitlines()]
            self.assertEqual([row['event'] for row in rows], ['stage_started', 'stage_succeeded'])
            self.assertTrue(all(row['stage'] == 'recheck' and row['job_id'] == 'job-fixture' for row in rows))
            self.assertEqual(original.METRICS.totals, {'SUCCEEDED': 1})

    def test_explicit_stage_overrides_the_legacy_folder_inference(self):
        with original_service('buildchecker') as original:
            original.run = lambda data: {'status': 'SUCCEEDED'}
            handler = b2_service.make_handler(original)
            with redirect_stdout(StringIO()):
                request(handler, '/v1/run', {'stage': 'full-check', 'out': '/course/work/example/final-full'})
            raw = request(handler, '/metrics')[1].decode()
            self.assertIn('stage="full-check",result="succeeded"} 1', raw)
            self.assertIn('stage="recheck",result="succeeded"} 0', raw)

    def test_rejection_has_identifiable_error_and_retry_fields_without_raw_traceback(self):
        with original_service('mdfixer') as original:
            def reject(data):
                raise ValueError('Report identity mismatch')
            original.run = reject
            handler = b2_service.make_handler(original)
            log = StringIO()
            with redirect_stdout(log):
                head, body = request(handler, '/v1/run', {'job_id': 'job-fixture', 'trace_id': 'trace-fixture'})
            self.assertIn(b'422', head)
            self.assertEqual(json.loads(body)['error_code'], 'REPORT_IDENTITY_MISMATCH')
            rows = [json.loads(line) for line in log.getvalue().splitlines()]
            self.assertEqual(rows[-1]['event'], 'stage_failed')
            self.assertEqual(rows[-1]['retry_count'], 0)
            self.assertEqual(rows[-1]['error_code'], 'REPORT_IDENTITY_MISMATCH')
            self.assertEqual(original.METRICS.totals, {'FAILED': 1})
            self.assertEqual(verify_metrics(request(handler, '/metrics')[1].decode(), 'mdfixer')['failures'], 1)

    def test_long_business_call_does_not_block_metrics_handler(self):
        with original_service('draft') as original:
            entered, release = threading.Event(), threading.Event()
            def business(data):
                entered.set()
                if not release.wait(3):
                    raise TimeoutError('fixture timeout')
                return {'status': 'SUCCEEDED'}
            original.run = business
            handler = b2_service.make_handler(original)
            thread = threading.Thread(target=lambda: request(handler, '/v1/run', {'job_id': 'job-fixture'}))
            with redirect_stdout(StringIO()):
                thread.start()
                try:
                    self.assertTrue(entered.wait(1))
                    self.assertIn(b'200', request(handler, '/metrics')[0])
                finally:
                    release.set()
                    thread.join(3)
            self.assertFalse(thread.is_alive())

    def test_nonobject_input_is_rejected_before_business_execution(self):
        with original_service('draft') as original:
            def unexpected(data):
                self.fail('Invalid input must not call the business implementation')
            original.run = unexpected
            with redirect_stdout(StringIO()):
                head, body = request(b2_service.make_handler(original), '/v1/run', ['invalid fixture'])
            self.assertIn(b'422', head)
            self.assertEqual(json.loads(body)['status'], 'FAILED')


if __name__ == '__main__':
    unittest.main()
