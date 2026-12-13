"""One HTTP boundary per E14 teaching capability, using the existing implementations."""
import hashlib
import json
import os
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path[:0] = ['/course/labs/e8e10', '/course/labs/e11e12', '/course/labs/e11e12/vendor', '/app']
from lab import scan, patch, validate
from project_profile import load_profile
from draft.autobuild import auto_build
from buildchecker.fullcheck import full_check

ROOT = Path('/course').resolve()
ROLE = os.environ['E14_ROLE']


class Metrics:
    def __init__(self):
        self.lock = threading.Lock()
        self.totals = {}
        self.duration = 0.0

    def observe(self, result, elapsed):
        with self.lock:
            self.totals[result] = self.totals.get(result, 0) + 1
            self.duration += elapsed

    def render(self):
        with self.lock:
            lines = ['# TYPE lab_jobs_total counter']
            lines += [f'lab_jobs_total{{role="{ROLE}",result="{key}"}} {value}'
                      for key, value in sorted(self.totals.items())]
            lines += ['# TYPE lab_job_duration_seconds summary',
                      f'lab_job_duration_seconds_count{{role="{ROLE}"}} {sum(self.totals.values())}',
                      f'lab_job_duration_seconds_sum{{role="{ROLE}"}} {self.duration:.6f}']
        return ('\n'.join(lines) + '\n').encode()


METRICS = Metrics()


def log_event(event, level, data, **fields):
    entry = {'timestamp': datetime.now(timezone.utc).isoformat(), 'service': ROLE,
             'level': level, 'event': event, 'stage': ROLE,
             'job_id': data.get('job_id'), 'trace_id': data.get('trace_id'), **fields}
    print(json.dumps(entry, ensure_ascii=False), flush=True)

# The host clones the snapshot directories before the services read them. When
# the container user differs from the workspace owner (CI runs the services as
# root over a runner-owned checkout) git refuses with "dubious ownership", so
# the four roles trust the paths they are already confined to below.
os.environ.setdefault('GIT_CONFIG_COUNT', '1')
os.environ.setdefault('GIT_CONFIG_KEY_0', 'safe.directory')
os.environ.setdefault('GIT_CONFIG_VALUE_0', '*')


