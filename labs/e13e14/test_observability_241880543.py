"""B2 final-project observability contracts; remote work is explicitly injected."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
import copy
import importlib.util
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'labs/e11e12'))
from observability import ServiceMetrics, log_event


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


with patch.dict(os.environ, {'E14_ROLE': 'mdfixer'}):
    service = module('b2_final_service', 'labs/e13e14/service.py')
collector = module('b2_final_collector', 'scripts/collect_observability.py')


def handler(path, data=None):
    value = service.Handler.__new__(service.Handler)
    value.path = path
    raw = json.dumps(data).encode() if data is not None else b''
    value.headers = {'Content-Length': str(len(raw))}
    value.rfile, value.wfile = BytesIO(raw), BytesIO()
    value.request_version, value.requestline = 'HTTP/1.1', 'POST /v1/run HTTP/1.1'
    value.client_address = ('127.0.0.1', 0)
    return value


def sample(text, name, **labels):
    for line in text.splitlines():
        match = re.fullmatch(r'([a-zA-Z_:][a-zA-Z0-9_:]*)\{([^}]*)\} (.+)', line)
        if match and match[1] == name and dict(re.findall(r'(\w+)="([^"]*)"', match[2])) == labels:
            return float(match[3])
    raise AssertionError(f'Missing sample: {name} {labels}')


class MetricContractsB2(unittest.TestCase):
    def test_histogram_boundaries_counters_and_failures_match_observations(self):
        metrics = ServiceMetrics('mdfixer')
        metrics.observe('repair', 'succeeded', 0.2)
        metrics.observe('repair', 'failed', 2.0)
        text = metrics.render().decode()
        labels = dict(service='mdfixer', stage='repair', result='succeeded')
        self.assertEqual(sample(text, 'devops_tasks_total', **labels), 1)
        self.assertEqual(sample(text, 'devops_stage_duration_seconds_bucket', **labels, le='0.1'), 0)
        self.assertEqual(sample(text, 'devops_stage_duration_seconds_bucket', **labels, le='0.5'), 1)
        self.assertEqual(sample(text, 'devops_stage_duration_seconds_bucket', **labels, le='+Inf'), 1)
        self.assertEqual(sample(text, 'devops_stage_duration_seconds_sum', **labels), 0.2)
        self.assertEqual(sample(text, 'devops_task_failures_total', service='mdfixer', stage='repair', result='failed'), 1)
        self.assertNotIn('job_id=', text)
        self.assertNotIn('trace_id=', text)
        self.assertTrue(text.endswith('\n'))

    def test_concurrent_updates_do_not_lose_counts_or_histogram_samples(self):
        metrics = ServiceMetrics('draft')
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(lambda _: metrics.observe('draft', 'succeeded', 0.2), range(400)))
        text = metrics.render().decode()
        labels = dict(service='draft', stage='draft', result='succeeded')
        self.assertEqual(sample(text, 'devops_tasks_total', **labels), 400)
        self.assertEqual(sample(text, 'devops_stage_duration_seconds_count', **labels), 400)
        self.assertAlmostEqual(sample(text, 'devops_stage_duration_seconds_sum', **labels), 80)
        self.assertEqual(sample(text, 'devops_stage_duration_seconds_bucket', **labels, le='+Inf'), 400)

    def test_invalid_duration_and_unbounded_stage_are_rejected_without_new_series(self):
        metrics = ServiceMetrics('buildchecker')
        before = metrics.render()
        for value in (-1, float('nan'), float('inf')):
            with self.subTest(value=value), self.assertRaises(ValueError):
                metrics.observe('full-check', 'failed', value)
        with self.assertRaises(ValueError):
            metrics.stage({'stage': 'arbitrary-job-stage'})
        self.assertEqual(metrics.render(), before)


class ServiceInstrumentationB2(unittest.TestCase):
    def setUp(self):
        self.metrics = ServiceMetrics('mdfixer')
        self.addCleanup(patch.stopall)
        patch.object(service, 'METRICS', self.metrics).start()

    def test_metrics_route_has_prometheus_content_type_and_does_not_count_scrapes(self):
        request = handler('/metrics')
        request.do_GET()
        headers, body = request.wfile.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(b'text/plain; version=0.0.4', headers)
        self.assertEqual(body, self.metrics.render())
        self.assertEqual(sample(body.decode(), 'devops_tasks_total', service='mdfixer', stage='repair', result='succeeded'), 0)

    def test_success_and_timeout_have_correlated_unified_logs_and_result_metrics(self):
        for failure in (False, True):
            payload = {'job_id': 'job-test', 'trace_id': 'trace-test', 'retry_count': 2}
            request = handler('/v1/run', payload)
            stdout = StringIO()
            with redirect_stdout(stdout), patch.object(service, 'run') as run:
                if failure:
                    run.side_effect = TimeoutError('injected timeout')
                else:
                    run.return_value = {'status': 'SUCCEEDED'}
                request.do_POST()
            records = [json.loads(line) for line in stdout.getvalue().splitlines()]
            self.assertEqual(len(records), 2)
            terminal = records[-1]
            self.assertTrue(collector.REQUIRED.issubset(terminal))
            self.assertEqual(terminal['job_id'], 'job-test')
            self.assertEqual(terminal['trace_id'], 'trace-test')
            self.assertEqual(terminal['stage'], 'repair')
            self.assertEqual(terminal['retry_count'], 2)
            outcome = 'timed_out' if failure else 'succeeded'
            self.assertEqual(terminal['event'], 'stage_' + outcome)
            self.assertEqual(sample(self.metrics.render().decode(), 'devops_tasks_total',
                                    service='mdfixer', stage='repair', result=outcome), 1)
            if failure:
                self.assertEqual(terminal['error_code'], 'TIMEOUT')
                self.assertEqual(terminal['level'], 'ERROR')

    def test_metrics_can_be_read_while_business_execution_holds_its_lock(self):
        def work(_data):
            scrape = handler('/metrics')
            scrape.do_GET()
            self.assertIn(b'HTTP/1.0 200', scrape.wfile.getvalue())
            return {'status': 'SUCCEEDED'}
        with redirect_stdout(StringIO()), patch.object(service, 'run', side_effect=work):
            handler('/v1/run', {'job_id': 'job-live', 'trace_id': 'trace-live'}).do_POST()

    def test_nonobject_json_is_rejected_and_logs_do_not_dump_request_or_exception(self):
        with redirect_stdout(StringIO()) as output:
            request = handler('/v1/run', [])
            request.do_POST()
        self.assertIn(b'HTTP/1.0 422', request.wfile.getvalue())
        self.assertEqual(json.loads(output.getvalue())['error_code'], 'INVALID_REQUEST')
        payload = {'job_id': 'job-x', 'trace_id': 'trace-x', 'private_request_value': 'sensitive-test-value'}
        with redirect_stdout(StringIO()) as output, \
             patch.object(service, 'run', side_effect=ValueError('sensitive-test-value')):
            handler('/v1/run', payload).do_POST()
        self.assertNotIn('sensitive-test-value', output.getvalue())


class EvidenceContractsB2(unittest.TestCase):
    def record(self):
        with redirect_stdout(StringIO()):
            return log_event('mdfixer', 'repair', 'stage_failed', job_id='job-a',
                             trace_id='trace-a', error_code='REPAIR_REJECTED', retry_count=0)

    def test_job_filter_matches_exact_id_through_docker_prefix_and_orders_utc(self):
        record = self.record()
        other = dict(record, job_id='job-a-extra')
        text = 'mdfixer-1 | ' + json.dumps(other) + '\nmdfixer-1 | ' + json.dumps(record)
        self.assertEqual(collector.extract_trace(text, 'job-a', 'trace-a'), [record])

    def test_trace_filter_refuses_mixed_trace_or_incomplete_failure_fields(self):
        record = self.record()
        with self.assertRaises(ValueError):
            collector.extract_trace(json.dumps(record) + '\n' + json.dumps(dict(record, trace_id='trace-other')), 'job-a')
        incomplete = copy.deepcopy(record)
        del incomplete['error_code']
        with self.assertRaises(ValueError):
            collector.extract_trace(json.dumps(incomplete), 'job-a')

    def test_targets_require_four_real_service_names_and_distinguish_down(self):
        targets = {'status': 'success', 'data': {'activeTargets': [
            {'labels': {'job': 'devops-business', 'service': role}, 'health': 'up',
             'scrapeUrl': f'http://{role}:8080/metrics'} for role in collector.ROLES]}}
        self.assertTrue(collector.verify_targets(targets))
        targets['data']['activeTargets'][0]['health'] = 'down'
        self.assertFalse(collector.verify_targets(targets))
        targets['data']['activeTargets'][0]['scrapeUrl'] = 'http://localhost:18081/metrics'
        with self.assertRaises(ValueError):
            collector.verify_targets(targets)

    def test_dashboard_has_all_three_required_panels_and_provisioned_datasource(self):
        dashboard = json.loads((ROOT / 'monitoring/grafana/dashboards/b16-observability.json').read_text(encoding='utf-8'))
        self.assertEqual(len(dashboard['panels']), 3)
        expressions = [p['targets'][0]['expr'] for p in dashboard['panels']]
        self.assertIn('up{job="devops-business"}', expressions)
        self.assertTrue(any('devops_tasks_total' in e for e in expressions))
        self.assertTrue(any('devops_stage_duration_seconds_bucket' in e for e in expressions))
        self.assertTrue(all(p['datasource']['uid'] == 'devops-prometheus' for p in dashboard['panels']))


if __name__ == '__main__':
    unittest.main()
