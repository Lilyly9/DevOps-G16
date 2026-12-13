"""B2 C2/C3 handler replay; optional real E12 failed/successful job isolation.

Default checks use a labelled teaching fixture, actual Git and the production
HTTP handler in memory. No Docker, network or remote-stage result is simulated
as an acceptance run. --c7-request requires a Linux/Docker E12 environment.
"""
import argparse
import copy
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / 'labs/e11e12'), str(ROOT / 'labs/e8e10')]
import pipeline
from lab import fixture, run


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sources(project):
    return {p.relative_to(project).as_posix(): digest(p)
            for p in project.rglob('*') if p.is_file() and '.git' not in p.parts}


def handler_case(service, project, folder, kind):
    folder.mkdir()
    commit = run(['git', 'rev-parse', 'HEAD'], project).strip()
    before = sources(project)
    job, trace = 'job-' + uuid.uuid4().hex, 'trace-' + uuid.uuid4().hex
    envelope = {
        'schema_version': 'e11e12-1', 'kind': 'incremental-check', 'status': 'SUCCEEDED',
        'commit': commit, 'job_id': job, 'trace_id': trace,
        'data': {'commit': commit, 'findings': [
            {'type': 'MISSING', 'target': 'main.o', 'dependency': 'config.h'},
        ]},
    }
    original = folder / 'report-original.json'
    pipeline.save(original, envelope)
    supplied = copy.deepcopy(envelope)
    expected = 'STALE_REPORT'
    if kind == 'stale-outer':
        supplied['commit'] = '0' * 40
    elif kind == 'stale-inner':
        supplied['data']['commit'] = '0' * 40
    elif kind in ('wrong-job', 'wrong-trace'):
        supplied['job_id' if kind == 'wrong-job' else 'trace_id'] = 'other-task'
        expected = 'REPORT_IDENTITY_MISMATCH'
    else:
        supplied['data']['findings'] = []
        expected = 'ARTIFACT_HASH_MISMATCH'
    report = folder / 'report-supplied.json'
    pipeline.save(report, supplied)
    request = {
        'project': str(project), 'out': str(folder / 'repair'),
        'report': str(report), 'report_sha256': digest(original) if kind == 'tampered' else digest(report),
        'target_commit': commit, 'job_id': job, 'trace_id': trace,
    }
    pipeline.save(folder / 'request.json', request)
    body = json.dumps(request).encode()
    handler = service.Handler.__new__(service.Handler)
    handler.path, handler.headers = '/v1/run', {'Content-Length': str(len(body))}
    handler.rfile, handler.wfile = BytesIO(body), BytesIO()
    handler.request_version, handler.requestline = 'HTTP/1.1', 'POST /v1/run HTTP/1.1'
    handler.client_address = ('127.0.0.1', 0)
    with (folder / 'stdout.log').open('w', encoding='utf-8') as stdout, \
         (folder / 'stderr.log').open('w', encoding='utf-8') as stderr, \
         redirect_stdout(stdout), redirect_stderr(stderr):
        handler.do_POST()
    raw = handler.wfile.getvalue()
    (folder / 'response.http').write_bytes(raw)
    headers, raw_response = raw.split(b'\r\n\r\n', 1)
    response = json.loads(raw_response)
    pipeline.save(folder / 'response.json', response)
    require(headers.startswith(b'HTTP/1.0 422'), 'Expected HTTP 422 handler response')
    require(response['error_code'] == expected, f'Unexpected rejection: {response}')
    after = sources(project)
    require(before == after, 'Rejected report changed project source')
    require(run(['git', 'rev-parse', 'HEAD'], project).strip() == commit, 'Target HEAD changed')
    require(run(['git', 'status', '--porcelain'], project) == '', 'Project is dirty')
    require(not (folder / 'repair').exists(), 'Rejected report reached patch generation')
    result = {
        'status': 'SUCCEEDED', 'expected_rejection': expected, 'handler_http_status': 422,
        'transport': 'in-memory production HTTP handler; no network connection',
        'input_source': 'MANUAL_TEACHING_FIXTURE, not a live paired A report',
        'commit_before': commit, 'commit_after': commit, 'job_id': job, 'trace_id': trace,
        'source_sha256_before': before, 'source_sha256_after': after,
        'original_report_sha256': digest(original), 'supplied_report_sha256': digest(report),
        'exit_code': 0,
    }
    pipeline.save(folder / 'result.json', result)
    return result


