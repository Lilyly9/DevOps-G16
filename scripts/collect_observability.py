"""Collect B2 monitoring originals and one exact job's structured log chain.

Full mode reads the running Compose stack, Prometheus and Grafana. Trace-only
mode validates existing logs and never claims monitoring/deployment acceptance.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode, urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'labs/e11e12'))
sys.path.insert(0, str(ROOT / 'scripts'))
from observability import STAGES
from observability_evidence import collection_window, verify_metrics, verify_range, verify_trace_chain

ROLES = ('buildchecker', 'echecker', 'draft', 'mdfixer')
PORTS = dict(zip(ROLES, (18081, 18082, 18083, 18084)))
REQUIRED = {'timestamp', 'service', 'level', 'job_id', 'trace_id', 'stage', 'event', 'duration_ms'}


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def extract_trace(text, job_id, trace_id=None):
    """Parse JSON after Docker's prefix; match job_id exactly, not as a substring."""
    records = []
    for line in text.splitlines():
        start = line.find('{')
        if start < 0:
            continue
        try:
            record, _end = json.JSONDecoder().raw_decode(line[start:])
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get('job_id') != job_id:
            continue
        if not REQUIRED.issubset(record):
            raise ValueError('Job log is missing required unified fields')
        if record['service'] not in STAGES or record['stage'] not in STAGES[record['service']]:
            raise ValueError('Unknown service/stage in job log')
        timestamp = datetime.fromisoformat(record['timestamp'].replace('Z', '+00:00'))
        if timestamp.tzinfo is None:
            raise ValueError('Job log timestamp must contain a timezone')
        duration = record['duration_ms']
        if type(duration) not in (float, int) or not math.isfinite(duration) or duration < 0:
            raise ValueError('Invalid duration_ms in job log')
        if record['event'] in ('stage_failed', 'stage_timed_out'):
            if not record.get('error_code') or type(record.get('retry_count')) is not int or record['retry_count'] < 0:
                raise ValueError('Failure log needs error_code and non-negative retry_count')
        records.append(record)
    if not records:
        raise ValueError('No structured records found for the exact job_id')
    traces = {r['trace_id'] for r in records}
    if len(traces) != 1 or not next(iter(traces)) or (trace_id and traces != {trace_id}):
        raise ValueError('Job logs have missing, mixed or unexpected trace_id')
    return sorted(records, key=lambda r: datetime.fromisoformat(r['timestamp'].replace('Z', '+00:00')))


