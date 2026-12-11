"""Living-population configuration, CSV/ZIP streaming and Parquet output."""
from contextlib import contextmanager
from dataclasses import dataclass
import gc
from importlib import util
import json
from pathlib import Path
import re
import sys
import uuid
import zipfile

import pandas as pd

PUBLIC_ROOT = Path(__file__).resolve().parents[1]
CORE_NAME = 'living_population_preprocessing'
RAW_NAME = re.compile(r'^cb_native_50cell_([0-9]{4}(?:0[1-9]|1[0-2]))\.csv$', re.I)


@dataclass(frozen=True)
class InputFile:
    month: str
    path: Path
    member: str | None = None

    @property
    def label(self):
        return str(self.path) + ('!' + self.member if self.member else '')


def month_range(start, end):
    pattern = r'[0-9]{4}(0[1-9]|1[0-2])'
    if not isinstance(start, str) or not isinstance(end, str) or not re.fullmatch(pattern, start) or not re.fullmatch(pattern, end):
        raise ValueError('period.start/end는 YYYYMM 문자열이어야 합니다.')
    if start.startswith('0000') or end.startswith('0000') or start > end:
        raise ValueError('처리 기간의 시작·종료 연월을 확인해 주세요.')
    result = []
    year, month = int(start[:4]), int(start[4:])
    while f'{year:04d}{month:02d}' <= end:
        result.append(f'{year:04d}{month:02d}')
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result


def load_settings(path):
    path = Path(path).expanduser().resolve()
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    for group, keys in {'input': ['directory', 'formats', 'recursive', 'encoding'],
                        'output': ['directory', 'existing', 'compression'],
                        'period': ['start', 'end', 'allow_partial'],
                        'processing': ['chunk_size', 'flush_every']}.items():
        if group not in config or any(k not in config[group] for k in keys):
            raise ValueError(f'설정 항목 누락: {group}, 필요 항목 {keys}')
    for group in ['input', 'output']:
        value = config[group]['directory']
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{group}.directory가 비어 있습니다.')
        value = Path(value).expanduser()
        config[group]['directory'] = str((path.parent / value if not value.is_absolute() else value).resolve())
    formats = config['input']['formats']
    if not isinstance(formats, list) or not formats or set(formats) - {'csv', 'zip', 'parquet'}:
        raise ValueError('input.formats는 csv, zip, parquet 중 하나 이상이어야 합니다.')
    if config['input'].get('representation', 'grid_wide') not in {'grid_wide', 'adm_aggregate'}:
        raise ValueError('input.representation은 grid_wide 또는 adm_aggregate여야 합니다.')
    if not isinstance(config['input']['encoding'], str) or not config['input']['encoding']:
        raise ValueError('input.encoding을 지정해 주세요.')
    for group, key in [('input', 'recursive'), ('period', 'allow_partial')]:
        if not isinstance(config[group][key], bool):
            raise ValueError(f'{group}.{key}는 true 또는 false여야 합니다.')
    if config['output']['existing'] not in {'error', 'skip', 'overwrite'}:
        raise ValueError('output.existing은 error, skip, overwrite 중 하나여야 합니다.')
    if config['output']['compression'] not in {'snappy', 'gzip', 'brotli', 'lz4', 'zstd', None}:
        raise ValueError('지원하지 않는 Parquet 압축 방식입니다.')
    for key in ['chunk_size', 'flush_every']:
        number = config['processing'][key]
        if type(number) is not int or number <= 0:
            raise ValueError(f'processing.{key}는 양의 정수여야 합니다.')
    config['months'] = month_range(config['period']['start'], config['period']['end'])
    return config


def discover_inputs(config):
    root = Path(config['input']['directory'])
    if not root.is_dir():
        raise FileNotFoundError(f'생활인구 원본 폴더가 없습니다: {root}')
    requested = set(config['months'])
    found = {}
    formats = config['input']['formats']
    paths = root.rglob('*') if config['input']['recursive'] else root.iterdir()
    def add(item):
        if item.month not in requested:
            return
        if item.month in found:
            raise ValueError(f'{item.month} 원본이 중복됩니다. input.formats 또는 원본 폴더를 조정해 주세요: {found[item.month].label}, {item.label}')
        found[item.month] = item
    for path in sorted(paths):
        if not path.is_file():
            continue
        if path.suffix.lower() == '.csv' and 'csv' in formats:
            match = RAW_NAME.fullmatch(path.name)
            if match:
                add(InputFile(match[1], path))
        elif path.suffix.lower() == '.parquet' and 'parquet' in formats:
            match = re.fullmatch(r'(?:native_pop_|cb_native_50cell_)([0-9]{4}(?:0[1-9]|1[0-2]))\.parquet', path.name, re.I)
            if match:
                add(InputFile(match[1], path))
        elif path.suffix.lower() == '.zip' and 'zip' in formats:
            with zipfile.ZipFile(path) as archive:
                for entry in archive.infolist():
                    name = entry.filename.replace('\\', '/')
                    match = RAW_NAME.fullmatch(name.rsplit('/', 1)[-1])
                    if not entry.is_dir() and match:
                        if entry.flag_bits & 1:
                            raise ValueError(f'암호화된 원본 ZIP은 지원하지 않습니다: {path}')
                        add(InputFile(match[1], path, entry.filename))
    return [found[m] for m in config['months'] if m in found], [m for m in config['months'] if m not in found]


