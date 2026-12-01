"""Server-side B2 deployment, invoked through the reviewed SSH launcher.

Original B1 service/orchestrator/Compose files are hash-checked and retained.
Only the four business entry commands are changed through an additional file.
"""
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time
import uuid
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DEPLOY_ROLES = ('draft', 'buildchecker', 'echecker', 'mdfixer')
DEPLOY_PORTS = {'draft': 18083, 'buildchecker': 18081, 'echecker': 18082, 'mdfixer': 18084}
STAGE_ORDER = ('draft', 'full-check', 'incremental-check', 'repair', 'recheck')
REQUEST_KEYS = ('repo', 'candidate', 'base', 'target', 'expected_output', 'profile', 'project_path', 'build_timeout')


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_baseline(repository, profile):
    for relative, expected in profile['original_files_sha256'].items():
        path = repository / relative
        if not path.is_file() or path.is_symlink() or file_sha(path) != expected:
            raise ValueError('B1 source changed since inspection: ' + relative)


def select_successful_request(repository, preferred, inspect_request=None):
    choices = []
    for folder in (repository / 'work').glob('e14*'):
        if not folder.is_dir() or folder.is_symlink():
            continue
        try:
            result = json.loads((folder / 'result.json').read_bytes())
            request = json.loads((folder / 'request.json').read_bytes())
            if (result.get('schema_version') != 'e14-compose-1' or result.get('status') != 'SUCCEEDED' or
                    tuple(stage['name'] for stage in result['stages']) != STAGE_ORDER or
                    not all(key in request for key in ('repo', 'candidate', 'base', 'target')) or
                    not all(re.fullmatch('[0-9a-f]{40}', request[key]) for key in ('base', 'target'))):
                continue
            selected = {key: request[key] for key in REQUEST_KEYS if key in request}
            if inspect_request is not None:
                selected = inspect_request(folder, selected)
                if selected is None:
                    continue
            score = (folder == repository / preferred, selected.get('profile') is True,
                     'real' in folder.name, (folder / 'result.json').stat().st_mtime)
            choices.append((score, folder, selected))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    if not choices:
        raise ValueError('No existing successful five-stage request is available for the B2 verification run')
    _, folder, selected = max(choices, key=lambda item: item[0])
    return folder, selected


def compatible_request(request, trees, metadata, filename='e12-profile.json'):
    """Use a declared profile or a genuinely compatible legacy C layout."""
    prefix = request.get('project_path', '')
    if not isinstance(prefix, str) or (prefix and (PurePosixPath(prefix).is_absolute() or
                   '..' in PurePosixPath(prefix).parts or '\\' in prefix)):
        return None
    prefix = prefix.strip('/')
    scoped = {}
    for revision, names in trees.items():
        scoped[revision] = {PurePosixPath(name).name for name in names
                            if str(PurePosixPath(name).parent) == (prefix or '.')}
    if set(scoped) != {'base', 'target'} or not isinstance(request.get('profile', False), bool):
        return None
    if not request.get('profile') and all({name for name in names if name.endswith('.c')} ==
            {'main.c', 'helper.c'} and {'config.h', 'Makefile'}.issubset(names) for names in scoped.values()):
        return dict(request), None, {'input_kind': 'TEACHING_COMPATIBLE', 'profile_source': None}
    required = {'targets', 'clean_target', 'build_target', 'test_target', 'program', 'expected_output', 'header_change'}
    for origin, raw in metadata:
        try:
            config = json.loads(raw)
            if not isinstance(config, dict) or set(config) - {'schema_version'} != required:
                continue
            if config.get('schema_version', 'e12-project-1') != 'e12-project-1':
                continue
            target_sources = config['targets']
            if not isinstance(target_sources, dict) or len(target_sources) < 2:
                continue
            if not all(isinstance(name, str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]*\\.c', name)
                       for name in target_sources.values()):
                continue
            if not all(set(target_sources.values()).issubset(names) and 'Makefile' in names for names in scoped.values()):
                continue
            if request.get('expected_output', config['expected_output']) != config['expected_output']:
                continue
            if config['header_change']['file'] not in scoped['target']:
                continue
            selected = dict(request, profile=True)
            return selected, raw, {'input_kind': 'DECLARED_PROJECT_PROFILE', 'profile_source': origin,
                    'profile_filename': filename, 'profile_sha256': hashlib.sha256(raw).hexdigest(),
                    'profile_flag_added': request.get('profile') is not True}
        except (ValueError, KeyError, TypeError):
            continue
    return None


