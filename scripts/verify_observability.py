"""Local B2 evidence from real handlers/Git; does not simulate live targets UP."""
import argparse
from contextlib import redirect_stdout
import hashlib
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'labs/e11e12'), str(ROOT / 'labs/e8e10')]
from lab import fixture, run
from observability import STAGES


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def load_service(role):
    old = os.environ.get('E14_ROLE')
    try:
        os.environ['E14_ROLE'] = role
        spec = importlib.util.spec_from_file_location('b2_verify_' + role, ROOT / 'labs/e13e14/service.py')
        service = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(service)
        return service
    finally:
        if old is None:
            os.environ.pop('E14_ROLE', None)
        else:
            os.environ['E14_ROLE'] = old


def invoke(service, path, payload=None):
    handler = service.Handler.__new__(service.Handler)
    handler.path = path
    raw = b'' if payload is None else json.dumps(payload).encode('utf-8')
    handler.headers = {'Content-Length': str(len(raw))}
    handler.rfile, handler.wfile = BytesIO(raw), BytesIO()
    handler.request_version = 'HTTP/1.1'
    handler.requestline = ('GET' if payload is None else 'POST') + ' ' + path + ' HTTP/1.1'
    handler.client_address = ('127.0.0.1', 0)
    if payload is None:
        handler.do_GET()
    else:
        handler.do_POST()
    return handler.wfile.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or out.parent != ROOT / 'work':
        parser.error('Use a fresh work/<run-id> directory')
    out.mkdir(parents=True)
    services = {role: load_service(role) for role in STAGES}
    project = out / 'project'
    fixture(project)
    commit = run(['git', 'rev-parse', 'HEAD'], project).strip()
    before = (project / 'Makefile').read_bytes()
    report = out / 'stale-report.json'
    save(report, {'schema_version': 'e11e12-1', 'kind': 'incremental-check', 'status': 'SUCCEEDED',
                  'commit': commit, 'job_id': 'manual-old-job', 'trace_id': 'manual-old-trace',
                  'data': {'commit': '0' * 40, 'findings': []}})
    job, trace = 'job-' + uuid.uuid4().hex, 'trace-' + uuid.uuid4().hex
    request = {'project': str(project), 'out': str(out / 'rejected'), 'report': str(report),
               'report_sha256': hashlib.sha256(report.read_bytes()).hexdigest(),
               'target_commit': commit, 'job_id': job, 'trace_id': trace, 'stage': 'repair', 'retry_count': 0}
    save(out / 'request.json', request)
    with (out / 'services.log').open('w', encoding='utf-8') as log, redirect_stdout(log):
        response = invoke(services['mdfixer'], '/v1/run', request)
    (out / 'rejection.http').write_bytes(response)
    head, body = response.split(b'\r\n\r\n', 1)
    assert head.startswith(b'HTTP/1.0 422')
    assert json.loads(body)['error_code'] == 'STALE_REPORT'
    assert (project / 'Makefile').read_bytes() == before
    assert run(['git', 'rev-parse', 'HEAD'], project).strip() == commit
    assert run(['git', 'status', '--porcelain'], project) == ''
    assert not (out / 'rejected').exists()
    for role, service in services.items():
        response = invoke(service, '/metrics')
        (out / (role + '-metrics.http')).write_bytes(response)
        head, body = response.split(b'\r\n\r\n', 1)
        assert head.startswith(b'HTTP/1.0 200')
        assert b'text/plain; version=0.0.4' in head
        (out / (role + '.prom')).write_bytes(body)
    source_files = ['labs/e11e12/observability.py', 'labs/e13e14/service.py', 'labs/e13e14/orchestrate.py',
                    'scripts/collect_observability.py', 'scripts/verify_observability.py',
                    'monitoring/prometheus.yml', 'monitoring/compose.observability.yaml',
                    'monitoring/grafana/dashboards/b16-observability.json',
                    'labs/e13e14/test_observability_241880543.py']
    save(out / 'summary.json', {
        'status': 'SUCCEEDED', 'scope': 'local in-memory production handlers and real Git stale-report rejection',
        'input_source': 'MANUAL_TEACHING_FIXTURE', 'acceptance_passed': False,
        'not_executed': ['real network HTTP', 'cloud SSH', 'Docker Compose', 'live Prometheus/Grafana', 'five-stage real project'],
        'source_commit': run(['git', 'rev-parse', 'HEAD'], ROOT).strip(),
        'implementation_sha256': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in source_files},
        'job_id': job, 'trace_id': trace, 'target_commit_before': commit, 'target_commit_after': commit,
        'makefile_sha256_before': hashlib.sha256(before).hexdigest(),
        'makefile_sha256_after': hashlib.sha256((project / 'Makefile').read_bytes()).hexdigest(),
        'metric_roles': sorted(services),
    })
    print(json.dumps({'status': 'SUCCEEDED', 'acceptance_passed': False, 'job_id': job, 'trace_id': trace, 'out': str(out)}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