@contextmanager
def open_input(item):
    if item.member is None:
        with item.path.open('rb') as stream:
            yield stream
    else:
        with zipfile.ZipFile(item.path) as archive, archive.open(item.member) as stream:
            yield stream


def source_dtype():
    result = {key: str for key in ['ETL_YMD', 'GRID_ID', 'ADMI_CD', 'TIME']}
    result.update({key.lower(): value for key, value in result.copy().items()})
    for gender in ['M', 'F', 'm', 'f']:
        result.update({f'{gender}{age:02d}': str for age in range(0, 75, 5)})
    return result


def input_chunks(item, config):
    if item.path.suffix.lower() == '.parquet':
        import pyarrow.parquet as pq
        for batch in pq.ParquetFile(item.path).iter_batches(batch_size=config['processing']['chunk_size']):
            yield batch.to_pandas()
    else:
        with open_input(item) as stream:
            with pd.read_csv(stream, chunksize=config['processing']['chunk_size'], dtype=source_dtype(),
                             engine='python', encoding=config['input']['encoding']) as reader:
                yield from reader


def load_core(development_source=False):
    from .pipeline import core_path
    path = core_path(CORE_NAME)
    spec = util.spec_from_file_location(CORE_NAME, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f'생활인구 코어를 불러올 수 없습니다: {path}')
    core = util.module_from_spec(spec)
    sys.modules[CORE_NAME] = core
    spec.loader.exec_module(core)
    return core


def plan(config):
    files, missing = discover_inputs(config)
    out = Path(config['output']['directory'])
    return files, {'input_directory': config['input']['directory'], 'output_directory': str(out),
                   'start': config['period']['start'], 'end': config['period']['end'],
                   'expected_months': len(config['months']), 'found_months': [f.month for f in files],
                   'missing_months': missing, 'existing_outputs': [f.month for f in files if (out / f'native_pop_{f.month}.parquet').exists()],
                   'allow_partial': config['period']['allow_partial']}


def process(config, core):
    files, check = plan(config)
    if not files:
        raise ValueError('처리 기간에 해당하는 생활인구 원본이 없습니다.')
    if check['missing_months'] and not config['period']['allow_partial']:
        raise ValueError('처리 기간의 생활인구 원본 누락: ' + ', '.join(check['missing_months']))
    if check['existing_outputs'] and config['output']['existing'] == 'error':
        raise FileExistsError('결과 파일이 이미 있습니다: ' + ', '.join(check['existing_outputs']))
    out = Path(config['output']['directory'])
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for item in files:
        target = out / f'native_pop_{item.month}.parquet'
        if target.exists() and config['output']['existing'] == 'skip':
            results.append({'month': item.month, 'status': 'skipped_existing', 'output': str(target)})
            continue
        frames = []
        rows = chunks = 0
        if config['input'].get('representation') == 'adm_aggregate':
            from .hub_living import _validate_seed
            if item.path.suffix.lower() != '.parquet':
                raise ValueError('행정동 집계 입력은 Parquet여야 합니다.')
            frame = pd.read_parquet(item.path)
            if not set(core.GROUP_KEYS + [core.VALUE_COLUMN]) <= set(frame.columns):
                raise ValueError('행정동 생활인구 집계 컬럼이 맞지 않습니다.')
            _validate_seed(frame, core.GROUP_KEYS, item.month)
            rows, chunks = len(frame), 1
        else:
            for chunk in input_chunks(item, config):
                rows += len(chunk)
                frames.append(core.transform_chunk(chunk, item.month))
                chunks += 1
                del chunk
                if chunks % config['processing']['flush_every'] == 0:
                    frames = [core.collapse(frames)]
                gc.collect()
            frame = core.collapse(frames)
        if not chunks or not rows:
            raise ValueError(f'생활인구 원본이 비어 있습니다: {item.label}')
        if frame.empty:
            raise ValueError(f'원본 처리 결과가 0행입니다: {item.label}')
        temporary = out / ('.' + target.stem + '.' + uuid.uuid4().hex + '.tmp.parquet')
        try:
            frame.to_parquet(temporary, index=False, engine='pyarrow', compression=config['output']['compression'])
            if target.exists() and config['output']['existing'] != 'overwrite':
                raise FileExistsError(f'처리 중 결과 파일이 생성되었습니다: {target}')
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        result = {'month': item.month, 'status': 'written', 'input_rows': rows, 'output_rows': len(frame),
                  'source': item.label, 'output': str(target)}
        results.append(result)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        del frame, frames
        gc.collect()
    return {'complete_period': not check['missing_months'], 'missing_months': check['missing_months'], 'results': results}
