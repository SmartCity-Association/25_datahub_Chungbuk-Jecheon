from __future__ import annotations

import codecs
from contextlib import contextmanager
import csv
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import zipfile
from xml.etree import ElementTree


def encoding_of(stream):
    sample = stream.read(65536)
    stream.seek(0)
    for encoding in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            codecs.getincrementaldecoder(encoding)().decode(sample, final=False)
            return encoding
        except UnicodeDecodeError:
            continue
    raise ValueError('Input encoding is not UTF-8/CP949/EUC-KR; configure or convert the source encoding')


@contextmanager
def text_stream(path: Path, member: str | None = None):
    if member:
        with zipfile.ZipFile(path) as archive, archive.open(member) as binary:
            encoding = encoding_of(binary)
            with io.TextIOWrapper(binary, encoding=encoding, newline='') as text:
                yield text
    else:
        with path.open('rb') as binary:
            encoding = encoding_of(binary)
            with io.TextIOWrapper(binary, encoding=encoding, newline='') as text:
                yield text


def read_csv(path: Path, *, member=None, delimiter=None):
    with text_stream(path, member) as stream:
        if delimiter is None:
            first = stream.readline()
            stream.seek(0)
            delimiter = '|' if first.count('|') > first.count(',') else '\t' if first.count('\t') > first.count(',') else ','
        reader = csv.DictReader(stream, delimiter=delimiter)
        for row in reader:
            if None in row:
                raise ValueError(f'{path.name}: more data values than headers at row {reader.line_num}')
            yield row


def csv_header(path):
    with text_stream(path) as stream:
        first = stream.readline()
        stream.seek(0)
        delimiter = '|' if first.count('|') > first.count(',') else ','
        return next(csv.reader(stream, delimiter=delimiter), [])


def canonical(name):
    return re.sub(r'[^a-z0-9가-힣]', '', str(name).lower())


def json_records(path: Path, record_path: str):
    with path.open(encoding='utf-8-sig') as stream:
        payload = json.load(stream)
    if record_path:
        for key in record_path.split('.'):
            if not isinstance(payload, dict) or key not in payload:
                raise ValueError(f'{path.name}: record_path not found: {record_path}')
            payload = payload[key]
    elif isinstance(payload, dict):
        candidates = ('data', 'response.body.items.item', 'response.body.items', 'items', 'kinderInfo')
        for candidate in candidates:
            found = payload
            for key in candidate.split('.'):
                if not isinstance(found, dict) or key not in found:
                    found = None
                    break
                found = found[key]
            if isinstance(found, list):
                payload = found
                break
        else:
            raise ValueError(f'{path.name}: set record_path to the API response record list')
    if isinstance(payload, dict) and record_path:
        payload = [payload]
    if not isinstance(payload, list) or not all(isinstance(r, dict) for r in payload):
        raise ValueError(f'{path.name}: the configured JSON records must be objects in a list')
    yield from payload


def xml_records(path: Path, record_path: str):
    with path.open('rb') as stream:
        if b'<!DOCTYPE' in stream.read(65536).upper():
            raise ValueError('XML DOCTYPE is not accepted')
    tag = (record_path or 'item').split('/')[-1]
    count = 0
    for _, element in ElementTree.iterparse(path, events=('end',)):
        if element.tag.rsplit('}', 1)[-1] == tag:
            count += 1
            yield {child.tag.rsplit('}', 1)[-1]: child.text or '' for child in element}
            element.clear()
    if not count:
        raise ValueError(f'{path.name}: no XML record elements found; check record_path')


def normalized_row(row: dict, expected: list[str], context: dict, dataset_id: str):
    lookup = {canonical(k): k for k in expected if k}
    aliases = {'nodename': 'terminal_name', 'address': 'terminal_addr'} if dataset_id == '10' else {}
    result = {}
    for key, value in {**context, **row}.items():
        target = aliases.get(canonical(key), lookup.get(canonical(key), key))
        if isinstance(value, (dict, list)):
            raise ValueError(f'{key}: nested API values require a configured flat record structure')
        result[target] = '' if value is None else str(value)
    return result


def write_csv(path: Path, rows, columns=None):
    rows = iter(rows)
    try:
        first = next(rows)
    except StopIteration:
        raise ValueError(f'No input records: {path.name}') from None
    columns = list(columns or first)
    if set(first) - set(columns):
        columns.extend(k for k in first if k not in columns)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator='\n', extrasaction='raise')
        writer.writeheader()
        writer.writerow(first)
        for row in rows:
            writer.writerow(row)
    return path


