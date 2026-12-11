"""Check the GitHub handoff without running analysis, opening a network, or reading data."""

from hashlib import sha256
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
TEXT = {'.py', '.sql', '.json', '.sh', '.env', '.md', '.txt'}
DOTFILES = {'.dockerignore', '.gitignore', '.gitattributes', 'Dockerfile'}
LOCAL = {'.git', '.venv', '.local', '.private-cores', '__pycache__', '.pytest_cache'}
PRIVATE_FILES = {
    'module/private_etl.py', 'config/api_endpoints.json', 'config/tscore_base.json',
    'operations/operations.json', 'operations/api_endpoints.json', 'operations/container.env',
}
ABI = '.cpython-313-x86_64-linux-gnu.so'
NATIVE_MANIFEST = 'native/SHA256SUMS.txt'
NATIVE_FILES = {'native/private_etl' + ABI} | {
    f'native/cores/{name}{ABI}' for name in (
        'commercial_analysis', 'commercial_card_etl', 'commercial_grid_mapping', 'commercial_poi_analysis',
        'commercial_public_data', 'elderly_welfare_analysis', 'elderly_welfare_preprocessing',
        'living_population_preprocessing', 'population_analysis', 'population_preprocessing',
        'settlement_analysis', 'settlement_card_etl', 'settlement_fill', 'settlement_public_data',
    )
}
PATTERNS = {
    'private endpoint': r'https?://(?:10\.|192\.168\.|172\.(?:1[6-9]|2[0-9]|3[01])\.|169\.254\.)',
    'literal service credential': r'\b(?:AIza[\w-]{35}|gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[\w]+|eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,})\b',
    'private key': r'-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----',
    'credential in URI': r'\b(?:https?|postgresql(?:\+[\w]+)?|mysql(?:\+[\w]+)?)://[\w.-]+:[^\s/@]+@',
}
PRIVATE_IP = r'(?<![0-9.])(?:10\.[0-9]{1,3}|192\.168|172\.(?:1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}(?![0-9.])'


def paths():
    def visit(parent):
        for path in sorted(parent.iterdir()):
            if path.name in LOCAL:
                continue
            if path.is_symlink() or not path.is_dir():
                yield path
            else:
                yield from visit(path)
    yield from visit(ROOT)


def native_checksums():
    path = ROOT / NATIVE_MANIFEST
    if path.is_symlink() or not path.is_file():
        raise ValueError('checksum file missing or linked')
    checksums = {}
    for line in path.read_text(encoding='ascii').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (\S+)', line)
        if not match:
            raise ValueError('invalid checksum record')
        digest, name = match.groups()
        rel = 'native/' + name
        if rel not in NATIVE_FILES or rel in checksums:
            raise ValueError('checksum list contains an unexpected or duplicate file')
        checksums[rel] = digest
    if checksums.keys() != NATIVE_FILES:
        raise ValueError('checksum list does not cover all required binaries')
    return checksums


def native_issues(path, digest):
    data = path.read_bytes()
    issues = []
    # ELF64, little endian, shared object, x86-64.
    if data[:7] != b'\x7fELF\x02\x01\x01' or data[16:20] != b'\x03\x00\x3e\x00':
        issues.append('not an ELF64 x86-64 shared object')
    if sha256(data).hexdigest() != digest:
        issues.append('native checksum mismatch')
    strings = data.decode('latin-1')
    if re.search(PRIVATE_IP, strings):
        issues.append('private IP in native library')
    issues.extend(label for label, pattern in PATTERNS.items() if re.search(pattern, strings, re.I | re.ASCII))
    return issues


def main():
    errors = []
    try:
        checksums = native_checksums()
    except (OSError, ValueError) as error:
        errors.append(f'{NATIVE_MANIFEST}: {error}')
        checksums = {}
    seen_native = set()
    checked = 0
    for path in paths():
        rel = path.relative_to(ROOT).as_posix()
        if rel in NATIVE_FILES and not path.is_symlink():
            seen_native.add(rel)
            errors.extend(f'{rel}: {issue}' for issue in native_issues(path, checksums.get(rel)))
            checked += 1
            continue
        if rel.startswith('native/') and rel != NATIVE_MANIFEST:
            errors.append(f'{rel}: not an allowed native package file')
            continue
        if path.is_symlink() or (path.suffix not in TEXT and path.name not in DOTFILES):
            errors.append(f'{rel}: not an allowed source file')
            continue
        if (rel.startswith(('module/analysis/', 'module/cores/', 'preprocessing/reference/', 'data/', 'outputs/'))
                or rel in PRIVATE_FILES or rel.endswith('.local.json')):
            errors.append(f'{rel}: private or local file')
            continue
        data = path.read_text(encoding='utf-8-sig')
        if rel != 'scripts/check_source.py':
            for label, pattern in PATTERNS.items():
                if re.search(pattern, data, re.I):
                    errors.append(f'{rel}: {label}')
        try:
            if path.suffix == '.py':
                compile(data, rel, 'exec')
            if path.suffix == '.json':
                json.loads(data)
        except (SyntaxError, ValueError) as error:
            errors.append(f'{rel}: {type(error).__name__}')
        checked += 1
    errors.extend(f'{rel}: missing native library' for rel in sorted(NATIVE_FILES - seen_native))
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    print(f'Checked {checked} files ({len(seen_native)} native binaries): syntax, checksums, and publication rules passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
