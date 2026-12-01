"""Import the teacher's source-only Microservice_Lab, with exact provenance.

Does not import teacher run results or machine-specific configuration.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def filename(entry):
    name = entry.filename
    if not entry.flag_bits & 0x800:
        try:
            name = name.encode('cp437').decode('utf-8')
        except UnicodeError:
            pass
    return PurePosixPath(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    target = ROOT / 'Microservice_Lab'
    if target.exists():
        parser.error('Microservice_Lab already exists; no files were replaced')
    records = []
    selected = []
    with zipfile.ZipFile(args.archive) as archive:
        if archive.testzip():
            raise ValueError('Source archive failed CRC verification')
        for entry in archive.infolist():
            name = filename(entry)
            if entry.is_dir() or name.parts[:1] != ('Microservice_Lab',):
                continue
            relative = PurePosixPath(*name.parts[1:])
            allowed = relative.parts[:1] in [('app',), ('scripts',), ('docs',), ('monitoring',), ('templates',)]
            allowed = allowed or relative.as_posix() in ('README.md', 'compose.yaml', '.gitignore')
            if not allowed or relative.name.startswith('._') or '__pycache__' in relative.parts:
                continue
            if relative.suffix not in ('.py', '.md', '.json', '.yaml', '.yml') and relative.name != '.gitignore':
                continue
            if name.is_absolute() or '..' in name.parts or stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError('Unsafe course archive path')
            data = archive.read(entry)
            selected.append((relative, data))
        required = {'app/service.py', 'app/dependencies.json', 'scripts/lab.py', 'scripts/project.py',
                    'compose.yaml', 'docs/01_样例操作.md', 'docs/02_本组项目接入.md', 'docs/03_验收与排错.md'}
        if not required.issubset({name.as_posix() for name, _ in selected}):
            raise ValueError('Missing required course sources')
    target.mkdir()
    for relative, data in selected:
        path = target / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        records.append({'path': relative.as_posix(), 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)})
    manifest = {'source_archive': args.archive.name,
                'source_sha256': hashlib.sha256(args.archive.read_bytes()).hexdigest(),
                'source_bytes': args.archive.stat().st_size, 'crc_passed': True,
                'course_sources': sorted(records, key=lambda record: record['path']),
                'teacher_runtime_evidence_imported': False,
                'local_configuration_imported': False,
                'scope': 'unaltered teacher sources; B16 integration is documented separately'}
    (target / 'SOURCE.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'out': str(target), 'source_files': len(records), 'source_sha256': manifest['source_sha256']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
