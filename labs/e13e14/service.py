"""One HTTP boundary per E14 teaching capability, using the existing implementations."""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'labs/e8e10'), str(ROOT / 'labs/e11e12'),
               str(ROOT / 'labs/e11e12/vendor'),
               str(ROOT / 'labs/e11e12/environment/services/buildchecker'), '/app']
from lab import scan, patch, validate
from pipeline import Failure, load_artifact, repair_input
from observability import CONTENT_TYPE, ServiceMetrics, log_event
from project_profile import load_profile
from draft.autobuild import auto_build
from buildchecker.fullcheck import full_check

ROLE = os.environ['E14_ROLE']
METRICS = ServiceMetrics(ROLE)
RUN_LOCK = threading.Lock()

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
        # Hash and parse the same bytes; never re-open an already verified report.
        envelope = load_artifact(report, data['report_sha256'])
        if not isinstance(envelope, dict) or not isinstance(envelope.get('data'), dict):
            raise Failure('SCHEMA_MISMATCH', 'Report and data must be JSON objects')
        current = repair_input(envelope, data['target_commit'], 'incremental-check')
        if (envelope.get('job_id'), envelope.get('trace_id')) != (data['job_id'], data['trace_id']):
            raise Failure('REPORT_IDENTITY_MISMATCH', 'Report job/trace differs from this task')
        out.mkdir(parents=True)
        diff, edits = patch(project, current, isolate_shared_macros=True)
        if not diff:
            raise Failure('NO_MISSING_DEPENDENCY', 'No missing dependency to repair')
        candidate = out / 'candidate.patch'
        candidate.write_text(diff, encoding='utf-8')
        save(out / 'repair-plan.json', edits)
        verdict = validate(project, candidate, out / 'validation', profile=profile)
        if not verdict['accepted']:
            raise Failure('REPAIR_REJECTED', 'Patch rejected: ' + str(verdict))
        return {'status': 'SUCCEEDED', 'patch': str(candidate),
                'sha256': sha(candidate), 'validation': verdict}
    raise ValueError('Unknown role')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, _format, *_args):
        # Business events are JSON; scrapes must not add unstructured log noise.
        pass

    def reply(self, code, data):
        body = (json.dumps(data, ensure_ascii=False) + '\n').encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/health':
            self.reply(200, {'status': 'ok', 'role': ROLE})
        elif self.path == '/metrics':
            body = METRICS.render()
            self.send_response(200)
            self.send_header('Content-Type', CONTENT_TYPE)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.reply(404, {'error': 'NOT_FOUND'})

    def do_POST(self):
        if self.path != '/v1/run':
            self.reply(404, {'error': 'NOT_FOUND'})
            return
        start = time.monotonic()
        data = {}
        stage = METRICS.stages[0]
        retry_count = 0
        code = None
        outcome = 'succeeded'
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 1 or length > 100000:
                raise ValueError('Invalid request size')
            parsed = json.loads(self.rfile.read(length))
            if not isinstance(parsed, dict):
                raise Failure('INVALID_REQUEST', 'Request must be a JSON object')
            data = parsed
            stage = METRICS.stage(data)
            retry_count = data.get('retry_count', 0)
            if type(retry_count) is not int or retry_count < 0:
                raise Failure('INVALID_REQUEST', 'retry_count must be a non-negative integer')
            # Keep business execution serial, while /metrics and /health stay
            # responsive on other HTTP threads during a long build.
            with RUN_LOCK:
                start = time.monotonic()
                log_event(ROLE, stage, 'stage_started', job_id=data.get('job_id'),
                          trace_id=data.get('trace_id'), retry_count=retry_count)
                result = run(data)
            http_status = 200
        except Exception as exc:
            timed_out = isinstance(exc, (TimeoutError, subprocess.TimeoutExpired)) or 'TIMED_OUT' in str(exc)
            code = getattr(exc, 'code', 'TIMEOUT' if timed_out else type(exc).__name__.upper())
            outcome = 'timed_out' if timed_out else 'failed'
            http_status = 422
            result = {'status': 'FAILED', 'role': ROLE, 'error_code': code, 'error': str(exc)}
            if type(retry_count) is not int or retry_count < 0:
                retry_count = 0
        duration = time.monotonic() - start
        METRICS.observe(stage, outcome, duration)
        log_event(ROLE, stage, 'stage_' + outcome, job_id=data.get('job_id'),
                  trace_id=data.get('trace_id'), duration_ms=duration * 1000,
                  error_code=code, retry_count=retry_count, status=outcome.upper())
        self.reply(http_status, result)


if __name__ == '__main__':
    if ROLE not in {'draft', 'buildchecker', 'echecker', 'mdfixer'}:
        raise SystemExit('Invalid E14_ROLE')
    ThreadingHTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