def local(value, area='work'):
    path = Path(value).resolve()
    allowed = ROOT / area
    if not path.is_relative_to(allowed):
        raise ValueError(f'Path must be inside {allowed}')
    return path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def run(data):
    project = local(data['project'])
    out = local(data['out'])
    if out.exists():
        raise ValueError('Output already exists')
    if not isinstance(data.get('profile', False), bool):
        raise ValueError('profile must be a boolean')
    profile = load_profile(local(data.get('profile_project', data['project']))) if data.get('profile', False) else None
    if profile:
        profile.validate_sources(project)
    targets = ('main.o', 'helper.o') if profile is None else profile.targets
    scan_options = {} if profile is None else {'targets': targets}
    if ROLE == 'draft':
        candidate = local(data['candidate'], 'data')
        expected = data.get('expected_output', '1') if profile is None else profile.expected_output
        result = auto_build(project, candidate, out, expected,
                            timeout=float(data.get('build_timeout', 600)))
        if result['status'] != 'SUCCEEDED':
            raise ValueError('DRAFT_' + result['status'] + ': ' + str(result.get('error')))
        return {'status': 'SUCCEEDED', 'result': result, 'artifact': str(out / 'result.json')}
    if ROLE == 'buildchecker':
        options = {} if profile is None else {'clean_command': f'make {profile.clean_target}',
                                               'build_command': f'make {profile.build_target}'}
        result = full_check(project, out, **options)
        if result['status'] != 'SUCCEEDED':
            raise ValueError('BUILDCHECKER_' + result['status'] + ': ' + str(result.get('error')))
        return {'status': 'SUCCEEDED', 'result': result, 'artifact': str(out / 'findings.json')}
    if ROLE == 'echecker':
        base = local(data['base'])
        baseline_graph = local(data['baseline_graph'])
        target_findings = local(data['target_findings'])
        old = scan(base, **scan_options)
        graph = json.loads(baseline_graph.read_text())
        projected = {t: sorted({e['dependency'] for e in graph if e['target'] == t})
                     for t in targets}
        if old['actual'] != projected:
            raise ValueError('Baseline BuildChecker/GCC graph mismatch')
        old['actual'] = projected
        current = scan(project, old, **scan_options)
        reference = json.loads(target_findings.read_text())
        normalize = lambda fs: sorted((x['type'], x['target'], x['dependency']) for x in fs
                                      if x['target'] in targets)
        if reference['status'] != 'SUCCEEDED' or normalize(current['findings']) != normalize(reference['findings']):
            raise ValueError('Incremental/full findings mismatch')
        out.mkdir(parents=True)
        save(out / 'baseline-cache.json', old)
        envelope = {'schema_version': 'e11e12-1', 'kind': 'incremental-check',
                    'status': 'SUCCEEDED', 'commit': data['target_commit'],
                    'job_id': data['job_id'], 'trace_id': data['trace_id'], 'data': current}
        if current['commit'] != data['target_commit']:
            raise ValueError('Target commit mismatch')
        save(out / 'incremental-check.json', envelope)
        return {'status': 'SUCCEEDED', 'report': str(out / 'incremental-check.json'),
                'sha256': sha(out / 'incremental-check.json'), 'findings': current['findings']}
    if ROLE == 'mdfixer':
        report = local(data['report'])
        if sha(report) != data['report_sha256']:
            raise ValueError('Report transfer hash mismatch')
        envelope = json.loads(report.read_text())
        if (envelope['schema_version'], envelope['kind'], envelope['status'],
            envelope['commit'], envelope['job_id'], envelope['trace_id']) != (
                'e11e12-1', 'incremental-check', 'SUCCEEDED', data['target_commit'],
                data['job_id'], data['trace_id']):
            raise ValueError('Report identity mismatch')
        out.mkdir(parents=True)
        diff, edits = patch(project, envelope['data'], isolate_shared_macros=True)
        if not diff:
            raise ValueError('No missing dependency to repair')
        candidate = out / 'candidate.patch'
        candidate.write_text(diff, encoding='utf-8')
        save(out / 'repair-plan.json', edits)
        verdict = validate(project, candidate, out / 'validation', profile=profile)
        if not verdict['accepted']:
            raise ValueError('Patch rejected: ' + str(verdict))
        return {'status': 'SUCCEEDED', 'patch': str(candidate),
                'sha256': sha(candidate), 'validation': verdict}
    raise ValueError('Unknown role')


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data, content_type='application/json'):
        body = data if isinstance(data, bytes) else (json.dumps(data, ensure_ascii=False) + '\n').encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/health':
            self.reply(200, {'status': 'ok', 'role': ROLE})
        elif self.path == '/metrics':
            self.reply(200, METRICS.render(), 'text/plain; version=0.0.4; charset=utf-8')
        else:
            self.reply(404, {'error': 'NOT_FOUND'})

    def do_POST(self):
        if self.path != '/v1/run':
            self.reply(404, {'error': 'NOT_FOUND'})
            return
        start = time.monotonic()
        data = {}
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 1 or length > 100000:
                raise ValueError('Invalid request size')
            data = json.loads(self.rfile.read(length))
            result = run(data)
            elapsed = time.monotonic() - start
            METRICS.observe('SUCCEEDED', elapsed)
            log_event('job_finished', 'INFO', data, status='SUCCEEDED', result='SUCCEEDED',
                      attempts=1, duration_ms=round(elapsed * 1000))
            self.reply(200, result)
        except Exception as exc:
            traceback.print_exc()
            code = 'TIMEOUT' if 'TIMED_OUT' in str(exc) else type(exc).__name__.upper()
            result_state = 'TIMED_OUT' if code == 'TIMEOUT' else 'FAILED'
            elapsed = time.monotonic() - start
            METRICS.observe(result_state, elapsed)
            log_event('job_finished', 'ERROR', data, status='FAILED', result=result_state,
                      error_code=code, attempts=1, duration_ms=round(elapsed * 1000))
            self.reply(422, {'status': 'FAILED', 'role': ROLE, 'error_code': code, 'error': str(exc)})


if __name__ == '__main__':
    if ROLE not in {'draft', 'buildchecker', 'echecker', 'mdfixer'}:
        raise SystemExit('Invalid E14_ROLE')
    HTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
