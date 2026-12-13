"""Consumer regression tests. Prometheus/log fixtures here are synthetic, not cloud evidence."""
from contextlib import redirect_stdout
import copy
from datetime import datetime, timezone
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'labs/e11e12')]
import collect_observability as collector
from observability import RESULTS, STAGES, ServiceMetrics
from observability_evidence import collection_window, verify_metrics, verify_range, verify_trace_chain

WINDOW = collection_window('2026-11-30T01:00:00Z', '2026-11-30T01:10:00Z')


def records():
    rows = []
    for role, stages in STAGES.items():
        for stage in stages:
            for event in ('stage_started', 'stage_succeeded'):
                rows.append({'timestamp': '2026-11-30T01:05:00Z', 'service': role,
                             'level': 'INFO', 'job_id': 'job-fixture', 'trace_id': 'trace-fixture',
                             'stage': stage, 'event': event, 'duration_ms': 0.2})
    return rows


def matrix(kind):
    series = []
    for role, stages in STAGES.items():
        if kind == 'up':
            labels = [{'__name__': 'up', 'service': role, 'job': 'devops-business', 'instance': role + ':8080'}]
        elif kind == 'stage-p95':
            labels = [{'service': role, 'stage': stage} for stage in stages]
        else:
            labels = [{'service': role, 'result': result} for result in RESULTS
                      if kind != 'failures' or result != 'succeeded']
        for metric in labels:
            series.append({'metric': metric,
                           'values': [[WINDOW['start_epoch'], '1'], [WINDOW['end_epoch'], '1']]})
    return {'status': 'success', 'data': {'resultType': 'matrix', 'result': series}}


