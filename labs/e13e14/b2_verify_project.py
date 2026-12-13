"""Run the unchanged B1 orchestrator with an explicit existing project profile.

Profile metadata is copied only into fresh work snapshots when absent. Original
input repositories, existing files and Git commit identities are retained.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'labs/e11e12'))
from project_profile import PROFILE_FILENAME, load_profile


def profiled_snapshot(original_snapshot, metadata):
    def snapshot(repo, revision, target, logs, subdir=None, profile=False):
        commit, project = original_snapshot(repo, revision, target, logs, subdir, profile)
        if profile:
            destination = project / PROFILE_FILENAME
            if not destination.exists():
                destination.write_bytes(metadata)
            load_profile(project).validate_sources(project)
        return commit, project
    return snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--request', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--profile-source', type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('b2_existing_orchestrator', Path(__file__).with_name('orchestrate.py'))
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    request = json.loads(args.request.read_bytes())
    metadata = None
    if args.profile_source:
        path = args.profile_source.resolve()
        if not path.is_relative_to(ROOT / 'work') or path.is_symlink() or not path.is_file():
            raise ValueError('Profile source must be a regular file in this run work area')
        metadata = path.read_bytes()
        request['profile'] = True
        original.snapshot = profiled_snapshot(original.snapshot, metadata)
    result = original.execute(request, args.out.resolve())
    if metadata:
        original.save(args.out / 'b2-profile-provenance.json', {'source': str(args.profile_source),
                'sha256': hashlib.sha256(metadata).hexdigest(), 'filename': PROFILE_FILENAME,
                'scope': 'declared configuration copied only to new work snapshots; Git commits and original input files retained'})
    print(json.dumps({'status': result['status'], 'job_id': result['job_id'],
                     'stages': [row['name'] for row in result['stages']], 'error': result.get('error')}, ensure_ascii=False))
    return 0 if result['status'] == 'SUCCEEDED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