def c7(request_path, out):
    """Run the real single-worker Store; do not inject a successful task."""
    if os.name != 'posix':
        return {'status': 'BLOCKED', 'reason': 'Real E12 requires Linux and Docker'}
    import server
    request = json.loads(request_path.read_text(encoding='utf-8'))
    require(request.get('mode') == 'e12', '--c7-request must select an actual E12 request')
    invalid = ROOT / 'data' / ('b2-c7-' + uuid.uuid4().hex) / 'stale.json'
    pipeline.save(invalid, {'schema_version': 'e11e12-1', 'kind': 'fixed-md',
                           'status': 'SUCCEEDED', 'commit': '0' * 40,
                           'data': {'commit': '0' * 40, 'findings': []}})
    rejected = dict(request, fixed_report=str(invalid), fixed_report_sha256=digest(invalid))
    store = server.Store(out / 'jobs')

    def submit(payload, label):
        state = store.submit(payload, 'b2-' + label + '-' + uuid.uuid4().hex)
        deadline = time.monotonic() + 1800
        while True:
            with store.lock:
                state = dict(store.jobs[state['job_id']])
            if state['status'] not in ('QUEUED', 'RUNNING'):
                break
            require(time.monotonic() < deadline, 'Timed out waiting for the real E12 task')
            time.sleep(0.2)
        folder = store.root / state['job_id'] / 'evidence'
        result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
        for ref in result['artifacts']:
            prefix = f"artifact://{state['job_id']}/"
            require(ref['uri'].startswith(prefix), 'Cross-job artifact URI')
            path = (folder / ref['uri'][len(prefix):]).resolve()
            require(path.is_relative_to(folder.resolve()), 'Artifact escaped its task')
            require(digest(path) == ref['sha256'] and path.stat().st_size == ref['bytes'],
                    'Artifact hash/size mismatch')
        return state, result, digest(folder / 'result.json')

    try:
        failed_state, failed, failed_hash = submit(rejected, 'failed')
        require(failed['status'] == 'FAILED' and failed['error']['code'] == 'STALE_REPORT',
                'Failure injection did not reject the stale input')
        success_state, success, success_hash = submit(request, 'success')
        require(success['status'] == 'SUCCEEDED', f'Recovery E12 failed: {success.get("error")}')
        require([s['name'] for s in success['stages']] ==
                ['draft', 'full-check', 'incremental-check', 'repair', 'recheck'], 'Incomplete E12')
        require(failed['job_id'] != success['job_id'] and failed['trace_id'] != success['trace_id'],
                'Job/trace leaked across tasks')
        require(digest(store.root / failed['job_id'] / 'evidence/result.json') == failed_hash,
                'Successful task overwrote failed evidence')
        result = {'status': 'SUCCEEDED', 'transport': 'real asynchronous Store; no HTTP socket',
                  'failed': failed_state, 'successful': success_state,
                  'failed_result_sha256': failed_hash, 'successful_result_sha256': success_hash}
        pipeline.save(out / 'result.json', result)
        return result
    finally:
        store.pool.shutdown(wait=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--c7-request', type=Path)
    args = parser.parse_args()
    out = (ROOT / args.out).resolve()
    require(out.parent == ROOT / 'work' and not out.exists(), 'Use a fresh work/<run-id> output')
    out.mkdir(parents=True)
    selected_role = os.environ.get('E14_ROLE')
    try:
        os.environ['E14_ROLE'] = 'mdfixer'
        spec = importlib.util.spec_from_file_location('b2_review_service', ROOT / 'labs/e13e14/service.py')
        service = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(service)
    finally:
        if selected_role is None:
            os.environ.pop('E14_ROLE', None)
        else:
            os.environ['E14_ROLE'] = selected_role
    summary = {
        'source_commit': run(['git', 'rev-parse', 'HEAD'], ROOT).strip(),
        'platform': platform.platform(), 'python': sys.version, 'cases': {},
        'implementation_sha256': {p: digest(ROOT / p) for p in (
            'labs/e13e14/service.py', 'labs/e13e14/orchestrate.py',
            'docs/students/241880543/e13-e14/run_review.py')},
        'scope': 'B2 local report rejection replay; not group or container acceptance',
    }
    pipeline.save(out / 'summary.json', summary)
    try:
        project = out / 'project'
        fixture(project)
        for kind in ('stale-outer', 'stale-inner', 'wrong-job', 'wrong-trace', 'tampered'):
            summary['cases'][kind] = handler_case(service, project, out / kind, kind)
        summary['c7'] = (c7(args.c7_request.resolve(), out / 'c7') if args.c7_request else
                         {'status': 'NOT_RUN', 'reason': 'Supply --c7-request on the Linux Docker host'})
        summary['status'] = 'SUCCEEDED'
        code = 0 if summary['c7']['status'] in ('SUCCEEDED', 'NOT_RUN') else 2
    except Exception as exc:
        summary.update(status='FAILED', error=str(exc))
        code = 1
    summary['exit_code'] = code
    pipeline.save(out / 'summary.json', summary)
    print(json.dumps({'status': summary['status'], 'out': str(out), 'c7': summary.get('c7')}))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