class MonitoringEvidenceB2(unittest.TestCase):
    def test_raw_metrics_from_each_real_producer_pass_the_consumer(self):
        for role, stages in STAGES.items():
            metrics = ServiceMetrics(role)
            for stage in stages:
                metrics.observe(stage, 'succeeded', 0.2)
                metrics.observe(stage, 'failed', 2)
            result = verify_metrics(metrics.render().decode(), role)
            self.assertEqual(result['stage_calls'], 2 * len(stages))
            self.assertEqual(result['failures'], len(stages))

    def test_endpoint_serving_another_roles_metrics_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'service'):
            verify_metrics(ServiceMetrics('draft').render().decode(), 'mdfixer')

    def test_histogram_bucket_that_exceeds_count_is_rejected(self):
        raw = ServiceMetrics('draft').render().decode().replace('le="0.1"} 0', 'le="0.1"} 2', 1)
        with self.assertRaisesRegex(ValueError, 'buckets'):
            verify_metrics(raw, 'draft')

    def test_failure_counter_disagreement_is_rejected(self):
        raw = ServiceMetrics('draft').render().decode().replace(
            'devops_task_failures_total{service="draft",stage="draft",result="failed"} 0',
            'devops_task_failures_total{service="draft",stage="draft",result="failed"} 1')
        with self.assertRaisesRegex(ValueError, 'Failure counter'):
            verify_metrics(raw, 'draft')

    def test_missing_series_and_job_labels_are_rejected(self):
        raw = ServiceMetrics('draft').render().decode()
        for value in (raw.replace('devops_service_info{service="draft"} 1\n', ''),
                      raw.replace('stage="draft"', 'stage="draft",job_id="job-fixture"', 1)):
            with self.subTest(value=value[:30]), self.assertRaises(ValueError):
                verify_metrics(value, 'draft')

    def test_nonfinite_and_fractional_counts_are_rejected(self):
        raw = ServiceMetrics('draft').render().decode()
        for value in ('NaN', '0.5'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                verify_metrics(raw.replace('devops_service_info{service="draft"} 1',
                                           'devops_service_info{service="draft"} ' + value), 'draft')

    def test_windows_require_timezone_both_endpoints_and_bounded_resolution(self):
        for start, end, step in [('2026-11-30T01:00:00', '2026-11-30T01:10:00Z', 5),
                                 ('2026-11-30T01:00:00Z', None, 5),
                                 ('2026-11-30T01:00:00Z', '2026-11-30T01:00:00Z', 5),
                                 ('2026-11-30T00:00:00Z', '2026-12-01T00:00:00Z', 1)]:
            with self.subTest(start=start, end=end, step=step), self.assertRaises(ValueError):
                collection_window(start, end, step)
        default = collection_window(now=datetime(2026, 11, 30, tzinfo=timezone.utc))
        self.assertEqual(default['end_epoch'] - default['start_epoch'], 1800)

    def test_prometheus_millisecond_resolution_matches_microsecond_collection_time(self):
        window = collection_window(now=datetime(2026, 12, 1, 8, 19, 10, 274644, tzinfo=timezone.utc))
        self.assertEqual(window['end'], '2026-12-01T08:19:10.274000+00:00')
        response = matrix('up')
        for row in response['data']['result']:
            row['values'] = [[round(window['start_epoch'], 3), '1'], [round(window['end_epoch'], 3), '1']]
        self.assertTrue(verify_range(response, 'up', window)['complete_series'])

    def test_range_queries_preserve_down_samples_and_idle_duration_nan(self):
        up = matrix('up')
        up['data']['result'][0]['values'][0][1] = '0'
        self.assertEqual(sum(verify_range(up, 'up', WINDOW)['down_samples_by_service'].values()), 1)
        duration = matrix('stage-p95')
        duration['data']['result'][0]['values'][0][1] = 'NaN'
        self.assertEqual(verify_range(duration, 'stage-p95', WINDOW)['nan_samples'], 1)
        for kind in ('task-results', 'failures'):
            self.assertTrue(verify_range(matrix(kind), kind, WINDOW)['complete_series'])

    def test_missing_role_cannot_pass_full_range_acceptance(self):
        data = matrix('up')
        data['data']['result'].pop()
        with self.assertRaisesRegex(ValueError, 'lacks'):
            verify_range(data, 'up', WINDOW)
        self.assertFalse(verify_range(data, 'up', WINDOW, require_all=False)['complete_series'])

    def test_range_rejects_wrong_target_outside_window_and_invalid_up_values(self):
        for case in ('target', 'time', 'value', 'duplicate'):
            data = matrix('up')
            if case == 'target':
                data['data']['result'][0]['metric']['instance'] = 'localhost:18083'
            elif case == 'time':
                data['data']['result'][0]['values'][0][0] = WINDOW['start_epoch'] - 1
            elif case == 'duplicate':
                data['data']['result'].append(copy.deepcopy(data['data']['result'][0]))
            else:
                data['data']['result'][0]['values'][0][1] = 'NaN'
            with self.subTest(case=case), self.assertRaises(ValueError):
                verify_range(data, 'up', WINDOW)

    def test_complete_job_needs_all_five_start_and_terminal_pairs(self):
        self.assertTrue(verify_trace_chain(records(), WINDOW)['complete_successful_chain'])
        for case in ('start-only', 'missing-recheck', 'failed', 'terminal-only'):
            rows = records()
            if case == 'start-only':
                rows = [r for r in rows if r['event'] == 'stage_started']
            elif case == 'missing-recheck':
                rows = [r for r in rows if r['stage'] != 'recheck']
            elif case == 'failed':
                rows[-1]['event'] = 'stage_failed'
            else:
                rows = rows[1:]
            with self.subTest(case=case), self.assertRaises(ValueError):
                verify_trace_chain(rows, WINDOW)

    def test_trace_outside_metric_window_is_rejected_and_partial_fault_chain_is_marked(self):
        rows = records()
        rows[0]['timestamp'] = '2026-11-30T00:59:59Z'
        with self.assertRaisesRegex(ValueError, 'outside'):
            verify_trace_chain(rows, WINDOW)
        partial = verify_trace_chain(records()[:2], WINDOW, require_full=False)
        self.assertFalse(partial['complete_successful_chain'])
        self.assertEqual(len(partial['missing_stages']), 4)


class CollectorModeB2(unittest.TestCase):
    def test_collector_accepts_full_fixture_but_fault_mode_never_claims_acceptance(self):
        """Exercise the CLI with injected HTTP/subprocess responses, with no sockets or Docker."""
        (ROOT / 'work').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='b2-window-test-', dir=ROOT / 'work') as folder:
            folder = Path(folder)
            logs = folder / 'services.log'
            logs.write_text(''.join(json.dumps(r) + '\n' for r in records()), encoding='utf-8')

            def response(request, **_kwargs):
                url = urlsplit(request.full_url)
                if url.path == '/metrics':
                    role = next(role for role, port in collector.PORTS.items() if port == url.port)
                    metrics = ServiceMetrics(role)
                    for stage in STAGES[role]:
                        metrics.observe(stage, 'succeeded', 0.2)
                    raw = metrics.render()
                else:
                    if url.path == '/api/v1/targets':
                        data = {'status': 'success', 'data': {'activeTargets': [
                            {'labels': {'job': 'devops-business', 'service': role}, 'health': 'up',
                             'scrapeUrl': f'http://{role}:8080/metrics'} for role in STAGES]}}
                    elif url.path == '/api/v1/query_range':
                        query = parse_qs(url.query)['query'][0]
                        kind = ('up' if query.startswith('up{') else 'stage-p95' if 'histogram_quantile' in query
                                else 'failures' if 'devops_task_failures_total' in query else 'task-results')
                        data = matrix(kind)
                    elif url.path == '/api/dashboards/uid/b16-observability':
                        data = {'dashboard': json.loads((ROOT / 'monitoring/grafana/dashboards/b16-observability.json').read_text())}
                    elif url.path == '/api/datasources/uid/devops-prometheus':
                        data = {'url': 'http://prometheus:9090'}
                    else:
                        data = {'status': 'success'}
                    raw = json.dumps(data).encode()
                result = BytesIO(raw)
                result.headers = {'Content-Type': 'application/json'}
                return result

            def command(argv, **_kwargs):
                stdout = b'0' * 40 if argv[0] == 'git' else b'[]'
                return subprocess.CompletedProcess(argv, 0, stdout, b'')

            for fault in (False, True):
                destination = folder / ('fault' if fault else 'normal')
                argv = ['collect_observability.py', '--job', 'job-fixture', '--trace', 'trace-fixture',
                        '--logs-file', str(logs), '--out', str(destination),
                        '--window-start', WINDOW['start'], '--window-end', WINDOW['end']]
                if fault:
                    argv.append('--allow-down')
                with self.subTest(fault=fault), patch.object(sys, 'argv', argv), \
                     patch.object(collector, 'urlopen', side_effect=response), \
                     patch.object(collector.subprocess, 'run', side_effect=command), \
                     patch.dict(os.environ, {'GRAFANA_ADMIN_PASSWORD': '${TEST_ONLY}'}), redirect_stdout(StringIO()):
                    self.assertEqual(collector.main(), 0)
                summary = json.loads((destination / 'summary.json').read_text())
                self.assertEqual(summary['acceptance_passed'], not fault)
                self.assertEqual(summary['status'], 'COLLECTED' if fault else 'SUCCEEDED')
                self.assertEqual(len(summary['range_queries']), 4)
                self.assertTrue((destination / 'range-up.raw').is_file())


if __name__ == '__main__':
    unittest.main()
