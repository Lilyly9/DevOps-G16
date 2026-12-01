"""Offline deployment guard/compatibility tests; no SSH, Docker or cloud execution."""
import ast
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import importlib.util
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import b2_deploy_worker as deployment
import collect_b2_ssh as launcher
spec = importlib.util.spec_from_file_location('b2_project_runner', ROOT / 'labs/e13e14/b2_verify_project.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class B2DeploymentGuards(unittest.TestCase):
    def test_legacy_real_layout_requires_existing_declared_configuration(self):
        request = {'expected_output': 'eta_seconds=13'}
        names = ['eta_cli.c', 'estimate.c', 'defaults.h', 'Makefile']
        trees = {'base': names, 'target': names}
        self.assertIsNone(deployment.compatible_request(request, trees, []))
        metadata = (ROOT / 'projects/transfer-eta/e12-profile.json').read_bytes()
        selected, raw, context = deployment.compatible_request(request, trees, [('fixture:declared-profile', metadata)])
        self.assertTrue(selected['profile'])
        self.assertEqual(raw, metadata)
        self.assertEqual(context['input_kind'], 'DECLARED_PROJECT_PROFILE')
        self.assertTrue(context['profile_flag_added'])
        self.assertEqual(context['profile_sha256'], hashlib.sha256(metadata).hexdigest())
        self.assertNotIn('profile', request)
        for case in ({'expected_output': 'wrong'}, {'project_path': '../escape'}, {'project_path': None}):
            with self.subTest(case=case):
                self.assertIsNone(deployment.compatible_request(case, trees, [('fixture', metadata)]))

    def test_incompatible_preferred_request_is_skipped(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            for name in ('e14-real-unsupported', 'e14-teaching'):
                folder = repository / 'work' / name
                folder.mkdir(parents=True)
                (folder / 'request.json').write_text(json.dumps({'repo': '/course/data/project',
                    'candidate': '/course/data/candidate', 'base': 'a' * 40, 'target': 'b' * 40}))
                (folder / 'result.json').write_text(json.dumps({'schema_version': 'e14-compose-1',
                    'status': 'SUCCEEDED', 'stages': [{'name': name} for name in deployment.STAGE_ORDER]}))
            selected, _ = deployment.select_successful_request(repository, 'work/e14-real-unsupported',
                lambda folder, request: request if folder.name == 'e14-teaching' else None)
            self.assertEqual(selected.name, 'e14-teaching')

    def test_profile_transfer_changes_only_fresh_snapshot_and_retains_git_commit(self):
        (ROOT / 'work').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='b2-profile-fixture-', dir=ROOT / 'work') as directory:
            directory = Path(directory)
            source = directory / 'source'
            shutil.copytree(ROOT / 'projects/transfer-eta', source)
            metadata = (source / 'e12-profile.json').read_bytes()
            (source / 'e12-profile.json').unlink()
            def git(path, *args):
                return subprocess.check_output(['git', '-C', str(path), *args], stderr=subprocess.STDOUT).decode().strip()
            git(source, 'init', '-q')
            git(source, 'add', '.')
            git(source, '-c', 'user.name=B2 fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture')
            commit = git(source, 'rev-parse', 'HEAD')
            makefile = (source / 'Makefile').read_bytes()
            def original(repo, revision, target, logs, subdir, profile):
                # The wrapper delegates cloning to the unchanged B1 function.
                # This fixture supplies an independent checkout with real Git
                # identity; the Linux snapshot integration is tested separately.
                self.assertTrue(profile)
                self.assertEqual(revision, commit)
                shutil.copytree(repo, target)
                return git(target, 'rev-parse', 'HEAD'), target
            wrapped = runner.profiled_snapshot(original, metadata)
            actual, project = wrapped(source, commit, directory / 'new-work', directory / 'logs', profile=True)
            self.assertEqual(actual, commit)
            self.assertEqual(git(project, 'rev-parse', 'HEAD'), commit)
            self.assertEqual((project / 'Makefile').read_bytes(), makefile)
            self.assertEqual((project / 'e12-profile.json').read_bytes(), metadata)
            self.assertFalse((source / 'e12-profile.json').exists())
            self.assertEqual(git(source, 'status', '--porcelain'), '')

    def test_request_inspection_binds_prior_profile_to_exact_repo_and_commit_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory).resolve()
            source = repository / 'data/repo'
            source.mkdir(parents=True)
            (repository / 'data/candidate').write_text('fixture')
            folder = repository / 'work/e14-real'
            folder.mkdir(parents=True)
            previous = repository / 'work/e13-real'
            previous.mkdir()
            request = {'repo': '/course/data/repo', 'candidate': '/course/data/candidate',
                       'base': 'a' * 40, 'target': 'b' * 40, 'expected_output': 'eta_seconds=13'}
            (previous / 'request.json').write_text(json.dumps(request))
            result = {'base_commit': request['base'], 'target_commit': 'c' * 40}
            (previous / 'result.json').write_text(json.dumps(result))
            (previous / 'project-profile.json').write_bytes((ROOT / 'projects/transfer-eta/e12-profile.json').read_bytes())
            def read_git(path, args):
                self.assertEqual(path, source)
                return b'Makefile\neta_cli.c\nestimate.c\ndefaults.h\n' if args[0] == 'ls-tree' else None
            self.assertIsNone(deployment.inspect_verification_request(repository, folder, request, read_git))
            result['target_commit'] = request['target']
            (previous / 'result.json').write_text(json.dumps(result))
            selected, metadata, context = deployment.inspect_verification_request(repository, folder, request, read_git)
            self.assertTrue(selected['profile'])
            self.assertEqual(context['profile_source'], str(previous / 'project-profile.json'))

    def test_profile_transfer_preserves_existing_snapshot_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            shutil.copytree(ROOT / 'projects/transfer-eta', project, dirs_exist_ok=True)
            existing = (project / 'e12-profile.json').read_bytes()
            wrapped = runner.profiled_snapshot(lambda *args: ('a' * 40, project), b'not used')
            wrapped(None, None, None, None, profile=True)
            self.assertEqual((project / 'e12-profile.json').read_bytes(), existing)

    def test_verification_uses_the_existing_image_and_host_loopback_with_scoped_git_trust(self):
        repository = Path('/fixture/repository')
        image = 'sha256:' + 'a' * 64
        command = deployment.verification_command(repository, image, repository / 'work/request.json',
                    repository / 'work/new-run', '/course/data/source')
        self.assertIn(image, command)
        self.assertEqual(command[command.index('--network') + 1], 'host')
        self.assertIn('GIT_CONFIG_VALUE_0=/course/data/source', command)
        self.assertEqual(command[-4:], ['--request', '/course/work/request.json', '--out', '/course/work/new-run'])
        self.assertIn('labs/e13e14/b2_verify_project.py', command)
        self.assertIn('labs/e13e14/orchestrate.py', deployment.verification_command(repository, image))
        profiled = deployment.verification_command(repository, image, repository / 'work/request.json',
            repository / 'work/new-run', '/course/data/source', repository / 'work/profile.json')
        self.assertEqual(profiled[-2:], ['--profile-source', '/course/work/profile.json'])
        with self.assertRaises(ValueError):
            deployment.verification_command(repository, 'unverified:latest')

    def test_changed_b1_sources_are_refused_without_replacing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            source = repository / 'service.py'
            source.write_bytes(b'existing source\n')
            profile = {'original_files_sha256': {'service.py': hashlib.sha256(source.read_bytes()).hexdigest()}}
            deployment.validate_baseline(repository, profile)
            source.write_bytes(b'concurrent B1 edit\n')
            with self.assertRaisesRegex(ValueError, 'B1 source changed'):
                deployment.validate_baseline(repository, profile)
            self.assertEqual(source.read_bytes(), b'concurrent B1 edit\n')

    def test_existing_successful_real_input_is_selected_and_secrets_are_not_copied(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            for name, status in [('e14-real-good', 'SUCCEEDED'), ('e14-new-failed', 'FAILED')]:
                folder = repository / 'work' / name
                folder.mkdir(parents=True)
                result = {'schema_version': 'e14-compose-1', 'status': status,
                          'stages': [{'name': stage} for stage in deployment.STAGE_ORDER]}
                request = {'repo': '/course/data/project', 'candidate': '/course/data/candidate.Dockerfile',
                           'base': 'a' * 40, 'target': 'b' * 40, 'profile': True, 'private_setting': 'example-private-value'}
                (folder / 'result.json').write_text(json.dumps(result), encoding='utf-8')
                (folder / 'request.json').write_text(json.dumps(request), encoding='utf-8')
            selected, request = deployment.select_successful_request(repository, 'work/e14-real-good')
            self.assertEqual(selected.name, 'e14-real-good')
            self.assertNotIn('private_setting', request)
            with self.assertRaises(ValueError):
                deployment.course_path(repository, '/course/../../etc/passwd')

    def test_a_different_dashboard_is_not_overwritten(self):
        calls = []
        desired = {'uid': 'b16-b2-fixture', 'title': 'B2 fixture', 'panels': []}
        def request(method, path, body=None):
            calls.append(method)
            return 200, {'dashboard': dict(desired, title='Another owner')}
        with self.assertRaisesRegex(ValueError, 'different dashboard'):
            deployment.install_dashboard(desired, request)
        self.assertEqual(calls, ['GET'])

    def test_modern_dashboard_create_uses_dedicated_name_and_no_overwrite(self):
        calls = []
        desired = {'uid': 'b16-b2-fixture', 'title': 'B2 fixture', 'panels': [], 'id': None, 'version': 0}
        def request(method, path, body=None):
            calls.append((method, path, body))
            if path.startswith('/api/dashboards/uid/'):
                return 404, {}
            if method == 'GET':
                return 200, {'items': []}
            return 201, {'metadata': {'name': body['metadata']['name']}}
        result = deployment.install_dashboard(desired, request)
        self.assertEqual(result['status'], 'CREATED')
        post = next(row for row in calls if row[0] == 'POST')
        self.assertEqual(post[2]['metadata']['name'], desired['uid'])
        self.assertEqual(post[2]['spec']['title'], desired['title'])
        self.assertNotIn('overwrite', post[2])
        self.assertNotIn('id', post[2]['spec'])

    def test_combined_ssh_program_loads_without_running_deployment_and_is_target_scoped(self):
        command, hashes, payload = launcher.build_command('root@47.97.103.111',
            '/root/241880555/DevOps-G16', 'e13e14', deploy=True)
        self.assertEqual(command[-1], 'python3 -B -')
        self.assertIn('scripts/b2_deploy_worker.py', hashes)
        tree = ast.parse(payload)
        self.assertIsInstance(tree.body[-1], ast.Expr)
        self.assertEqual(tree.body[-1].value.func.id, 'run_deployment_from_ssh')
        tree.body.pop()
        namespace = {'__name__': 'offline_b2_fixture'}
        exec(compile(tree, '<offline combined SSH definitions>', 'exec'), namespace)
        self.assertTrue(callable(namespace['collect']))
        self.assertTrue(callable(namespace['deploy_and_verify']))
        for options in [{'host': 'root@another-host', 'repository': '/root/repo', 'project': 'e13e14'},
                        {'host': 'root@47.97.103.111', 'repository': '/root/241880555/DevOps-G16', 'project': 'another'}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                launcher.build_command(**options, deploy=True)


if __name__ == '__main__':
    unittest.main()
