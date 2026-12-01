"""Read existing B16 services over server loopback; return evidence in memory.

The SSH launcher supplies the reviewed local validators. No deployment, restart,
Git write, credential file or remote evidence directory is created by this worker.
"""
import base64
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
from io import BytesIO, StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
import types
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import zipfile

ROLES = ('buildchecker', 'echecker', 'draft', 'mdfixer')
PORTS = dict(zip(ROLES, (18081, 18082, 18083, 18084)))
QUERIES = {
    'up': 'up{job="devops-business"}',
    'task-results': 'sum by (service, result) (devops_tasks_total{job="devops-business"})',
    'failures': 'sum by (service, result) (devops_task_failures_total{job="devops-business"})',
    'stage-p95': 'histogram_quantile(0.95, sum by (le, service, stage) (rate(devops_stage_duration_seconds_bucket{job="devops-business"}[1m])))',
}
SOURCE_PATHS = {
    'observability': 'labs/e11e12/observability.py',
    'observability_evidence': 'scripts/observability_evidence.py',
    'collect_observability': 'scripts/collect_observability.py',
}


def validators(sources, repository):
    loaded = {}
    for name, relative in SOURCE_PATHS.items():
        module = types.ModuleType(name)
        module.__file__ = str(Path(repository) / relative)
        sys.modules[name] = module
        exec(compile(sources[name], module.__file__, 'exec'), module.__dict__)
        loaded[name] = module
    return loaded['collect_observability'], loaded['observability_evidence']


def http_read(url, authorization=None):
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, request, file, code, message, headers, target):
            return None

    headers = {'Authorization': authorization} if authorization else {}
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(Request(url, headers=headers), timeout=10) as response:
            return response.status, response.read(8 * 1024 * 1024 + 1), response.headers.get('Content-Type')
    except HTTPError as error:
        return error.code, error.read(8 * 1024 * 1024 + 1), error.headers.get('Content-Type')


def sanitize(files, secrets):
    """Keep no credential values; record original and saved hashes if redacted."""
    clean, entries = {}, {}
    values = {variant for value in secrets if value for variant in
              (value, json.dumps(value, ensure_ascii=True)[1:-1], json.dumps(value, ensure_ascii=False)[1:-1])}
    needles = sorted({value.encode() for value in values}, key=len, reverse=True)
    for name, raw in files.items():
        saved = raw
        for value in needles:
            saved = saved.replace(value, b'<redacted>')
        clean[name] = saved
        entries[name] = {'original_sha256': hashlib.sha256(raw).hexdigest(),
                         'saved_sha256': hashlib.sha256(saved).hexdigest(),
                         'bytes': len(saved), 'redacted': saved != raw}
    clean['evidence-manifest.json'] = (json.dumps(entries, indent=2) + '\n').encode()
    return clean


def select_job(text, collector, evidence, requested=None):
    candidates = {}
    for line in text.splitlines():
        try:
            record, _ = json.JSONDecoder().raw_decode(line[line.index('{'):])
        except (ValueError, TypeError):
            continue
        if isinstance(record, dict) and isinstance(record.get('job_id'), str) and record['job_id']:
            candidates[record['job_id']] = record.get('timestamp', '')
    identities = [requested] if requested else sorted(candidates, key=lambda job: str(candidates[job]), reverse=True)
    partial = None
    for job in identities:
        try:
            rows = collector.extract_trace(text, job)
            chain = evidence.verify_trace_chain(rows, require_full=False)
        except (ValueError, TypeError, KeyError):
            continue
        selected = {'job_id': job, 'trace_id': rows[0]['trace_id'], 'records': rows, 'chain': chain}
        if chain['complete_successful_chain']:
            return selected, len(candidates)
        if partial is None:
            partial = selected
    return partial, len(candidates)


