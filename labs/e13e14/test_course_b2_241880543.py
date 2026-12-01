"""B2 course-format contract tests using explicitly synthetic report fixtures."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('b2_project_review', ROOT / 'scripts/verify_b2_project.py')
reviewer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reviewer)


class ProjectReviewB2(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.source, self.out = self.root / 'source', self.root / 'out'
        self.source.mkdir()
        self.out.mkdir()
        self.job, self.trace = 'job-' + '1' * 32, 'trace-' + '2' * 32
        self.base, self.target, self.image = 'a' * 40, 'b' * 40, 'sha256:' + 'c' * 64
        self.patch = b'--- a/Makefile\n+++ b/Makefile\n@@ -1 +1 @@\n-main.o: main.c\n+main.o: main.c config.h\n'
        (self.source / 'candidate.patch').write_bytes(self.patch)
        patch_ref = self.ref('candidate.patch')
        self.stages = []
        payloads = {
            'draft': {'status': 'SUCCEEDED', 'attempts': [{'image_id': self.image}]},
            'full-check': {'status': 'SUCCEEDED'},
            'incremental-check': {'commit': self.target, 'findings': [
                {'type': 'MISSING', 'target': 'main.o', 'dependency': 'config.h'}]},
            'repair': {'edits': [{'target': 'main.o', 'dependency': 'config.h'}]},
            'recheck': {'findings': [], 'validation': {
                'accepted': True, 'patch_sha256': hashlib.sha256(self.patch).hexdigest(),
                'checks': dict.fromkeys(('patch_applies', 'build', 'test', 'header_change', 'no_missing'), True)}},
        }
        for name in reviewer.STAGES:
            refs = []
            if name == 'repair':
                payloads[name]['input_report'] = copy.deepcopy(self.stages[2]['artifact'])
                refs.append(patch_ref)
            if name in ('full-check', 'incremental-check', 'recheck'):
                path = self.source / name / 'build-execution.json'
                path.parent.mkdir()
                self.save(path, {'requested_image_id': self.image, 'actual_image_id': self.image,
                                 'attach_exit_code': 0, 'container_exit_code': 0, 'cleanup_exit_code': 0})
                refs.append(self.ref(path.relative_to(self.source).as_posix()))
            envelope = {'schema_version': 'e11e12-1', 'kind': name, 'status': 'SUCCEEDED',
                        'job_id': self.job, 'trace_id': self.trace,
                        'commit': self.base if name == 'full-check' else self.target,
                        'data': payloads[name], 'artifacts': refs}
            self.save(self.source / (name + '.json'), envelope)
            self.stages.append({'name': name, 'artifact': self.ref(name + '.json')})
        self.save(self.source / 'result.json', {'schema_version': 'e11e12-1', 'status': 'SUCCEEDED',
                  'job_id': self.job, 'trace_id': self.trace, 'base_commit': self.base,
                  'target_commit': self.target, 'stages': self.stages})
        self.save(self.source / 'request.json', {'input': {'mode': 'e12', 'base': self.base, 'target': self.target}})

    @staticmethod
    def save(path, value):
        path.write_text(json.dumps(value) + '\n', encoding='utf-8')

    def ref(self, name):
        raw = (self.source / name).read_bytes()
        return {'uri': f'artifact://{self.job}/{name}', 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}

    def change(self, name, mutation):
        path = self.source / (name + '.json')
        envelope = json.loads(path.read_text())
        mutation(envelope)
        self.save(path, envelope)
        result = json.loads((self.source / 'result.json').read_text())
        result['stages'][reviewer.STAGES.index(name)]['artifact'] = self.ref(name + '.json')
        self.save(self.source / 'result.json', result)

    def test_complete_course_format_has_correlated_patch_validation_and_images(self):
        before = {p.relative_to(self.source): p.read_bytes() for p in self.source.rglob('*') if p.is_file()}
        result = reviewer.review(self.source, self.out)
        self.assertEqual(result['status'], 'VERIFIED_ARTIFACTS')
        self.assertTrue(result['image_handoff_verified'])
        self.assertEqual(result['missing_before'], [('main.o', 'config.h')])
        self.assertEqual(result['patch_sha256'], hashlib.sha256(self.patch).hexdigest())
        self.assertEqual(before, {p.relative_to(self.source): p.read_bytes() for p in self.source.rglob('*') if p.is_file()})
        self.assertFalse(result['cloud_monitoring_acceptance'])

    def test_course_export_without_execution_records_does_not_prove_same_image(self):
        for path in self.source.glob('*/build-execution.json'):
            path.unlink()
        result = reviewer.review(self.source, self.out)
        self.assertFalse(result['image_handoff_verified'])
        output = self.root / 'strict'
        with patch.object(reviewer, 'ROOT', self.root), patch.object(sys, 'argv', [
            'review', str(self.source), '--out', str(output), '--require-image-handoff']):
            self.assertEqual(reviewer.main(), 2)
        self.assertEqual(json.loads((output / 'b2-review.json').read_text())['status'], 'INCOMPLETE_IMAGE_EVIDENCE')

    def test_tampered_patch_is_rejected_by_its_artifact_hash(self):
        (self.source / 'candidate.patch').write_bytes(self.patch + b'# tampered\n')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            reviewer.review(self.source, self.out)

    def test_stale_inner_report_is_rejected_even_if_outer_artifact_hash_is_current(self):
        self.change('incremental-check', lambda report: report['data'].update(commit=self.base))
        with self.assertRaisesRegex(ValueError, 'Stale inner'):
            reviewer.review(self.source, self.out)

    def test_repair_must_reference_the_exact_current_incremental_report(self):
        self.change('repair', lambda report: report['data']['input_report'].update(sha256='0' * 64))
        with self.assertRaisesRegex(ValueError, 'different MD report'):
            reviewer.review(self.source, self.out)

    def test_accepted_validation_must_belong_to_this_patch(self):
        self.change('recheck', lambda report: report['data']['validation'].update(patch_sha256='0' * 64))
        with self.assertRaisesRegex(ValueError, 'another patch'):
            reviewer.review(self.source, self.out)

    def test_missing_incremental_header_check_is_not_a_complete_validation(self):
        self.change('recheck', lambda report: report['data']['validation']['checks'].pop('header_change'))
        with self.assertRaisesRegex(ValueError, 'validation check'):
            reviewer.review(self.source, self.out)

    def test_remaining_missing_dependency_rejects_final_success(self):
        self.change('recheck', lambda report: report['data']['findings'].append(
            {'type': 'MISSING', 'target': 'main.o', 'dependency': 'config.h'}))
        with self.assertRaisesRegex(ValueError, 'remain'):
            reviewer.review(self.source, self.out)

    def test_mismatched_execution_image_is_not_accepted_from_metadata_alone(self):
        path = self.source / 'full-check/build-execution.json'
        record = json.loads(path.read_text())
        record['actual_image_id'] = 'sha256:' + 'd' * 64
        self.save(path, record)
        self.change('full-check', lambda report: report['artifacts'].__setitem__(0, self.ref('full-check/build-execution.json')))
        with self.assertRaisesRegex(ValueError, 'image mismatch'):
            reviewer.review(self.source, self.out)

    def test_execution_reference_cannot_escape_the_source_folder(self):
        self.change('full-check', lambda report: report['artifacts'][0].update(uri=f'artifact://{self.job}/../build-execution.json'))
        with self.assertRaisesRegex(ValueError, 'Unsafe artifact'):
            reviewer.review(self.source, self.out)


class TeacherSourceImportB2(unittest.TestCase):
    def test_imported_teacher_sources_match_original_byte_hashes(self):
        root = ROOT / 'Microservice_Lab'
        source = json.loads((root / 'SOURCE.json').read_text(encoding='utf-8'))
        self.assertEqual(source['source_sha256'], '8daf3fcc9031d62d881efcf46a8e75e350c46e1eccfe3bdd0ac7afd557b03bd6')
        self.assertFalse(source['teacher_runtime_evidence_imported'])
        self.assertFalse(source['local_configuration_imported'])
        for item in source['course_sources']:
            with self.subTest(path=item['path']):
                raw = (root / item['path']).read_bytes()
                self.assertEqual(len(raw), item['bytes'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), item['sha256'])

    def test_original_course_submission_cli_is_available_without_network(self):
        result = subprocess.run([sys.executable, str(ROOT / 'Microservice_Lab/scripts/project.py'), '--help'],
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b'--port', result.stdout)


if __name__ == '__main__':
    unittest.main()