def verify_targets(data):
    if data.get('status') != 'success':
        raise ValueError('Prometheus targets API did not succeed')
    targets = [t for t in data['data']['activeTargets'] if t.get('labels', {}).get('job') == 'devops-business']
    services = [t.get('labels', {}).get('service') for t in targets]
    if sorted(services) != sorted(ROLES):
        raise ValueError('Expected exactly the four business scrape targets')
    for target in targets:
        service = target['labels']['service']
        url = urlsplit(target['scrapeUrl'])
        if (url.hostname, url.port, url.path) != (service, 8080, '/metrics'):
            raise ValueError('Scrape target does not use the Compose service name and port')
    return all(t['health'] == 'up' for t in targets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--job', required=True)
    parser.add_argument('--trace')
    parser.add_argument('--project', default='b16')
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--since', default='1h')
    parser.add_argument('--window-start', help='Range start as an ISO timestamp including timezone; requires --window-end')
    parser.add_argument('--window-end', help='Range end as an ISO timestamp including timezone; default window is the last 30m')
    parser.add_argument('--range-step', type=int, default=5, help='Range query sampling interval in seconds')
    parser.add_argument('--prometheus-url', default='http://127.0.0.1:19090')
    parser.add_argument('--grafana-url', default='http://127.0.0.1:13000')
    parser.add_argument('--service-base-url', default='http://127.0.0.1')
    parser.add_argument('--logs-file', type=Path)
    parser.add_argument('--trace-only', action='store_true')
    parser.add_argument('--allow-down', action='store_true', help='Capture a fault window without claiming all targets UP')
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT) or out in (ROOT, ROOT / 'work'):
        parser.error('Use a fresh output directory inside this repository')
    if args.trace_only and not args.logs_file:
        parser.error('--trace-only requires --logs-file')
    try:
        window = (collection_window(args.window_start, args.window_end, args.range_step)
                  if not args.trace_only or args.window_start or args.window_end else None)
    except ValueError as exc:
        parser.error(str(exc))
    out.mkdir(parents=True)
    summary = {'started_at': datetime.now(timezone.utc).isoformat(),
               'job_id': args.job, 'trace_id': args.trace, 'checks': {}, 'errors': [],
               'scope': 'existing logs only' if args.trace_only else 'live monitoring evidence',
               'acceptance_passed': False}
    if window:
        summary['metric_window'] = window

    def step(label, operation, expected_unavailable=False):
        try:
            value = operation()
            summary['checks'][label] = True
            return value
        except Exception as exc:
            summary['checks'][label] = False
            item = {'step': label, 'type': type(exc).__name__, 'message': str(exc)}
            if expected_unavailable:
                summary.setdefault('expected_unavailable', []).append(item)
            else:
                summary['errors'].append(item)
            return None

    def command(label, argv):
        try:
            result = subprocess.run(argv, cwd=ROOT, capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as exc:
            save(out / (label + '.json'), {'argv': argv, 'exit_code': None,
                                          'error_type': type(exc).__name__, 'error': str(exc)})
            raise
        (out / (label + '.stdout.log')).write_bytes(result.stdout)
        (out / (label + '.stderr.log')).write_bytes(result.stderr)
        save(out / (label + '.json'), {'argv': argv, 'exit_code': result.returncode})
        if result.returncode:
            raise ValueError(f'{label} exited {result.returncode}; inspect captured logs')
        return result.stdout

    def fetch(label, url, authorization=None):
        headers = {'Authorization': authorization} if authorization else {}
        try:
            with urlopen(Request(url, headers=headers), timeout=10) as response:
                raw = response.read()
                content_type = response.headers.get('Content-Type')
        except HTTPError as exc:
            raw = exc.read()
            (out / (label + '.raw')).write_bytes(raw)
            save(out / (label + '.json'), {'url': url, 'status': exc.code,
                                          'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})
            raise
        except OSError as exc:
            save(out / (label + '.json'), {'url': url, 'status': None,
                                          'error_type': type(exc).__name__, 'error': str(exc)})
            raise
        (out / (label + '.raw')).write_bytes(raw)
        save(out / (label + '.json'), {'url': url, 'status': 200, 'content_type': content_type,
                                      'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})
        return raw

    try:
        source = step('source_identity', lambda: command('source-commit', ['git', 'rev-parse', 'HEAD']))
        if source:
            summary['source_commit'] = source.decode('ascii').strip()
        if not args.trace_only:
            compose = ['docker', 'compose', '--project-name', args.project]
            if args.env_file:
                compose += ['--env-file', str(args.env_file.resolve())]
            compose += ['-f', 'labs/e13e14/compose.yaml', '-f', 'monitoring/compose.observability.yaml']
            step('compose_config', lambda: command('compose-config', compose + ['config', '--quiet']))
            step('compose_ps', lambda: command('compose-ps', compose + ['ps', '--format', 'json']))
            if not args.logs_file:
                logs = step('compose_logs', lambda: command('compose-logs', compose +
                            ['logs', '--no-color', '--timestamps', '--since', args.since, *ROLES]))
                if logs is not None:
                    (out / 'services.log').write_bytes(logs)
            targets = step('prometheus_targets', lambda: json.loads(fetch('prometheus-targets',
                           args.prometheus_url.rstrip('/') + '/api/v1/targets')))
            down_services = set()
            if targets:
                healthy = step('target_identity', lambda: verify_targets(targets))
                summary['targets_all_up'] = healthy is True
                if summary['checks'].get('target_identity'):
                    down_services = {t['labels']['service'] for t in targets['data']['activeTargets']
                                     if t.get('labels', {}).get('job') == 'devops-business' and t['health'] != 'up'}
                if not healthy and not args.allow_down:
                    summary['errors'].append({'step': 'targets_up', 'message': 'Business targets are not all UP'})
            for role, port in PORTS.items():
                raw = step('metrics_http_' + role,
                           lambda role=role, port=port: fetch('metrics-' + role,
                               f'{args.service_base_url.rstrip(":/")}:{port}/metrics'),
                           expected_unavailable=args.allow_down and role in down_services)
                if raw is not None:
                    verified = step('metrics_' + role, lambda: verify_metrics(raw.decode('utf-8'), role))
                    if verified:
                        summary.setdefault('metric_contracts', {})[role] = verified
            for label, query in {
                'up': 'up{job="devops-business"}',
                'task-results': 'sum by (service, result) (devops_tasks_total{job="devops-business"})',
                'failures': 'sum by (service, result) (devops_task_failures_total{job="devops-business"})',
                'stage-p95': 'histogram_quantile(0.95, sum by (le, service, stage) (rate(devops_stage_duration_seconds_bucket{job="devops-business"}[1m])))',
            }.items():
                def query_result(label=label, query=query):
                    data = json.loads(fetch('query-' + label, args.prometheus_url.rstrip('/') + '/api/v1/query?' + urlencode({'query': query})))
                    if data.get('status') != 'success':
                        raise ValueError('Prometheus query failed')
                    return data
                step('query_' + label, query_result)
                def range_result(label=label, query=query):
                    parameters = {'query': query, 'start': window['start_epoch'],
                                  'end': window['end_epoch'], 'step': window['step_seconds']}
                    data = json.loads(fetch('range-' + label, args.prometheus_url.rstrip('/') +
                                            '/api/v1/query_range?' + urlencode(parameters)))
                    return verify_range(data, label, window, require_all=not args.allow_down)
                verified = step('range_' + label, range_result)
                if verified:
                    summary.setdefault('range_queries', {})[label] = verified
            step('grafana_health', lambda: fetch('grafana-health', args.grafana_url.rstrip('/') + '/api/health'))
            def dashboard():
                password = os.environ.get('GRAFANA_ADMIN_PASSWORD')
                if not password:
                    raise ValueError('Set GRAFANA_ADMIN_PASSWORD in the process environment')
                user = os.environ.get('GRAFANA_ADMIN_USER', 'admin')
                auth = 'Basic ' + base64.b64encode((user + ':' + password).encode()).decode('ascii')
                data = json.loads(fetch('grafana-dashboard', args.grafana_url.rstrip('/') + '/api/dashboards/uid/b16-observability', auth))
                if len(data['dashboard']['panels']) != 3:
                    raise ValueError('Expected the three provisioned dashboard panels')
                expressions = [target.get('expr', '') for panel in data['dashboard']['panels']
                               for target in panel.get('targets', [])]
                if not all(any(metric in expression for expression in expressions) for metric in
                           ('up{', 'devops_tasks_total', 'devops_stage_duration_seconds_bucket')):
                    raise ValueError('Dashboard does not contain all three required metric queries')
                datasource = json.loads(fetch('grafana-datasource', args.grafana_url.rstrip('/') + '/api/datasources/uid/devops-prometheus', auth))
                if datasource.get('url') != 'http://prometheus:9090':
                    raise ValueError('Grafana datasource must use the Compose Prometheus name')
                return data
            step('grafana_dashboard_and_datasource', dashboard)
        if args.logs_file:
            step('copy_service_logs', lambda: (out / 'services.log').write_bytes(args.logs_file.read_bytes()))
        def trace():
            records = extract_trace((out / 'services.log').read_text(encoding='utf-8'), args.job, args.trace)
            (out / 'job-trace.log').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')
            summary['trace_id'] = records[0]['trace_id']
            summary['log_services'] = sorted({r['service'] for r in records})
            summary['log_records'] = len(records)
            return records
        records = step('job_trace', trace)
        if records:
            chain = step('job_trace_chain', lambda: verify_trace_chain(
                records, window, require_full=not args.trace_only and not args.allow_down))
            if chain:
                summary['trace_chain'] = chain
        if not args.trace_only:
            summary['acceptance_passed'] = (not args.allow_down and not summary['errors']
                                            and summary.get('targets_all_up') is True
                                            and summary.get('trace_chain', {}).get('complete_successful_chain') is True)
            if not summary['errors'] and not summary['acceptance_passed'] and not args.allow_down:
                summary['errors'].append({'step': 'full_chain', 'message': 'Expected this job in all four service logs'})
        summary['status'] = 'FAILED' if summary['errors'] else ('SUCCEEDED' if summary['acceptance_passed'] else 'COLLECTED')
    finally:
        summary['finished_at'] = datetime.now(timezone.utc).isoformat()
        summary['artifacts'] = [{'path': p.name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(), 'bytes': p.stat().st_size}
                                for p in sorted(out.iterdir()) if p.is_file()]
        save(out / 'summary.json', summary)
    print(json.dumps({'status': summary['status'], 'acceptance_passed': summary['acceptance_passed'], 'out': str(out)}))
    return 1 if summary['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