def collect(settings, sources, run=None, fetch=None):
    run = run or subprocess.run
    fetch = fetch or http_read
    collector, evidence = validators(sources, settings['repository'])
    files, secrets = {}, []
    summary = {'started_at': datetime.now(timezone.utc).isoformat(),
               'scope': 'SSH collection of existing server services; no new business task or deployment',
               'repository': settings['repository'], 'compose_project': settings['project'],
               'checks': {}, 'errors': [], 'job_id': None, 'trace_id': None,
               'acceptance_passed': False,
               'pending': ['actual Targets UI screenshot', 'B1 independent review', 'PR and remote CI',
                           'B1/B3 current integration and fault-window evidence when not already available']}

    def store(name, value):
        files[name] = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()

    def checked(name, action):
        try:
            value = action()
            summary['checks'][name] = True
            return value
        except Exception as error:
            summary['checks'][name] = False
            summary['errors'].append({'step': name, 'type': type(error).__name__, 'message': str(error)[:500]})
            return None

    def command(name, argv, record=True):
        result = run(argv, capture_output=True, timeout=45)
        if record:
            files[name + '.stdout.log'], files[name + '.stderr.log'] = result.stdout, result.stderr
            store(name + '.json', {'argv': argv, 'exit_code': result.returncode})
        if result.returncode:
            raise ValueError(name + ' exited ' + str(result.returncode))
        return result

    def request(name, url, auth=None, parsed=True):
        status, raw, content_type = fetch(url, auth)
        if len(raw) > 8 * 1024 * 1024:
            raise ValueError('HTTP evidence exceeds 8 MiB')
        files[name + '.raw'] = raw
        store(name + '.json', {'url': url, 'status': status, 'content_type': content_type,
                              'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)})
        if status != 200:
            raise ValueError(name + ' HTTP ' + str(status))
        return json.loads(raw) if parsed else raw

    def require(condition, message):
        if not condition:
            raise ValueError(message)
        return True

    checked('hostname', lambda: command('hostname', ['hostname']))
    checked('docker_version', lambda: command('docker-version', ['docker', 'version', '--format', '{{.Server.Version}}']))
    checked('compose_version', lambda: command('compose-version', ['docker', 'compose', 'version']))
    checked('source_commit', lambda: command('source-commit', ['git', '-C', settings['repository'], 'rev-parse', 'HEAD']))
    checked('source_status', lambda: command('source-status', ['git', '--no-optional-locks', '-C', settings['repository'], 'status', '--short', '--branch']))
    source_hashes = {}
    for relative in (*SOURCE_PATHS.values(), 'labs/e13e14/service.py', 'labs/e13e14/orchestrate.py', 'labs/e13e14/b2_service.py'):
        path = Path(settings['repository']) / relative
        source_hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    store('runtime-files-on-disk.json', {'note': 'On-disk hashes do not prove code already loaded by a running process.',
                                       'sha256': source_hashes})
    store('validator-source.json', {name: hashlib.sha256(text.encode()).hexdigest() for name, text in sources.items()})
    listed = checked('container_list', lambda: command('containers', ['docker', 'ps', '--all', '--filter',
                     'label=com.docker.compose.project=' + settings['project'], '--format', '{{.ID}}']))
    containers = {}
    if listed and listed.stdout.strip():
        ids = listed.stdout.decode().split()
        # Full inspect may contain credentials. Never record its raw output.
        inspected = checked('container_inspect', lambda: json.loads(command('inspect', ['docker', 'inspect', *ids], False).stdout))
        for item in inspected or []:
            labels = item.get('Config', {}).get('Labels', {}) or {}
            service = labels.get('com.docker.compose.service')
            if service in (*ROLES, 'prometheus', 'grafana'):
                if service in containers:
                    checked('unique_container_' + service, lambda: require(False, 'More than one container for service ' + service))
                else:
                    containers[service] = item
    public = {}
    for role, item in containers.items():
        public[role] = {'id': item['Id'], 'image_id': item['Image'], 'image': item['Config']['Image'],
                        'command': item['Config'].get('Cmd'),
                        'name': item['Name'], 'state': item['State'].get('Status'),
                        'health': item['State'].get('Health', {}).get('Status'),
                        'started_at': item['State'].get('StartedAt'),
                        'mounts': [{key: mount.get(key) for key in ('Source', 'Destination', 'RW')}
                                   for mount in item.get('Mounts', [])],
                        'compose_files': (item['Config'].get('Labels') or {}).get('com.docker.compose.project.config_files')}
    store('container-identity.json', public)
    checked('business_containers_healthy', lambda: require(all(public.get(role, {}).get('health') == 'healthy' and
            public[role]['state'] == 'running' for role in ROLES), 'Not all four business containers are healthy'))

    grafana_env = dict(value.split('=', 1) for value in containers.get('grafana', {}).get('Config', {}).get('Env', []) if '=' in value)
    password = grafana_env.get('GF_SECURITY_ADMIN_PASSWORD')
    auth = None
    if password:
        user = grafana_env.get('GF_SECURITY_ADMIN_USER', 'admin')
        encoded = base64.b64encode((user + ':' + password).encode()).decode()
        auth = 'Basic ' + encoded
        secrets += [password, encoded, auth]
    if settings.get('source_only'):
        repository = Path(settings['repository'])
        snapshot = ['labs/e13e14/service.py', 'labs/e13e14/orchestrate.py',
                    'labs/e13e14/compose.yaml', 'labs/e13e14/monitoring/prometheus.yml']
        for parent in ('labs/e13e14/monitoring/grafana/provisioning', 'docs/students/241880555/final'):
            folder = repository / parent
            if folder.is_dir():
                snapshot += [path.relative_to(repository).as_posix() for path in sorted(folder.rglob('*'))
                             if path.is_file() and not path.is_symlink() and
                             path.suffix.lower() in ('.py', '.yml', '.yaml', '.json', '.md')][:30]
        for relative in snapshot:
            path = repository / relative
            if path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(repository.resolve()):
                if path.stat().st_size <= 1024 * 1024:
                    files['runtime-source/' + relative] = path.read_bytes()
        checked('tracked_runtime_files', lambda: command('tracked-runtime-files', ['git', '-C', str(repository),
                'ls-tree', '-r', '--name-only', 'HEAD', '--', 'labs/e13e14', 'docs/students/241880555']))
        inventory = []
        work = repository / 'work'
        if work.is_dir():
            for directory in sorted(work.iterdir(), key=lambda path: path.stat().st_mtime, reverse=True)[:60]:
                if directory.is_dir() and not directory.is_symlink():
                    inventory.append({'directory': directory.name,
                                      'files': [path.name for path in sorted(directory.iterdir())[:60]]})
        store('work-inventory.json', inventory)
        summary.update(status='SOURCE_SNAPSHOT_COLLECTED', automated_checks_passed=False,
                       note='Existing source and filenames only; no deployment, task or monitoring acceptance executed.')
        store('summary.json', summary)
        return sanitize(files, secrets)
    texts = []
    for role in ROLES:
        if role not in containers:
            summary['checks']['logs_' + role] = False
            continue
        result = checked('logs_' + role, lambda role=role: command('logs-' + role, ['docker', 'logs', '--timestamps',
                         '--since', '48h', '--tail', '50000', containers[role]['Id']]))
        if result:
            texts += [result.stdout.decode('utf-8', errors='replace'), result.stderr.decode('utf-8', errors='replace')]
    logs = '\n'.join(texts)
    files['services.log'] = logs.encode()
    selected, candidates = select_job(logs, collector, evidence, settings.get('job'))
    summary['job_candidates'] = candidates
    start = end = None
    if selected:
        summary.update(job_id=selected['job_id'], trace_id=selected['trace_id'], trace_chain=selected['chain'])
        files['job-trace.log'] = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in selected['records']).encode()
        times = [evidence.timestamp(row['timestamp']) for row in selected['records']]
        start = (min(times) - timedelta(seconds=30)).isoformat()
        end = min(max(times) + timedelta(seconds=30), datetime.now(timezone.utc)).isoformat()
    window = checked('collection_window', lambda: evidence.collection_window(start, end, 5))
    if window:
        summary['metric_window'] = window
    checked('complete_job_trace', lambda: require(bool(selected and selected['chain']['complete_successful_chain']),
             'No complete successful five-stage job with the current unified log contract was found'))

    prom = 'http://127.0.0.1:19090'
    targets = checked('prometheus_targets', lambda: request('prometheus-targets', prom + '/api/v1/targets'))
    target_identity = None
    if targets:
        target_identity = checked('target_identity', lambda: evidence.resolve_targets(targets))
        if target_identity:
            store('target-identity.json', target_identity)
            summary['target_identity'] = target_identity
            checked('business_targets_up', lambda: require(target_identity['targets_all_up'], 'Business targets are not all UP'))
    for role, port in PORTS.items():
        raw = checked('metrics_http_' + role, lambda role=role, port=port: request('metrics-' + role,
                      'http://127.0.0.1:' + str(port) + '/metrics', parsed=False))
        if raw is not None:
            summary.setdefault('observed_metric_names', {})[role] = sorted(set(re.findall(r'^# TYPE (\S+)', raw.decode('utf-8', errors='replace'), re.M)))
            verified = checked('metrics_' + role, lambda role=role, raw=raw: evidence.verify_metrics(raw.decode(), role))
            if verified:
                summary.setdefault('metric_contracts', {})[role] = verified
    queries = dict(QUERIES)
    target_jobs = target_identity['target_jobs'] if target_identity else None
    if target_jobs and set(target_jobs.values()) != {'devops-business'}:
        selector = 'job=~' + json.dumps('|'.join(sorted(set(target_jobs.values()))))
        queries = {name: query.replace('job="devops-business"', selector) for name, query in queries.items()}
    store('prometheus-queries.json', queries)
    for name, query in queries.items():
        checked('query_' + name, lambda name=name, query=query: require(request('query-' + name,
                prom + '/api/v1/query?' + urlencode({'query': query})).get('status') == 'success', 'Prometheus query failed'))
        if window:
            checked('range_' + name, lambda name=name, query=query: evidence.verify_range(request('range-' + name,
                    prom + '/api/v1/query_range?' + urlencode({'query': query, 'start': window['start_epoch'],
                    'end': window['end_epoch'], 'step': window['step_seconds']})), name, window, target_jobs=target_jobs))

    grafana = 'http://127.0.0.1:13000'
    health = checked('grafana_health', lambda: request('grafana-health', grafana + '/api/health'))
    if health:
        checked('grafana_database', lambda: require(health.get('database') == 'ok', 'Grafana database is not ready'))
    checked('grafana_credentials_available', lambda: require(bool(auth), 'Grafana API credentials were not found in the existing container environment'))
    if auth:
        datasources = checked('grafana_datasources', lambda: request('grafana-datasources', grafana + '/api/datasources', auth))
        checked('grafana_datasource_url', lambda: require(any(row.get('type') == 'prometheus' and row.get('url') ==
                'http://prometheus:9090' for row in datasources or []), 'No datasource uses http://prometheus:9090'))
        dashboards = checked('grafana_search', lambda: request('grafana-search', grafana + '/api/search?type=dash-db', auth))
        matching = []
        for index, row in enumerate((dashboards or [])[:10]):
            uid = row.get('uid')
            if not isinstance(uid, str) or not uid:
                continue
            data = checked('grafana_dashboard_' + str(index), lambda index=index, uid=uid: request('grafana-dashboard-' + str(index),
                           grafana + '/api/dashboards/uid/' + quote(uid, safe=''), auth))
            def expressions(panels):
                for panel in panels:
                    yield from (target.get('expr', '') for target in panel.get('targets', []))
                    yield from expressions(panel.get('panels', []))
            queries = list(expressions(data.get('dashboard', {}).get('panels', []))) if data else []
            if all(any(metric in query for query in queries) for metric in
                   ('up{', 'devops_tasks_total', 'devops_stage_duration_seconds_bucket')):
                matching.append(uid)
        summary['matching_dashboard_uids'] = matching
        checked('grafana_required_queries', lambda: require(bool(matching), 'No exported dashboard has all three current B2 query categories; inspect exported JSON'))

    required = ['business_containers_healthy', 'business_targets_up', 'complete_job_trace',
                'grafana_database', 'grafana_datasource_url', 'grafana_required_queries']
    required += ['metrics_' + role for role in ROLES] + ['range_' + name for name in QUERIES]
    summary['automated_checks_passed'] = not summary['errors'] and all(summary['checks'].get(name) is True for name in required)
    summary['status'] = 'AUTOMATED_CHECKS_PASSED' if summary['automated_checks_passed'] else 'COLLECTED_WITH_GAPS'
    summary['finished_at'] = datetime.now(timezone.utc).isoformat()
    store('summary.json', summary)
    return sanitize(files, secrets)


def emit_bundle(files):
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            archive.writestr(name, raw)
    print('B2_EVIDENCE_BEGIN')
    print(base64.b64encode(buffer.getvalue()).decode('ascii'))
    print('B2_EVIDENCE_END')


def run_from_ssh(settings, sources):
    sys.dont_write_bytecode = True
    with redirect_stdout(StringIO()):
        files = collect(settings, sources)
    emit_bundle(files)