def course_path(repository, value):
    if not isinstance(value, str) or not value.startswith('/course/'):
        raise ValueError('Expected a /course input or artifact path')
    path = (repository / value[len('/course/'):]).resolve()
    if not path.is_relative_to(repository.resolve()):
        raise ValueError('Artifact path escapes the repository')
    return path


def inspect_verification_request(repository, folder, request, git_read):
    """Match existing configuration to the exact input commits, without editing inputs."""
    input_repo = course_path(repository, request['repo'])
    candidate = course_path(repository, request['candidate'])
    if (not input_repo.is_relative_to(repository / 'data') or not candidate.is_relative_to(repository / 'data')
            or not input_repo.is_dir() or candidate.is_symlink() or not candidate.is_file()):
        return None
    prefix = request.get('project_path', '')
    if not isinstance(prefix, str) or (prefix and (PurePosixPath(prefix).is_absolute() or
            '..' in PurePosixPath(prefix).parts or '\\' in prefix)):
        return None
    filename = (prefix + '/' if prefix else '') + 'e12-profile.json'
    trees, metadata = {}, []
    for revision in ('target', 'base'):
        raw = git_read(input_repo, ['ls-tree', '-r', '--name-only', request[revision]])
        if raw is None:
            return None
        trees[revision] = raw.decode('utf-8').splitlines()
        declared = git_read(input_repo, ['show', request[revision] + ':' + filename])
        if declared and len(declared) <= 65536:
            metadata.append(('git:' + request[revision] + ':' + filename, declared))

    def add_file(path):
        if (not path.is_symlink() and path.is_file() and path.stat().st_size <= 65536
                and path.resolve().is_relative_to(repository)):
            metadata.append((str(path), path.read_bytes()))

    add_file(input_repo / filename)
    add_file(folder / 'target-project' / filename)
    add_file(folder / 'project-profile.json')
    # Native E13 saves a verbatim copy of the declared profile. Reuse it only
    # when its request and result bind it to this exact repository/commit pair.
    for sibling in (repository / 'work').glob('e13*'):
        try:
            old = json.loads((sibling / 'request.json').read_bytes())
            result = json.loads((sibling / 'result.json').read_bytes())
            old_repo = old.get('repo')
            old_path = course_path(repository, old_repo) if str(old_repo).startswith('/course/') else Path(old_repo).resolve()
            if (old_path == input_repo and old.get('project_path', '') == prefix and
                    result.get('base_commit') == request['base'] and result.get('target_commit') == request['target']):
                add_file(sibling / 'project-profile.json')
        except (OSError, ValueError, TypeError):
            continue
    return compatible_request(request, trees, metadata)


def dashboard_signature(dashboard):
    return {'title': dashboard.get('title'), 'uid': dashboard.get('uid'), 'panels': [
        {'id': panel.get('id'), 'type': panel.get('type'), 'title': panel.get('title'),
         'datasource': panel.get('datasource'),
         'targets': [{'expr': target.get('expr'), 'legendFormat': target.get('legendFormat')}
                     for target in panel.get('targets', [])]} for panel in dashboard.get('panels', [])]}


