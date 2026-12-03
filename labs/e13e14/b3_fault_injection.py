"""B3 §3 fault tolerance & recovery: before / during / after + idempotency + rollback.

Runs against the group's four-container E14 deployment and the E12 idempotency
entrypoint (127.0.0.1:8080). Evidence lands under work/b3-fault-*/ and is never
overwritten between runs.

Usage (on the cloud host, from the repo root):
    python3 labs/e13e14/b3_fault_injection.py \
        --repo /course/data/integration-sample/repo \
        --base 6af2be9cbfc431c313b325183467742766348ace \
        --target e611292b4f83fbb0060d46d034c543cac113865b \
        --candidate /course/data/integration-sample/candidate-mirror.Dockerfile
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from orchestrate import execute, PORTS, ROOT

COMPOSE_DIR = Path(__file__).resolve().parent
DOWNSTREAM = 'mdfixer'
E12_JOBS = 'http://127.0.0.1:8080/v1/jobs'
PROM = 'http://127.0.0.1:19090'
STAGE_ORDER = ['draft', 'full-check', 'incremental-check', 'repair', 'recheck']


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def iso_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def compose(*args):
    env = os.environ.copy()
    env.setdefault('E14_ROOT', str(ROOT))
    env.setdefault('E14_IMAGE', 'course-e11e12:241880555')
    p = subprocess.run(['docker', 'compose', *args], cwd=COMPOSE_DIR, env=env,
                       capture_output=True, text=True, timeout=120)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def wait_healthy(role, timeout=90):
    port = PORTS[role]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3) as r:
                if json.load(r).get('status') == 'ok':
                    return True
        except Exception:
            pass
        time.sleep(1)
    return False


def query_prom(query):
    url = PROM + '/api/v1/query?query=' + urllib.parse.quote(query)
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            data = json.load(r)
            return [item['metric'] | {'value': item['value']} for item in data['data']['result']]
    except Exception as exc:
        return {'error': str(exc)}


def post_json(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


def classify_failure(result):
    """Return (failed_stage, error_code) for a FAILED orchestration result."""
    stages = [s['name'] for s in result.get('stages', [])]
    err = result.get('error', '')
    done = set(stages)
    failed_stage = next((n for n in STAGE_ORDER if n not in done), 'recheck')
    if 'urlopen error' in err or 'Connection' in err or 'ConnectionRefused' in err:
        code = 'DOWNSTREAM_UNAVAILABLE'
    elif 'HTTP 422' in err:
        code = 'DOWNSTREAM_FAILED'
    else:
        code = 'ORCHESTRATION_FAILED'
    return failed_stage, code


def run_case(request, out, label):
    """Submit one orchestrated five-stage job and annotate its outcome."""
    if out.exists():
        raise SystemExit(f'output dir exists, refusing to overwrite: {out}')
    started = iso_now()
    t0 = time.monotonic()
    result = execute(request, out)
    elapsed_ms = round((time.monotonic() - t0) * 1000)
    meta = {
        'label': label,
        'started': started,
        'elapsed_ms': elapsed_ms,
        'status': result['status'],
        'job_id': result.get('job_id'),
        'trace_id': result.get('trace_id'),
        'stages': [s['name'] for s in result.get('stages', [])],
    }
    if result['status'] != 'SUCCEEDED':
        failed_stage, code = classify_failure(result)
        meta['failed_stage'] = failed_stage
        meta['error_code'] = code
        meta['error'] = result.get('error')
    save(out / 'b3-meta.json', meta)
    return meta


def metric_snapshot(label, out):
    queries = {
        'up': 'up',
        'tasks_total': 'devops_tasks_total',
        'failures_total': 'devops_task_failures_total',
    }
    snapshot = {'label': label, 'at': iso_now()}
    for name, q in queries.items():
        snapshot[name] = query_prom(q)
    save(out / 'metrics.json', snapshot)
    return snapshot


def test_idempotency(request, out):
    """Same idempotency_key + same input must return the same job_id (E12 layer)."""
    key = 'b3-idem-' + uuid.uuid4().hex[:12]
    body = {'input': {**request, 'mode': 'e12'}, 'idempotency_key': key}
    first = post_json(E12_JOBS, body)
    second = post_json(E12_JOBS, body)
    same = first.get('job_id') == second.get('job_id')
    save(out / 'idempotency.json', {
        'at': iso_now(), 'key': key,
        'first_job_id': first.get('job_id'),
        'second_job_id': second.get('job_id'),
        'same_job_id': same,
        'first_status': first.get('status'),
        'second_status': second.get('status'),
    })
    return same


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', required=True)
    p.add_argument('--base', required=True)
    p.add_argument('--target', required=True)
    p.add_argument('--candidate', required=True)
    p.add_argument('--expected-output', default='1')
    p.add_argument('--build-timeout', type=float, default=600)
    p.add_argument('--downstream', default=DOWNSTREAM)
    p.add_argument('--down-gap', type=float, default=15,
                   help='seconds to hold the downstream down so Prometheus (4s scrape) marks up=0')
    p.add_argument('--skip', nargs='*', default=[],
                   choices=['idempotency', 'rollback'],
                   help='skip optional scenarios')
    args = p.parse_args()

    request = {
        'repo': args.repo, 'base': args.base, 'target': args.target,
        'candidate': args.candidate, 'expected_output': args.expected_output,
        'build_timeout': args.build_timeout,
    }
    run = f'b3-fault-{stamp()}'
    work = ROOT / 'work' / run
    work.mkdir(parents=True)
    save(work / 'request.json', request)
    print(f'B3_FAULT_DIR={run}')

    summary = {'run': run, 'started': iso_now(), 'downstream': args.downstream,
               'cases': {}, 'idempotency': None, 'rollback': None}

    # 1. fault-before: normal task succeeds.
    before = run_case(request, work / 'before', 'before')
    metric_snapshot('before', work / 'before')
    summary['cases']['before'] = before
    print(f"[before] {before['status']} job={before.get('job_id')}")

    # 2. fault-during: stop downstream, same input fails with a code.
    rc, log = compose('stop', args.downstream)
    save(work / 'stop.log', {'rc': rc, 'output': log, 'at': iso_now()})
    time.sleep(args.down_gap)
    during = run_case(request, work / 'during', 'during')
    metric_snapshot('during', work / 'during')
    summary['cases']['during'] = during
    print(f"[during] {during['status']} code={during.get('error_code')} "
          f"stage={during.get('failed_stage')}")

    # 3. fault-after: start downstream, wait healthy, fresh submission succeeds.
    rc, log = compose('start', args.downstream)
    save(work / 'start.log', {'rc': rc, 'output': log, 'at': iso_now()})
    healthy = wait_healthy(args.downstream)
    time.sleep(6)  # let Prometheus (4s scrape) mark the downstream up again before sampling
    after = run_case(request, work / 'after', 'after')
    metric_snapshot('after', work / 'after')
    summary['cases']['after'] = after
    summary['cases']['after']['downstream_healthy'] = healthy
    print(f"[after] {after['status']} healthy={healthy} job={after.get('job_id')}")

    # 4. idempotency (E12 entrypoint).
    if 'idempotency' not in args.skip:
        same = test_idempotency(request, work / 'idempotency')
        summary['idempotency'] = {'same_job_id': same}
        print(f'[idempotency] same_job_id={same}')

    # 5. rollback: submit a candidate that fails patch validation; the source
    #    repo must keep its original commit and working tree.
    if 'rollback' not in args.skip:
        repo_host = ROOT / args.repo.replace('/course/', '')
        head_before = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo_host,
                                     capture_output=True, text=True).stdout.strip()
        status_before = subprocess.run(['git', 'status', '--porcelain'], cwd=repo_host,
                                       capture_output=True, text=True).stdout.strip()
        # A broken candidate makes DRAFT fail before any repair; the repo is untouched.
        bad = dict(request, candidate=args.candidate + '.broken')
        rollback = run_case(bad, work / 'rollback', 'rollback')
        head_after = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=repo_host,
                                    capture_output=True, text=True).stdout.strip()
        status_after = subprocess.run(['git', 'status', '--porcelain'], cwd=repo_host,
                                      capture_output=True, text=True).stdout.strip()
        rollback['repo_unchanged'] = (head_before == head_after and status_before == status_after)
        rollback['repo_head'] = head_before
        summary['rollback'] = rollback
        print(f"[rollback] {rollback['status']} unchanged={rollback['repo_unchanged']}")

    summary['finished'] = iso_now()
    save(work / 'summary.json', summary)
    print(json.dumps({'status': 'DONE', 'run': run,
                      'before': summary['cases']['before']['status'],
                      'during': summary['cases']['during']['status'],
                      'after': summary['cases']['after']['status'],
                      'idempotency': summary['idempotency'],
                      'rollback_unchanged': (summary['rollback'] or {}).get('repo_unchanged')},
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
