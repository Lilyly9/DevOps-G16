"""Publish the reviewed B2 snapshot from a normal user terminal.

--check is read-only with respect to Git. The default creates a feature branch,
stages only snapshot files, commits, pushes without force, and checks the remote
SHA. Refuses changed source bytes, unrelated edits, or an unexpected base.
--pr also creates/reuses a draft PR and observes actual CI for the pushed SHA.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
BRANCH = 'student/241880543/final-observability'
REMOTE = 'https://github.com/Lilyly9/DevOps-G16.git'
TITLE = 'feat(B2): add final observability and course verification'
MANIFEST = 'scripts/publish_b2_manifest.json'
REPOSITORY = 'Lilyly9/DevOps-G16'
API_ROOT = '/repos/' + REPOSITORY
PR_BODY = 'docs/students/241880543/final/PR_BODY.md'
B2_WORKFLOW = 'B2 MDFixer and observability contracts'


def git(*args, allowed=(0,)):
    result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True, timeout=180)
    if result.returncode not in allowed:
        raise RuntimeError(result.stderr.decode('utf-8', errors='replace').strip()
                           or f'Git exited {result.returncode}')
    return result.stdout.decode('utf-8', errors='replace').strip()


def names(*args):
    raw = subprocess.check_output(['git', *args, '-z'], cwd=ROOT)
    return {name.decode('utf-8') for name in raw.split(b'\0') if name}


def require(value, message):
    if not value:
        raise ValueError(message)


def github_requester():
    """Reuse Git's existing login in memory; never print or save credentials."""
    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        environment = dict(os.environ, GIT_TERMINAL_PROMPT='0')
        result = subprocess.run(['git', 'credential', 'fill'], cwd=ROOT, env=environment,
            input=b'protocol=https\nhost=github.com\n\n', capture_output=True, timeout=60)
        require(result.returncode == 0, 'GitHub API login unavailable through the existing Git credential helper')
        credential = dict(line.split('=', 1) for line in result.stdout.decode().splitlines() if '=' in line)
        token = credential.get('password')
    require(bool(token), 'GitHub API credentials are unavailable; the verified push is retained')

    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    opener = build_opener(NoRedirect())

    def request(method, path, body=None):
        require(method in ('GET', 'POST') and (path == API_ROOT or path.startswith(API_ROOT + '/')),
                'GitHub request is outside the reviewed repository')
        headers = {'Accept': 'application/vnd.github+json', 'Authorization': 'Bearer ' + token,
                   'X-GitHub-Api-Version': '2026-03-10', 'User-Agent': 'DevOps-G16-B2-publisher',
                   'Content-Type': 'application/json'}
        payload = None if body is None else json.dumps(body, ensure_ascii=False).encode()
        try:
            with opener.open(Request('https://api.github.com' + path, data=payload,
                                     headers=headers, method=method), timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            raise RuntimeError('GitHub API HTTP ' + str(error.code) + '; no credentials or response body saved') from None
        except URLError:
            raise RuntimeError('GitHub API connection failed; the verified Git push is retained') from None
    return request


def ensure_pull_request(commit, body, request):
    """Create a draft for the verified branch, or retain its existing PR unchanged."""
    metadata = request('GET', API_ROOT)
    base = metadata['default_branch']
    require(base != BRANCH and metadata.get('full_name', '').lower() == REPOSITORY.lower(),
            'GitHub repository identity or base branch differs')
    remote = request('GET', API_ROOT + '/git/ref/heads/' + quote(BRANCH, safe='/'))
    require(remote['object']['sha'] == commit, 'Remote branch changed before PR creation')
    query = urlencode({'state': 'open', 'head': REPOSITORY.split('/')[0] + ':' + BRANCH, 'base': base})
    existing = request('GET', API_ROOT + '/pulls?' + query)
    require(isinstance(existing, list) and len(existing) <= 1, 'Ambiguous existing pull requests')
    if existing:
        pull, state = existing[0], 'EXISTING'
    else:
        pull = request('POST', API_ROOT + '/pulls', {'title': TITLE, 'body': body,
                       'head': BRANCH, 'base': base, 'draft': True, 'maintainer_can_modify': False})
        state = 'CREATED_DRAFT'
    require(pull['head']['sha'] == commit and pull['head']['ref'] == BRANCH and
            pull['head']['repo']['full_name'].lower() == REPOSITORY.lower() and pull['base']['ref'] == base,
            'PR does not reference the verified branch and commit')
    return {'status': state, 'number': pull['number'], 'url': pull['html_url'],
            'draft': pull.get('draft', False), 'head_commit': commit, 'base': base}


def collect_ci(commit, request):
    response = request('GET', API_ROOT + '/actions/runs?' + urlencode({'head_sha': commit, 'per_page': 100}))
    rows = [{key: row.get(key) for key in ('id', 'name', 'head_sha', 'head_branch', 'status', 'conclusion', 'html_url')}
            for row in response.get('workflow_runs', []) if row.get('head_sha') == commit and row.get('head_branch') == BRANCH]
    relevant = [row for row in rows if row['name'] == B2_WORKFLOW]
    latest = max(relevant, key=lambda row: row['id']) if relevant else None
    return {'commit': commit, 'workflow_runs': rows, 'b2_latest': latest,
            'b2_ci_passed': bool(latest and latest['status'] == 'completed' and latest['conclusion'] == 'success'),
            'note': 'A PR or successful push does not imply CI passed; these are actual API observations.'}


def inspect_snapshot():
    manifest = json.loads((ROOT / MANIFEST).read_text(encoding='utf-8'))
    require(manifest['schema_version'] == 'b2-publish-1' and manifest['branch'] == BRANCH,
            'Unexpected publication manifest')
    require(git('remote', 'get-url', 'origin') == REMOTE, 'origin differs from the reviewed repository')
    selected = set(manifest['files']) | {MANIFEST}
    for name, expected in manifest['files'].items():
        path = ROOT / name
        require(not path.is_symlink() and path.resolve().is_relative_to(ROOT)
                and path.is_file(), f'Snapshot file is missing or unsafe: {name}')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == expected,
                f'Snapshot bytes changed; review before publishing: {name}')
    changed = names('diff', '--name-only', 'HEAD') | names('ls-files', '--others', '--exclude-standard')
    require(not changed - selected, 'Unreviewed changes: ' + ', '.join(sorted(changed - selected)))
    require(not names('diff', '--name-only', '--diff-filter=U'), 'Resolve existing conflicts first')
    head = git('rev-parse', 'HEAD')
    branch = git('branch', '--show-current')
    resumed = False
    if head != manifest['base_commit']:
        resumed = (branch == BRANCH and git('rev-parse', 'HEAD^') == manifest['base_commit']
                   and git('show', '-s', '--format=%s', 'HEAD') == TITLE and not changed)
        require(resumed, 'HEAD differs from the reviewed base; no Git changes made')
    return manifest, selected, resumed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--pr', action='store_true', help='After the verified push, create/reuse a draft PR and record actual CI state')
    args = parser.parse_args()
    out = ROOT / 'work' / ('b2-publish-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    out.mkdir(parents=True)
    receipt = {'branch': BRANCH, 'status': 'STARTED', 'push_completed': False, 'remote_verified': False}

    def checkpoint():
        (out / 'result.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    try:
        manifest, selected, resumed = inspect_snapshot()
        receipt['base_commit'] = manifest['base_commit']
        receipt['reviewed_files'] = len(selected)
        if args.check:
            receipt['status'] = 'CHECKED_ONLY'
            return_code = 0
        else:
            if not resumed:
                current = git('branch', '--show-current')
                if current != BRANCH:
                    exists = subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/' + BRANCH], cwd=ROOT)
                    require(exists.returncode in (0, 1), 'Cannot inspect destination branch')
                    if exists.returncode == 0:
                        require(git('rev-parse', 'refs/heads/' + BRANCH) == manifest['base_commit'],
                                'Existing destination branch differs; refusing to reset it')
                        git('switch', BRANCH)
                    else:
                        git('switch', '-c', BRANCH)
                pathspec = out / 'paths.bin'
                pathspec.write_bytes(b'\0'.join(name.encode('utf-8') for name in sorted(selected)) + b'\0')
                git('add', '--pathspec-from-file=' + str(pathspec), '--pathspec-file-nul')
                staged = names('diff', '--cached', '--name-only')
                require(staged and not staged - selected, 'Unexpected staged files; refusing to commit')
                # Imported teacher sources and raw logs retain their exact bytes.
                git('-c', 'core.whitespace=blank-at-eol,blank-at-eof,space-before-tab,cr-at-eol',
                    'diff', '--cached', '--check', '--', '.', ':(exclude)Microservice_Lab/**',
                    ':(exclude)evidence/**', ':(exclude)docs/students/241880543/e13-e14/evidence/**')
                git('commit', '-m', TITLE, '-m',
                    'Add four-service metrics, unified logs, rollback contracts and monitoring provisioning. '
                    'Import the original course sources and add B2 artifact review with local evidence. '
                    'Verify the actual B1 server metrics, Grafana and five-stage ETA task. '
                    'Retain page screenshot, independent review and remote CI obligations.')
            receipt.update(status='COMMITTED', commit=git('rev-parse', 'HEAD'))
            checkpoint()
            git('push', '--set-upstream', 'origin', 'HEAD:refs/heads/' + BRANCH)
            receipt.update(status='PUSHED', push_completed=True)
            checkpoint()
            remote = git('ls-remote', '--heads', 'origin', 'refs/heads/' + BRANCH)
            require(remote.split() and remote.split()[0] == receipt['commit'], 'Remote SHA verification failed')
            receipt.update(status='PUSHED_VERIFIED', remote_verified=True,
                           branch_url='https://github.com/Lilyly9/DevOps-G16/tree/' + BRANCH)
            checkpoint()
            if args.pr:
                request = github_requester()
                receipt['pr'] = ensure_pull_request(receipt['commit'], (ROOT / PR_BODY).read_text(encoding='utf-8'), request)
                checkpoint()
                receipt['ci'] = collect_ci(receipt['commit'], request)
                receipt['status'] = 'PUSHED_PR_VERIFIED'
            return_code = 0
    except (ValueError, RuntimeError, OSError, KeyError, subprocess.SubprocessError) as exc:
        receipt.update(status='PUSHED_WITH_PR_GAP' if receipt['remote_verified'] else 'FAILED', error=str(exc))
        return_code = 1
    checkpoint()
    print(json.dumps({**receipt, 'receipt': str(out / 'result.json')}, ensure_ascii=False, indent=2))
    return return_code


if __name__ == '__main__':
    raise SystemExit(main())