def resolve_inputs(profile, config, *, explicit=None, max_files=None):
    if explicit:
        paths = [Path(p).resolve() for p in explicit]
    else:
        root = Path(config['input_root'])
        paths = []
        for name in profile['files']:
            if any(c in name for c in '*?['):
                paths.extend(sorted(root.glob(name)))
            else:
                paths.append(root / name)
    paths = list(dict.fromkeys(p.resolve() for p in paths))
    if profile['id'] in ('42', '43', '44'):
        paths = [p for p in paths if p.suffix.lower() in ('.csv', '.txt', '.zip', '.json', '.xml')]
    if profile['id'] == '45':
        paths = [p for p in paths if p.suffix.lower() in ('.shp', '.zip')]
    if profile['id'] == '31':
        paths = [p for p in paths if p.suffix.lower() in ('.shp', '.zip')]
    if profile['id'] in ('04', '05'):
        paths = [p for p in paths if '대전' in p.name or p.suffix.lower() != '.zip']
    missing = [str(p) for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError('Input files not found: ' + ', '.join(missing[:5]))
    if not paths:
        raise FileNotFoundError(f"{profile['id']}: no original input files configured")
    if max_files:
        paths = paths[:max_files]
    return paths


def stage_od_packages(paths, work: Path, *, sample_rows=None, target_years=None, source_years=None):
    target = work / 'od_packages'
    target.mkdir(parents=True, exist_ok=True)
    for path in paths:
        if path.suffix.lower() != '.zip':
            raise ValueError('OD inputs must be the original ZIP packages')
        years = set((source_years or {}).get(path.name, re.findall(r'20\d{2}', path.parent.name)))
        if target_years:
            years &= set(target_years)
        if not years:
            raise ValueError(f'{path.name}: set options.target_years or use an original year directory')
        package = target / (','.join(sorted(years)) + '년') / path.stem
        with zipfile.ZipFile(path) as archive:
            selected = []
            for member in archive.infolist():
                parts = PurePosixPath(member.filename.replace('\\', '/'))
                if parts.is_absolute() or '..' in parts.parts:
                    raise ValueError('Unsafe ZIP member path')
                if member.is_dir():
                    continue
                is_zone = '1. 존체계' in member.filename and member.filename.lower().endswith('.xlsx')
                is_od = '4. OD' in member.filename and member.filename.lower().endswith(('.xlsx', '.xlsb', '.out'))
                if is_od:
                    match = re.search(r'(20\d{2})_(20\d{2})', member.filename)
                    base = re.search(r'(20\d{2})_기준연도', member.filename)
                    if match and match[2] not in years:
                        continue
                    if base and base[1] not in years:
                        continue
                    # OUT files encode the base year with two trailing digits.
                    out_year = re.search(r'(\d{2})(?:_F)?\.OUT$', member.filename, re.I)
                    if out_year and '20' + out_year[1] not in years:
                        continue
                if is_zone or is_od:
                    selected.append((member, parts))
            # Archives may already contain a package directory. Flatten only
            # the prefix before the known source folders, not their contents.
            normalized = []
            for member, parts in selected:
                folder = '1. 존체계' if '1. 존체계' in parts.parts else '4. OD'
                if folder not in parts.parts:
                    raise ValueError(f'Unrecognized OD member layout: {member.filename}')
                relative = PurePosixPath(*parts.parts[parts.parts.index(folder):])
                normalized.append((member, relative))
            relative_names = [str(parts).casefold() for _, parts in normalized]
            if len(relative_names) != len(set(relative_names)):
                raise ValueError(f'{path.name}: multiple OD members map to the same staged path')
            selected = normalized
            required = sum(m.file_size for m, _ in selected if not (sample_rows and m.filename.lower().endswith('.out')))
            if required > shutil.disk_usage(work).free * 0.8:
                raise OSError(f'{path.name}: not enough work space for selected OD members')
            for member, parts in selected:
                dest = package.joinpath(*parts.parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as src, dest.open('wb') as dst:
                    if sample_rows and member.filename.lower().endswith('.out'):
                        for _ in range(sample_rows):
                            line = src.readline()
                            if not line:
                                break
                            dst.write(line)
                    else:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
    return target


def private_csv_members(paths):
    for path in paths:
        if path.suffix.lower() == '.zip':
            with zipfile.ZipFile(path) as archive:
                members = sorted(n for n in archive.namelist() if n.lower().endswith(('.csv', '.txt')))
            if not members:
                raise ValueError(f'{path.name}: no CSV/TXT members')
            for member in members:
                yield Path(member).name, read_csv(path, member=member)
        elif path.suffix.lower() in ('.csv', '.txt'):
            yield path.name, read_csv(path)
