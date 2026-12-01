"""Run from a normal terminal to collect existing B16 services through one SSH login.

Uses installed OpenSSH and Python standard libraries. SSH owns the password
prompt; no password argument, password file or custom authentication is used.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {'observability': 'labs/e11e12/observability.py',
           'observability_evidence': 'scripts/observability_evidence.py',
           'collect_observability': 'scripts/collect_observability.py'}
DEPLOY_ASSETS = ('labs/e11e12/observability.py', 'labs/e13e14/b2_service.py',
                 'labs/e13e14/compose.b2-observability.yaml', 'labs/e13e14/b2_verify_project.py',
                 'monitoring/server-e13e14/dashboard.json')


def build_command(host, repository, project, job=None, source_only=False, deploy=False):
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*', host):
        raise ValueError('Use user@hostname without shell options')
    remote = PurePosixPath(repository)
    if not remote.is_absolute() or '..' in remote.parts or '\\' in repository:
        raise ValueError('Remote repository must be an absolute Linux path')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', project):
        raise ValueError('Invalid Compose project name')
    sources = {name: (ROOT / relative).read_bytes().decode('utf-8') for name, relative in SOURCES.items()}
    settings = {'repository': repository, 'project': project, 'job': job, 'source_only': source_only}
    worker = (ROOT / 'scripts/b2_ssh_worker.py').read_bytes().decode('utf-8')
    extra_paths = []
    if deploy:
        if source_only or job:
            raise ValueError('--deploy-b2 cannot be combined with --source-only or --job')
        assets = {relative: (ROOT / relative).read_bytes().decode('utf-8') for relative in DEPLOY_ASSETS}
        profile = json.loads((ROOT / 'monitoring/server-e13e14/profile.json').read_bytes())
        if (host, repository, project) != (profile['host'], profile['repository'], profile['project']):
            raise ValueError('Deployment is limited to the inspected B16 server and project')
        deployment = (ROOT / 'scripts/b2_deploy_worker.py').read_bytes().decode('utf-8')
        program = worker + '\n' + deployment + '\nrun_deployment_from_ssh(' + ', '.join(
            [repr(settings), repr(sources), repr(assets), repr(profile), 'collect', 'sanitize', 'emit_bundle']) + ')\n'
        extra_paths = [*DEPLOY_ASSETS, 'scripts/b2_deploy_worker.py', 'monitoring/server-e13e14/profile.json']
    else:
        program = worker + '\nrun_from_ssh(' + repr(settings) + ', ' + repr(sources) + ')\n'
    compile(program, '<B2 SSH worker>', 'exec')
    # SSH reads its password from the terminal. Only the reviewed program is
    # streamed on stdin, avoiding Windows command-line length limits.
    remote_command = 'python3 -B -'
    argv = ['ssh', '-T', '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
            '-o', 'ConnectTimeout=10', '-o', 'ConnectionAttempts=1',
            '-o', 'NumberOfPasswordPrompts=1', '-o', 'ServerAliveInterval=15',
            '-o', 'ServerAliveCountMax=3', host, remote_command]
    return argv, {relative: hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
                  for relative in [*SOURCES.values(), 'scripts/b2_ssh_worker.py', 'scripts/collect_b2_ssh.py', *extra_paths]}, program.encode('utf-8')


def unpack(raw, destination):
    start, end = b'B2_EVIDENCE_BEGIN\n', b'\nB2_EVIDENCE_END'
    normalized = raw.replace(b'\r\n', b'\n')
    if normalized.count(start) != 1 or normalized.count(end) != 1:
        raise ValueError('SSH did not return one complete evidence bundle')
    encoded = normalized.split(start, 1)[1].split(end, 1)[0]
    archive_bytes = base64.b64decode(encoded.strip(), validate=True)
    if len(archive_bytes) > 64 * 1024 * 1024:
        raise ValueError('Evidence archive is too large')
    with zipfile.ZipFile(BytesIO(archive_bytes)) as archive:
        entries = archive.infolist()
        if len(entries) > 256 or sum(item.file_size for item in entries) > 64 * 1024 * 1024:
            raise ValueError('Evidence exceeds the file or expanded-size limit')
        names = [item.filename for item in entries]
        if len(names) != len({name.casefold() for name in names}):
            raise ValueError('Duplicate evidence path')
        for name in names:
            path = PurePosixPath(name)
            if (not path.parts or path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name
                    or str(path) != name or any(part.endswith((' ', '.')) for part in path.parts)):
                raise ValueError('Unsafe evidence path')
        if 'summary.json' not in names or 'evidence-manifest.json' not in names:
            raise ValueError('Missing evidence summary or hashes')
        manifest = json.loads(archive.read('evidence-manifest.json'))
        if set(manifest) != set(names) - {'evidence-manifest.json'}:
            raise ValueError('Evidence manifest does not cover every file')
        contents = {name: archive.read(name) for name in names}
        for name, item in manifest.items():
            if hashlib.sha256(contents[name]).hexdigest() != item['saved_sha256']:
                raise ValueError('Evidence hash mismatch: ' + name)
        summary = json.loads(contents['summary.json'])
        if summary.get('acceptance_passed') is not False:
            raise ValueError('SSH collection cannot claim all course acceptance obligations passed')
        for name, content in contents.items():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
    return summary, archive_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default='root@47.97.103.111')
    parser.add_argument('--remote-repo', default='/root/241880555/DevOps-G16')
    parser.add_argument('--project', default='e13e14')
    parser.add_argument('--job', help='Optional actual job_id; otherwise choose the latest complete logged job')
    parser.add_argument('--source-only', action='store_true', help='Read the existing runtime source and run inventory before preparing a compatible patch')
    parser.add_argument('--deploy-b2', action='store_true', help='Apply the inspected B2 entry/dashboard and run a fresh real verification job')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--check', action='store_true', help='Validate the local worker; do not connect or create evidence')
    args = parser.parse_args()
    try:
        command, source_hashes, program = build_command(args.host, args.remote_repo, args.project, args.job, args.source_only, args.deploy_b2)
        if args.check:
            print(json.dumps({'status': 'CHECKED_ONLY', 'host': args.host, 'project': args.project,
                              'remote_repository': args.remote_repo, 'deployment_requested': args.deploy_b2,
                              'program_bytes': len(program), 'source_sha256': source_hashes}, indent=2))
            return 0
        out = (args.out or ROOT / 'evidence/microservices/B2-241880543' /
               ('ssh-live-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))).resolve()
        if out.exists() or not out.is_relative_to(ROOT):
            raise ValueError('Use a fresh output directory inside the repository')
        out.mkdir(parents=True)
        print('Connecting to ' + args.host + '. Enter the SSH password in this terminal if prompted.', flush=True)
        # OpenSSH uses the terminal for authentication; stdin carries code only.
        result = subprocess.run(command, input=program, stdout=subprocess.PIPE, timeout=1000 if args.deploy_b2 else 600)
        if result.returncode:
            (out / 'connection-failure.json').write_text(json.dumps({'status': 'SSH_FAILED',
                'exit_code': result.returncode, 'host': args.host, 'remote_repository': args.remote_repo,
                'acceptance_passed': False}, indent=2) + '\n', encoding='utf-8')
            raise ValueError('SSH exited ' + str(result.returncode) + '; inspect the terminal message')
        summary, archive = unpack(result.stdout, out)
        (out / 'server-evidence.zip').write_bytes(archive)
        (out / 'transport.json').write_text(json.dumps({'host': args.host, 'remote_repository': args.remote_repo,
            'compose_project': args.project, 'ssh_exit_code': 0, 'source_sha256': source_hashes,
            'archive_sha256': hashlib.sha256(archive).hexdigest(),
            'deployment_requested': args.deploy_b2,
            'note': ('See deployment/deployment.json for the actual deployment and verification results.' if args.deploy_b2 else
                     'This collector did not deploy, restart, change configuration or run a business task.')}, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'status': summary['status'], 'out': str(out), 'job_id': summary.get('job_id'),
            'automated_checks_passed': summary.get('automated_checks_passed'), 'acceptance_passed': False,
            'failed_checks': [name for name, passed in summary['checks'].items() if not passed],
            'pending': summary['pending']}, ensure_ascii=False, indent=2))
        return 0 if args.source_only or summary.get('automated_checks_passed') else 2
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print('B2 collection: ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