def verification_command(repository, image, request_file=None, output=None, safe_repo=None, profile_source=None):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
        raise ValueError('Verification must use the existing immutable runtime image')
    command = ['docker', 'run', '--rm', '--network', 'host', '--user', '0:0',
               '--workdir', '/course', '--volume', str(repository) + ':/course',
               '--env', 'PYTHONPATH=/course/labs/e8e10:/course/labs/e11e12:/course/labs/e11e12/vendor:/app',
               '--env', 'PYTHONDONTWRITEBYTECODE=1']
    if safe_repo:
        command += ['--env', 'GIT_CONFIG_COUNT=1', '--env', 'GIT_CONFIG_KEY_0=safe.directory',
                    '--env', 'GIT_CONFIG_VALUE_0=' + safe_repo]
    script = 'orchestrate.py' if request_file is None else 'b2_verify_project.py'
    command += ['--entrypoint', 'python3', image, '-B', 'labs/e13e14/' + script]
    if request_file is None:
        return command + ['--help']
    command += ['--request', '/course/' + request_file.relative_to(repository).as_posix(),
                '--out', '/course/' + output.relative_to(repository).as_posix()]
    if profile_source:
        command += ['--profile-source', '/course/' + profile_source.relative_to(repository).as_posix()]
    return command


def install_dashboard(dashboard, request):
    uid = dashboard['uid']
    status, existing = request('GET', '/api/dashboards/uid/' + uid)
    if status == 200:
        if dashboard_signature(existing['dashboard']) != dashboard_signature(dashboard):
            raise ValueError('A different dashboard already uses the dedicated B2 UID')
        return {'status': 'ALREADY_PRESENT', 'uid': uid}
    if status != 404:
        raise ValueError('Grafana dashboard preflight HTTP ' + str(status))
    for version in ('v1', 'v1beta1'):
        base = '/apis/dashboard.grafana.app/' + version + '/namespaces/default/dashboards'
        status, _ = request('GET', base + '?limit=1')
        if status == 404:
            continue
        if status != 200:
            raise ValueError('Grafana API discovery HTTP ' + str(status))
        spec = {key: value for key, value in dashboard.items() if key not in ('id', 'uid', 'version')}
        status, result = request('POST', base, {'apiVersion': 'dashboard.grafana.app/' + version,
                'kind': 'Dashboard', 'metadata': {'name': uid}, 'spec': spec})
        if status not in (200, 201):
            raise ValueError('Grafana dashboard create HTTP ' + str(status))
        return {'status': 'CREATED', 'uid': uid, 'api': base, 'response': result}
    status, result = request('POST', '/api/dashboards/db', {'dashboard': dashboard, 'overwrite': False,
                            'message': 'B2 phase metrics and four-service monitoring'})
    if status not in (200, 201):
        raise ValueError('Grafana legacy dashboard create HTTP ' + str(status))
    return {'status': 'CREATED', 'uid': uid, 'api': '/api/dashboards/db', 'response': result}


def audit_project_run(repository, output):
    result = json.loads((output / 'result.json').read_bytes())
    if result.get('status') != 'SUCCEEDED' or tuple(row['name'] for row in result['stages']) != STAGE_ORDER:
        raise ValueError('The actual five-stage verification did not succeed')
    job, trace, target = result['job_id'], result['trace_id'], result['target_commit']
    for row in result['stages']:
        path = output / (row['name'] + '.json')
        envelope = json.loads(path.read_bytes())
        if (file_sha(path) != row['artifact']['sha256'] or envelope['job_id'] != job or
                envelope['trace_id'] != trace or envelope['status'] != 'SUCCEEDED'):
            raise ValueError('Five-stage artifact identity or hash mismatch')
    increment = json.loads((output / 'incremental/incremental-check.json').read_bytes())
    if (increment['commit'] != target or increment['data']['commit'] != target or
            increment['job_id'] != job or increment['trace_id'] != trace):
        raise ValueError('MDFixer input is not the current target report')
    repair = json.loads((output / 'repair.json').read_bytes())['data']
    patch = course_path(repository, repair['patch'])
    validation = repair['validation']
    if file_sha(patch) != repair['sha256'] or validation.get('accepted') is not True:
        raise ValueError('MDFixer patch or validation mismatch')
    recheck = json.loads((output / 'recheck.json').read_bytes())['data']
    if recheck['remaining_missing'] != 0:
        raise ValueError('Missing dependencies remain after repair')
    return {'job_id': job, 'trace_id': trace, 'target_commit': target,
            'patch_sha256': repair['sha256'], 'validation': validation,
            'remaining_missing': 0,
            'draft_image_handoff': 'not independently established by this E14 observability verification'}


