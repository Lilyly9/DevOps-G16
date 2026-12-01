"""B2 review of the reports collected by Microservice_Lab/scripts/project.py.

Verifies existing artifacts; does not run or claim a new E12 job. Execution
records are optional unless --require-image-handoff is selected. --api-url can
download referenced evidence that the course collector did not export.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
STAGES = ('draft', 'full-check', 'incremental-check', 'repair', 'recheck')
SHA = re.compile(r'[0-9a-f]{40}\Z')
IMAGE = re.compile(r'sha256:[0-9a-f]{64}\Z')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def review(source, output, api_url=None):
    source, output = source.resolve(), output.resolve()
    result_path = source / 'result.json'
    original_result = result_path.read_bytes()
    result = json.loads(original_result)
    require(result.get('schema_version') == 'e11e12-1', 'Expected the course E12 API artifact format')
    require(result.get('status') == 'SUCCEEDED', 'E12 source job did not succeed')
    job, trace = result['job_id'], result['trace_id']
    require(bool(re.fullmatch(r'job-[0-9a-f]{32}', job)), 'Invalid source job_id')
    require(isinstance(trace, str) and bool(trace), 'Missing source trace_id')
    base, target = result['base_commit'], result['target_commit']
    require(bool(SHA.fullmatch(base)) and bool(SHA.fullmatch(target)), 'Expected complete base/target Git SHA')
    require(tuple(stage['name'] for stage in result['stages']) == STAGES, 'Expected the five ordered E12 stages')
    if (source / 'request.json').is_file():
        request = json.loads((source / 'request.json').read_text(encoding='utf-8'))
        request = request.get('input', request)
        require(request.get('mode') == 'e12' and request.get('base') == base and request.get('target') == target,
                'Request and source result identify different commits or mode')
    checked = {}

    def artifact(ref, optional=False):
        uri = ref['uri']
        prefix = f'artifact://{job}/'
        require(isinstance(uri, str) and uri.startswith(prefix), 'Artifact belongs to another source job')
        name = uri[len(prefix):]
        relative = PurePosixPath(name)
        require(name and not relative.is_absolute() and all(p not in ('', '.', '..') for p in name.split('/'))
                and '\\' not in name and ':' not in name, 'Unsafe artifact path')
        path = (source / name).resolve()
        require(path.is_relative_to(source), 'Artifact escapes source evidence')
        if path.is_file():
            raw = path.read_bytes()
        elif api_url:
            with urlopen(api_url.rstrip('/') + f'/v1/jobs/{job}/files/' + quote(name, safe='/'), timeout=15) as response:
                raw = response.read()
            path = output / 'downloads' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        elif optional:
            return None
        else:
            raise ValueError(f'Missing required artifact: {name}')
        require(digest(raw) == ref['sha256'], f'Artifact hash mismatch: {name}')
        require('bytes' not in ref or len(raw) == ref['bytes'], f'Artifact size mismatch: {name}')
        checked[uri] = {'sha256': digest(raw), 'bytes': len(raw)}
        return raw

    envelopes = {}
    for stage in result['stages']:
        name = stage['name']
        require(stage['artifact']['uri'] == f'artifact://{job}/{name}.json', 'Stage artifact URI mismatch')
        envelope = json.loads(artifact(stage['artifact']))
        expected_commit = base if name == 'full-check' else target
        require((envelope.get('schema_version'), envelope.get('kind'), envelope.get('status'),
                 envelope.get('job_id'), envelope.get('trace_id'), envelope.get('commit')) ==
                ('e11e12-1', name, 'SUCCEEDED', job, trace, expected_commit), f'Stage identity mismatch: {name}')
        envelopes[name] = envelope
    increment = envelopes['incremental-check']['data']
    require(increment.get('commit') == target, 'Stale inner MD report')
    missing = {(f['target'], f['dependency']) for f in increment['findings'] if f['type'] == 'MISSING'}
    require(bool(missing), 'Expected missing dependencies in the repair input')
    repair = envelopes['repair']['data']
    input_ref = result['stages'][2]['artifact']
    require(repair.get('input_report', {}).get('uri') == input_ref['uri'] and
            repair.get('input_report', {}).get('sha256') == input_ref['sha256'], 'Repair consumed a different MD report')
    edits = {(edit['target'], edit['dependency']) for edit in repair['edits']}
    require(edits == missing, 'Repair plan does not match the missing dependencies')
    patch_uri = f'artifact://{job}/candidate.patch'
    patch_refs = [ref for ref in envelopes['repair']['artifacts'] if ref['uri'] == patch_uri]
    require(len(patch_refs) == 1, 'Expected one candidate patch reference in repair')
    patch = artifact(patch_refs[0])
    text = patch.decode('utf-8')
    require(re.findall(r'^--- (.+)$', text, re.M) == ['a/Makefile'] and
            re.findall(r'^\+\+\+ (.+)$', text, re.M) == ['b/Makefile'] and '@@' in text,
            'Expected the MDFixer unified Makefile patch')
    final = envelopes['recheck']['data']
    validation = final['validation']
    require(validation.get('accepted') is True, 'MDFixer validation was not accepted')
    required_checks = ('patch_applies', 'build', 'test', 'header_change', 'no_missing')
    require(all(validation.get('checks', {}).get(name) is True for name in required_checks),
            'Missing or failed MDFixer validation check')
    require(validation.get('patch_sha256') == digest(patch), 'Validation belongs to another patch')
    require(not any(f['type'] == 'MISSING' for f in final['findings']), 'Missing dependencies remain after repair')

    draft = envelopes['draft']['data']
    require(draft.get('status') == 'SUCCEEDED', 'DRAFT payload did not succeed')
    image = draft['attempts'][-1]['image_id']
    require(bool(IMAGE.fullmatch(image)), 'Expected immutable DRAFT image ID')
    image_phases = {}
    missing_records = []
    for phase in ('full-check', 'incremental-check', 'recheck'):
        execution = []
        for ref in envelopes[phase].get('artifacts', []):
            name = ref['uri'].removeprefix(f'artifact://{job}/')
            if not name.endswith('.json') or not ('execution' in name or name.startswith(('baseline-scan/', 'target-scan/'))):
                continue
            raw = artifact(ref, optional=True)
            if raw is None:
                missing_records.append(name)
                continue
            record = json.loads(raw)
            if 'requested_image_id' not in record:
                continue
            require(record.get('requested_image_id') == image and record.get('actual_image_id') == image,
                    f'DRAFT image mismatch: {name}')
            require(all(type(record.get(key)) is int and record[key] == 0
                        for key in ('attach_exit_code', 'container_exit_code', 'cleanup_exit_code')),
                    f'Execution or cleanup did not succeed: {name}')
            execution.append(name)
        image_phases[phase] = execution
    image_verified = not missing_records and all(image_phases.values())
    require(result_path.read_bytes() == original_result, 'Source result changed during review')
    return {'status': 'VERIFIED_ARTIFACTS', 'scope': 'read-only B2 review of an existing E12 job; not a new run',
            'job_id': job, 'trace_id': trace, 'base_commit': base, 'target_commit': target,
            'missing_before': sorted(missing), 'missing_after': [], 'patch_sha256': digest(patch),
            'validation_checks': validation['checks'], 'draft_image_id': image,
            'image_handoff_verified': image_verified, 'image_execution_records': image_phases,
            'missing_execution_records': missing_records, 'checked_artifacts': checked,
            'source_result_sha256': digest(original_result),
            'source_repository_preservation': 'not established by this artifact-only review',
            'cloud_monitoring_acceptance': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--api-url', help='E12 server URL, to download missing referenced execution artifacts')
    parser.add_argument('--require-image-handoff', action='store_true')
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() or not out.is_relative_to(ROOT) or out.is_relative_to(args.evidence.resolve()):
        parser.error('Use a fresh repository output directory outside the source evidence')
    out.mkdir(parents=True)
    code = 0
    try:
        result = review(args.evidence, out, args.api_url)
        if args.require_image_handoff and not result['image_handoff_verified']:
            result['status'] = 'INCOMPLETE_IMAGE_EVIDENCE'
            code = 2
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        result = {'status': 'FAILED', 'error': str(exc), 'cloud_monitoring_acceptance': False}
        code = 1
    result['exit_code'] = code
    (out / 'b2-review.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': result['status'], 'image_handoff_verified': result.get('image_handoff_verified', False),
                      'out': str(out)}, ensure_ascii=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
