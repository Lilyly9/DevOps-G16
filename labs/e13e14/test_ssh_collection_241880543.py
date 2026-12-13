"""Offline SSH evidence consumer tests; all supplied server responses are synthetic."""
import base64
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import b2_ssh_worker as worker
import collect_b2_ssh as launcher
from test_observability_window_241880543 import matrix, records, WINDOW
from observability import ServiceMetrics, STAGES
from observability_evidence import resolve_targets, verify_range


def sources():
    return {name: (ROOT / relative).read_bytes().decode('utf-8') for name, relative in worker.SOURCE_PATHS.items()}


def envelope(files):
    stream = StringIO()
    with redirect_stdout(stream):
        worker.emit_bundle(files)
    return stream.getvalue().encode()


class SSHCollectionB2(unittest.TestCase):
    def test_one_login_command_keeps_credentials_out_and_rejects_option_injection(self):
        command, hashes, program = launcher.build_command('root@47.97.103.111', '/root/241880555/DevOps-G16', 'e13e14')
        self.assertIn('StrictHostKeyChecking=yes', command)
        self.assertIn('NumberOfPasswordPrompts=1', command)
        self.assertEqual(command[-1], 'python3 -B -')
        compile(program, '<fixture SSH program>', 'exec')
        self.assertLess(len(command[-1]), 24000)
        self.assertEqual(len(hashes), 5)
        for host, repo, project in [('-oProxyCommand=bad', '/root/repo', 'e13e14'),
                                    ('-o@host', '/root/repo', 'e13e14'),
                                    ('root@host', '/root/../etc', 'e13e14'),
                                    ('root@host', '/root/repo', '../other')]:
            with self.subTest(host=host, repo=repo, project=project), self.assertRaises(ValueError):
                launcher.build_command(host, repo, project)

    def test_partial_newest_job_does_not_hide_an_older_complete_job(self):
        with patch.dict(sys.modules):
            collector, evidence = worker.validators(sources(), str(ROOT))
            complete = records()
            partial = dict(complete[0], job_id='job-newer', timestamp='2026-11-30T01:06:00Z')
            text = '\n'.join(json.dumps(row) for row in [*complete, partial])
            selected, count = worker.select_job(text, collector, evidence)
            self.assertEqual(count, 2)
            self.assertEqual(selected['job_id'], 'job-fixture')
            selected, _ = worker.select_job(text, collector, evidence, 'job-newer')
            self.assertFalse(selected['chain']['complete_successful_chain'])
            self.assertIsNone(worker.select_job(text, collector, evidence, 'job-absent')[0])

    def test_json_escaped_credentials_are_redacted_with_their_original_hash_retained(self):
        value = 'example-quote"and\\slash'
        files = worker.sanitize({'response.json': json.dumps({'value': value}).encode()}, [value])
        self.assertEqual(json.loads(files['response.json'])['value'], '<redacted>')
        entry = json.loads(files['evidence-manifest.json'])['response.json']
        self.assertTrue(entry['redacted'])
        self.assertNotEqual(entry['original_sha256'], entry['saved_sha256'])

    def test_archive_checks_saved_hashes_and_never_asserts_complete_course_acceptance(self):
        files = worker.sanitize({'summary.json': b'{"acceptance_passed": false}', 'metrics.raw': b'actual fixture'}, [])
        with tempfile.TemporaryDirectory() as directory:
            summary, _ = launcher.unpack(envelope(files), Path(directory))
            self.assertFalse(summary['acceptance_passed'])
            self.assertEqual((Path(directory) / 'metrics.raw').read_bytes(), b'actual fixture')
        files['metrics.raw'] = b'tampered'
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, 'hash mismatch'):
            launcher.unpack(envelope(files), Path(directory))
        files = worker.sanitize({'summary.json': b'{"acceptance_passed": true}'}, [])
        with tempfile.TemporaryDirectory() as directory, self.assertRaisesRegex(ValueError, 'course acceptance'):
            launcher.unpack(envelope(files), Path(directory))

    def test_unsafe_and_windows_alias_archive_paths_are_refused_before_any_write(self):
        for names in [('..\\outside',), ('../outside',), ('/absolute',), ('x/./y',), ('a', 'A'), ('space ',)]:
            raw = BytesIO()
            with zipfile.ZipFile(raw, 'w') as archive:
                for name in names:
                    archive.writestr(name, b'fixture')
            message = b'B2_EVIDENCE_BEGIN\n' + base64.b64encode(raw.getvalue()) + b'\nB2_EVIDENCE_END\n'
            with self.subTest(names=names), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(ValueError):
                    launcher.unpack(message, Path(directory))
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_full_synthetic_snapshot_uses_production_metric_validators_and_redacts_secrets(self):
        password = 'example-grafana-password'
        inspection = []
        for role in (*worker.ROLES, 'prometheus', 'grafana'):
            inspection.append({'Id': role, 'Name': 'e13e14-' + role + '-1', 'Image': 'sha256:fixture',
                'State': {'Status': 'running', 'Health': {'Status': 'healthy'}},
                'Config': {'Image': 'fixture-image', 'Labels': {'com.docker.compose.service': role},
                           'Env': ['GF_SECURITY_ADMIN_PASSWORD=' + password] if role == 'grafana' else []}})
        called = []
        def command(argv, **kwargs):
            called.append(argv)
            raw = b'fixture\n'
            if argv[:2] == ['docker', 'ps']:
                raw = b'buildchecker\nechecker\ndraft\nmdfixer\nprometheus\ngrafana\n'
            elif argv[:2] == ['docker', 'inspect']:
                raw = json.dumps(inspection).encode()
            elif argv[:2] == ['docker', 'logs']:
                raw = '\n'.join(json.dumps(row) for row in records() if row['service'] == argv[-1]).encode()
            from subprocess import CompletedProcess
            return CompletedProcess(argv, 0, raw, b'')
        def fetch(url, auth):
            if '/metrics' in url:
                role = next(role for role, port in worker.PORTS.items() if ':' + str(port) in url)
                return 200, ServiceMetrics(role).render(), 'text/plain'
            if '/targets' in url:
                data = {'status': 'success', 'data': {'activeTargets': [
                    {'health': 'up', 'labels': {'job': 'devops-business', 'service': role},
                     'scrapeUrl': 'http://' + role + ':8080/metrics'} for role in worker.ROLES]}}
            elif '/query_range?' in url:
                from urllib.parse import parse_qs, urlsplit
                args = parse_qs(urlsplit(url).query)
                query = args['query'][0]
                kind = next(name for name, expression in worker.QUERIES.items() if expression == query)
                data = matrix(kind)
                for series in data['data']['result']:
                    series['values'] = [[float(args['start'][0]), '1'], [float(args['end'][0]), '1']]
            elif '/query?' in url:
                data = {'status': 'success', 'data': {'resultType': 'vector', 'result': []}}
            elif '/health' in url:
                data = {'database': 'ok'}
            elif '/datasources' in url:
                self.assertTrue(auth.startswith('Basic '))
                data = [{'type': 'prometheus', 'url': 'http://prometheus:9090', 'secureField': password}]
            elif '/search?' in url:
                data = [{'uid': 'fixture-dashboard'}]
            else:
                data = {'dashboard': {'panels': [{'targets': [{'expr': expression}]} for expression in worker.QUERIES.values()]}}
            return 200, json.dumps(data).encode(), 'application/json'
        with patch.dict(sys.modules):
            files = worker.collect({'repository': str(ROOT), 'project': 'e13e14'}, sources(), command, fetch)
        summary = json.loads(files['summary.json'])
        self.assertTrue(summary['automated_checks_passed'], summary['errors'])
        self.assertFalse(summary['acceptance_passed'])
        self.assertEqual(summary['job_id'], 'job-fixture')
        self.assertIn('job-trace.log', files)
        self.assertFalse(any(password.encode() in raw for raw in files.values()))
        self.assertNotIn('inspect.stdout.log', files)
        manifest = json.loads(files['evidence-manifest.json'])
        self.assertTrue(manifest['grafana-datasources.raw']['redacted'])
        self.assertTrue(all('restart' not in argv and 'stop' not in argv and 'up' not in argv for argv in called))
        with tempfile.TemporaryDirectory() as directory:
            launcher.unpack(envelope(files), Path(directory))

    def test_unstructured_logs_and_unavailable_http_produce_gaps_without_fake_job_ids(self):
        from subprocess import CompletedProcess
        def command(argv, **kwargs):
            return CompletedProcess(argv, 0, b'', b'')
        def fetch(url, auth):
            return 404, b'not available', 'text/plain'
        with patch.dict(sys.modules):
            files = worker.collect({'repository': str(ROOT), 'project': 'e13e14'}, sources(), command, fetch)
        summary = json.loads(files['summary.json'])
        self.assertEqual(summary['status'], 'COLLECTED_WITH_GAPS')
        self.assertIsNone(summary['job_id'])
        self.assertFalse(summary['acceptance_passed'])
        self.assertNotIn('job-trace.log', files)
        self.assertFalse(summary['automated_checks_passed'])

    def test_source_inspection_is_scoped_and_never_reads_environment_files_or_runs_http(self):
        from subprocess import CompletedProcess
        def command(argv, **kwargs):
            return CompletedProcess(argv, 0, b'', b'')
        def fetch(url, auth):
            self.fail('Source inspection must not access HTTP')
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            source = repository / 'labs/e13e14'
            source.mkdir(parents=True)
            (source / 'service.py').write_bytes(b'# fixture source\n')
            (source / '.env').write_text('private environment fixture\n', encoding='utf-8')
            with patch.dict(sys.modules):
                files = worker.collect({'repository': str(repository), 'project': 'e13e14', 'source_only': True},
                                       sources(), command, fetch)
        summary = json.loads(files['summary.json'])
        self.assertEqual(summary['status'], 'SOURCE_SNAPSHOT_COLLECTED')
        self.assertFalse(summary['acceptance_passed'])
        self.assertEqual(files['runtime-source/labs/e13e14/service.py'], b'# fixture source\n')
        self.assertFalse(any('.env' in name for name in files))
        self.assertNotIn('services.log', files)

    def test_existing_b1_target_jobs_are_validated_without_rewriting_the_original_labels(self):
        data = {'status': 'success', 'data': {'activeTargets': [
            {'health': 'up', 'labels': {'job': 'e14-' + role, 'instance': role + ':8080'},
             'scrapeUrl': 'http://' + role + ':8080/metrics'} for role in worker.ROLES]}}
        original = json.dumps(data, sort_keys=True)
        identity = resolve_targets(data)
        self.assertTrue(identity['targets_all_up'])
        self.assertEqual(json.dumps(data, sort_keys=True), original)
        ranges = matrix('up')
        for series in ranges['data']['result']:
            role = series['metric'].pop('service')
            series['metric']['job'] = 'e14-' + role
        self.assertTrue(verify_range(ranges, 'up', WINDOW, target_jobs=identity['target_jobs'])['complete_series'])
        ranges['data']['result'][0]['metric']['job'] = 'e14-another-service'
        with self.assertRaises(ValueError):
            verify_range(ranges, 'up', WINDOW, target_jobs=identity['target_jobs'])

    def test_healthy_but_misidentified_or_duplicate_targets_are_rejected(self):
        for failure in ('wrong-job', 'wrong-port', 'duplicate'):
            data = {'status': 'success', 'data': {'activeTargets': [
                {'health': 'up', 'labels': {'job': 'e14-' + role},
                 'scrapeUrl': 'http://' + role + ':8080/metrics'} for role in worker.ROLES]}}
            rows = data['data']['activeTargets']
            if failure == 'wrong-job':
                rows[0]['labels']['job'] = 'e14-' + worker.ROLES[1]
            elif failure == 'wrong-port':
                rows[0]['scrapeUrl'] = rows[0]['scrapeUrl'].replace(':8080', ':9090')
            else:
                rows[0] = rows[1]
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                resolve_targets(data)


if __name__ == '__main__':
    unittest.main()