def deploy_and_verify(settings, sources, assets, profile, collect_fn, sanitize_fn):
    repository = Path(settings['repository']).resolve()
    files, secrets = {}, []
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'status': 'PREFLIGHT',
              'original_b1_files_changed': False, 'acceptance_passed': False}
    output = None
    selected_job = None

    def store(name, value):
        files['deployment/' + name] = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()

    def progress(message):
        print('B2: ' + message, file=sys.stderr, flush=True)

    def command(name, argv, env=None, timeout=120, record=True):
        result = subprocess.run(argv, cwd=repository, env=env, capture_output=True, timeout=timeout)
        if record:
            files['deployment/' + name + '.stdout.log'] = result.stdout
            files['deployment/' + name + '.stderr.log'] = result.stderr
            store(name + '.json', {'argv': argv, 'exit_code': result.returncode})
        if result.returncode:
            raise ValueError(name + ' exited ' + str(result.returncode))
        return result.stdout

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def http(url, method='GET', body=None, auth=None, timeout=5):
        headers = {'Content-Type': 'application/json'}
        if auth:
            headers['Authorization'] = auth
        raw = None if body is None else json.dumps(body).encode()
        try:
            with opener.open(Request(url, data=raw, method=method, headers=headers), timeout=timeout) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            raw = error.read()
            try:
                data = json.loads(raw)
            except ValueError:
                data = {'body_sha256': hashlib.sha256(raw).hexdigest()}
            return error.code, data

    try:
        progress('checking the existing source and idle services')
        validate_baseline(repository, profile)
        head = command('source-before', ['git', '-C', str(repository), 'rev-parse', 'HEAD']).decode().strip()
        if head != profile['source_commit']:
            raise ValueError('B1 HEAD changed after source inspection')
        ids = command('container-list', ['docker', 'ps', '--filter',
                      'label=com.docker.compose.project=' + settings['project'], '--format', '{{.ID}}']).decode().split()
        inspected = json.loads(command('inspect', ['docker', 'inspect', *ids], record=False))
        by_role = {(item['Config'].get('Labels') or {}).get('com.docker.compose.service'): item for item in inspected}
        if not all(role in by_role for role in (*DEPLOY_ROLES, 'prometheus', 'grafana')):
            raise ValueError('The expected six running containers are not available')
        for role in DEPLOY_ROLES:
            item = by_role[role]
            allowed_commands = (['python3', 'labs/e13e14/service.py'], ['python3', '-B', 'labs/e13e14/b2_service.py'])
            if item['Config']['Cmd'] not in allowed_commands:
                raise ValueError('Unexpected existing entry command for ' + role)
            mounts = item.get('Mounts', [])
            if not any(row.get('Destination') == '/course' and Path(row['Source']).resolve() == repository for row in mounts):
                raise ValueError('Business container does not mount the inspected repository')
            health_status, health = http('http://127.0.0.1:' + str(DEPLOY_PORTS[role]) + '/health', timeout=2)
            if health_status != 200 or health.get('role') != role:
                raise ValueError('Service is not idle/healthy: ' + role)
        images = {by_role[role]['Image'] for role in DEPLOY_ROLES}
        if len(images) != 1:
            raise ValueError('Business containers do not use one existing runtime image')
        import os
        environment = os.environ.copy()
        environment.update(E14_ROOT=str(repository), E14_IMAGE=next(iter(images)))
        grafana_env = dict(value.split('=', 1) for value in by_role['grafana']['Config'].get('Env', []) if '=' in value)
        password = grafana_env.get('GF_SECURITY_ADMIN_PASSWORD')
        if not password:
            raise ValueError('Existing Grafana API credentials are unavailable')
        encoded = base64.b64encode((grafana_env.get('GF_SECURITY_ADMIN_USER', 'admin') + ':' + password).encode()).decode()
        auth = 'Basic ' + encoded
        secrets.extend([password, encoded, auth])
        environment['E14_GRAFANA_ADMIN_PASSWORD'] = password
        for role in DEPLOY_ROLES:
            binding = by_role[role]['NetworkSettings']['Ports']['8080/tcp']
            if len(binding) != 1 or binding[0]['HostIp'] != '127.0.0.1' or int(binding[0]['HostPort']) != DEPLOY_PORTS[role]:
                raise ValueError('Business port binding differs from the inspected loopback port')
            environment['E14_' + role.upper() + '_PORT'] = binding[0]['HostPort']
        inspected_requests, rejected_requests = {}, []

        def git_read(path, arguments):
            run = subprocess.run(['git', '--no-optional-locks', '-C', str(path), *arguments],
                                 capture_output=True, timeout=30)
            return run.stdout if run.returncode == 0 else None

        def inspect_request(folder, value):
            inspected = inspect_verification_request(repository, folder, value, git_read)
            if inspected is None:
                rejected_requests.append({'directory': str(folder), 'reason': 'No compatible existing layout/profile for the pinned inputs'})
                return None
            selected, metadata, context = inspected
            inspected_requests[str(folder)] = (metadata, context)
            return selected

        source_run, request = select_successful_request(repository, profile['preferred_successful_run'], inspect_request)
        profile_bytes, project_context = inspected_requests[str(source_run)]
        store('request-selection.json', {'selected': str(source_run), 'context': project_context,
              'original_request_sha256': file_sha(source_run / 'request.json'), 'rejected': rejected_requests})
        input_repo, candidate = (course_path(repository, request[key]) for key in ('repo', 'candidate'))
        if not input_repo.is_relative_to(repository / 'data') or not candidate.is_relative_to(repository / 'data'):
            raise ValueError('Verification inputs must be existing data/ inputs')
        before = {'head': command('input-head-before', ['git', '-C', str(input_repo), 'rev-parse', 'HEAD']).decode().strip(),
                  'status': command('input-status-before', ['git', '--no-optional-locks', '-C', str(input_repo), 'status', '--porcelain']).decode(),
                  'candidate_sha256': file_sha(candidate)}
        for revision in ('base', 'target'):
            command('verify-' + revision, ['git', '-C', str(input_repo), 'cat-file', '-e', request[revision] + '^{commit}'])
        command('verification-environment-check', verification_command(repository, next(iter(images)),
                safe_repo=request['repo']), timeout=45)
        dashboard = json.loads(assets['monitoring/server-e13e14/dashboard.json'])
        datasource_status, datasource = http('http://127.0.0.1:13000/api/datasources/uid/' + profile['datasource_uid'], auth=auth)
        if datasource_status != 200 or datasource.get('url') != 'http://prometheus:9090':
            raise ValueError('The inspected Grafana datasource changed')
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        work = repository / 'work' / ('b2-observability-deploy-' + stamp)
        work.mkdir(parents=True)
        output = repository / 'work' / ('b2-observability-job-' + stamp)
        entry_paths = ('labs/e11e12/observability.py', 'labs/e13e14/b2_service.py',
                       'labs/e13e14/compose.b2-observability.yaml', 'labs/e13e14/b2_verify_project.py')
        for relative in entry_paths:
            path = repository / relative
            if path.exists() and path.read_bytes() != assets[relative].encode():
                raise ValueError('An existing file differs from the B2 asset: ' + relative)
        previous = {'services': {role: {'command': by_role[role]['Config']['Cmd']} for role in DEPLOY_ROLES}}
        rollback = work / 'restore-commands.json'
        rollback.write_bytes((json.dumps(previous, indent=2) + '\n').encode())
        for relative in entry_paths:
            path = repository / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(assets[relative].encode())
        base = ['docker', 'compose', '--project-name', settings['project'], '-f', str(repository / 'labs/e13e14/compose.yaml')]
        deployed = base + ['-f', str(repository / 'labs/e13e14/compose.b2-observability.yaml')]
        command('compose-config', deployed + ['config', '--quiet'], environment)
        already_active = all(by_role[role]['Config']['Cmd'] == ['python3', '-B', 'labs/e13e14/b2_service.py'] for role in DEPLOY_ROLES)
        report.update(status='INSTALLING', source_successful_run=str(source_run), request=request,
                      project_context=project_context, business_entry_already_active=already_active,
                      installed_sha256={relative: file_sha(repository / relative) for relative in entry_paths},
                      original_image_id=next(iter(images)), verification_runner_image=next(iter(images)),
                      deployment_directory=str(work), verification_directory=str(output))
        progress('retaining the active B2 services' if already_active else 'activating the observed entry for the four business services')
        try:
            if not already_active:
                command('compose-up', deployed + ['up', '-d', '--no-deps', '--no-build', *DEPLOY_ROLES], environment)
            deadline = time.monotonic() + 60
            while True:
                healthy = []
                for role in DEPLOY_ROLES:
                    try:
                        healthy.append(http('http://127.0.0.1:' + str(DEPLOY_PORTS[role]) + '/health', timeout=2)[0] == 200)
                    except OSError:
                        healthy.append(False)
                if all(healthy):
                    break
                if time.monotonic() >= deadline:
                    raise ValueError('Instrumented services did not become healthy')
                time.sleep(2)
            new_ids = command('container-list-after', ['docker', 'ps', '--filter',
                              'label=com.docker.compose.project=' + settings['project'], '--format', '{{.ID}}']).decode().split()
            after_items = json.loads(command('inspect-after', ['docker', 'inspect', *new_ids], record=False))
            after_roles = {(item['Config'].get('Labels') or {}).get('com.docker.compose.service'): item for item in after_items}
            if any(after_roles.get(role, {}).get('Image') != next(iter(images)) for role in DEPLOY_ROLES):
                raise ValueError('A business container did not retain the original immutable image')
            if any(after_roles.get(role, {}).get('Id') != by_role[role]['Id'] for role in ('prometheus', 'grafana')):
                raise ValueError('A monitoring container changed during the business entry deployment')
            report['container_switch'] = {role: {'before_id': by_role[role]['Id'], 'after_id': after_roles[role]['Id'],
                                                'image_id': after_roles[role]['Image'], 'command': after_roles[role]['Config']['Cmd']}
                                          for role in DEPLOY_ROLES}
        except Exception:
            report['rollback_attempted'] = True
            command('restore-commands', base + ['-f', str(rollback), 'up', '-d', '--no-deps', '--no-build', *DEPLOY_ROLES], environment)
            report['rollback_completed'] = True
            raise
        progress('creating the dedicated B2 dashboard')
        report['dashboard'] = install_dashboard(dashboard, lambda method, path, body=None:
                http('http://127.0.0.1:13000' + path, method, body, auth, 10))
        # One scrape observes zero series before the actual verification calls.
        time.sleep(6)
        request_file = work / 'request.json'
        request_file.write_bytes((json.dumps(request, ensure_ascii=False, indent=2) + '\n').encode())
        profile_source = None
        if profile_bytes is not None:
            profile_source = work / 'e12-profile.json'
            profile_source.write_bytes(profile_bytes)
            files['deployment/declared-project-profile.json'] = profile_bytes
        progress('verifying the selected ' + project_context['input_kind'] + ' five-stage request in a fresh work directory')
        command('verification-run', verification_command(repository, next(iter(images)), request_file, output,
                request['repo'], profile_source), timeout=780)
        report['project_review'] = audit_project_run(repository, output)
        selected_job = report['project_review']['job_id']
        after = {'head': command('input-head-after', ['git', '-C', str(input_repo), 'rev-parse', 'HEAD']).decode().strip(),
                 'status': command('input-status-after', ['git', '--no-optional-locks', '-C', str(input_repo), 'status', '--porcelain']).decode(),
                 'candidate_sha256': file_sha(candidate)}
        store('source-input-preservation.json', {'before': before, 'after': after, 'unchanged': before == after})
        if before != after:
            raise ValueError('Original verification inputs changed')
        # A real identity rejection exercises the failure counter without a
        # service outage or attempting a patch on the successful snapshot.
        increment_path = output / 'incremental/incremental-check.json'
        target_project = output / 'target-project'
        if request.get('project_path'):
            target_project = target_project / request['project_path']
        target_makefile = target_project / 'Makefile'
        makefile_before = file_sha(target_makefile)
        negative = {'project': '/course/' + target_project.relative_to(repository).as_posix(),
                    'out': '/course/' + work.relative_to(repository).as_posix() + '/rejected-identity',
                    'report': '/course/' + increment_path.relative_to(repository).as_posix(),
                    'report_sha256': file_sha(increment_path), 'target_commit': report['project_review']['target_commit'],
                    'job_id': 'job-' + uuid.uuid4().hex, 'trace_id': 'trace-' + uuid.uuid4().hex,
                    'stage': 'repair', 'retry_count': 0, 'profile': request.get('profile', False),
                    'profile_project': '/course/' + target_project.relative_to(repository).as_posix()}
        status, rejection = http('http://127.0.0.1:18084/v1/run', 'POST', negative, timeout=10)
        report['negative_probe'] = {'job_id': negative['job_id'], 'trace_id': negative['trace_id'],
              'http_status': status, 'response': rejection, 'makefile_unchanged': file_sha(target_makefile) == makefile_before,
              'output_created': (work / 'rejected-identity').exists(),
              'scope': 'MDFixer report identity rejection, not the B3 service-stop fault experiment'}
        if (status != 422 or rejection.get('error_code') != 'REPORT_IDENTITY_MISMATCH' or
                not report['negative_probe']['makefile_unchanged'] or report['negative_probe']['output_created']):
            raise ValueError('MDFixer identity rejection did not preserve the successful snapshot')
        validate_baseline(repository, profile)
        report.update(status='DEPLOYED_AND_VERIFIED', finished_at=datetime.now(timezone.utc).isoformat())
        progress('collecting the live metrics, dashboard and job trace')
        time.sleep(10)
    except Exception as error:
        report.update(status='FAILED', error_type=type(error).__name__, error=str(error),
                      finished_at=datetime.now(timezone.utc).isoformat())
        progress('deployment/verification stopped: ' + type(error).__name__ + ': ' + str(error))
    finally:
        if output and output.is_dir():
            selected_paths = ['request.json', 'result.json', 'b2-profile-provenance.json', *(name + '.json' for name in STAGE_ORDER),
                              'incremental/incremental-check.json', 'repair-work/candidate.patch',
                              'repair-work/repair-plan.json', 'final-full/findings.json']
            for relative in selected_paths:
                path = output / relative
                if path.is_file() and path.stat().st_size < 4 * 1024 * 1024:
                    files['project/' + relative] = path.read_bytes()
        store('deployment.json', report)
    collection_settings = dict(settings, source_only=False, job=selected_job)
    collected = collect_fn(collection_settings, sources)
    original_manifest = json.loads(collected.pop('evidence-manifest.json'))
    collected.update(files)
    summary = json.loads(collected['summary.json'])
    summary['deployment'] = {'status': report['status'], 'verification_directory': report.get('verification_directory'),
                             'project_review': report.get('project_review'), 'negative_probe': report.get('negative_probe')}
    if report['status'] != 'DEPLOYED_AND_VERIFIED':
        summary.update(status='COLLECTED_WITH_GAPS', automated_checks_passed=False)
    collected['summary.json'] = (json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode()
    clean = sanitize_fn(collected, secrets)
    final_manifest = json.loads(clean['evidence-manifest.json'])
    for name, item in original_manifest.items():
        if name != 'summary.json' and item.get('redacted') and name in final_manifest:
            final_manifest[name]['original_sha256'] = item['original_sha256']
            final_manifest[name]['redacted'] = True
    clean['evidence-manifest.json'] = (json.dumps(final_manifest, indent=2) + '\n').encode()
    return clean


def run_deployment_from_ssh(settings, sources, assets, profile, collect_fn, sanitize_fn, emit_fn):
    sys.dont_write_bytecode = True
    files = deploy_and_verify(settings, sources, assets, profile, collect_fn, sanitize_fn)
    emit_fn(files)
