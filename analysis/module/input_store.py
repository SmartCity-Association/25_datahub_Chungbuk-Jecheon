"""Receive immutable input files and publish complete, portable model snapshots."""
from contextlib import ExitStack
from datetime import datetime, timezone
import glob
import json
from pathlib import Path
import re
import shutil
import tempfile
import uuid

from . import hub_sources as hub


def data_root(cfg):
    value = cfg.get('input', {}).get('data_directory')
    return hub._resolve(Path(cfg['_settings_file']).parent, value) if value else Path(__file__).resolve().parents[1] / 'data'


def store_root(cfg):
    return data_root(cfg) / 'received'


def now():
    return datetime.now(timezone.utc).isoformat()


def contained(base, value):
    path = (base / value).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError('데이터 저장 위치 밖의 경로는 사용할 수 없습니다.')
    return path


def _contract(spec):
    allowed = {'table', 'stage', 'delivery', 'transform', 'columns', 'types', 'depends_on', 'allow_empty',
               'required_columns', 'null_metadata', 'representation', 'month', 'seed_revision',
               'encoding', 'crs', 'target_crs', 'geometry_column', 'chunk_size'}
    return {key: value for key, value in spec.items() if key in allowed}


def _validate_entry(root, item):
    if item.get('scope') in ('sample', 'partial'):
        raise ValueError('표본·부분 자료를 전체 분석 입력으로 사용할 수 없습니다.')
    if not item.get('files'):
        raise ValueError('수신 데이터 파일 목록이 비어 있습니다.')
    result = dict(item)
    result['files'] = []
    for record in item['files']:
        file = contained(root, record['path'])
        if not file.is_file() or file.stat().st_size != record['size'] or hub.digest(file) != record['sha256']:
            raise ValueError('수신 데이터 누락·손상: ' + str(file))
        result['files'].append({**record, 'path': str(file)})
    if item['table'].startswith('living_population_') and any(Path(f['path']).suffix.lower() != '.parquet' for f in result['files']):
        raise ValueError('생활인구 저장 자료는 Parquet만 허용합니다.')
    return result


def _bootstrap(cfg):
    value = cfg.get('input', {}).get('bootstrap_manifest')
    file = hub._resolve(Path(cfg['_settings_file']).parent, value) if value else data_root(cfg) / 'bootstrap/manifest.json'
    if not file.is_file():
        return {}, []
    if not file.is_relative_to(data_root(cfg).resolve()):
        raise ValueError('초기 데이터 목록도 data 폴더 안에 있어야 합니다.')
    manifest = json.loads(file.read_text(encoding='utf-8'))
    selected = {}
    for item in manifest.get('datasets', []):
        if cfg['model'] not in item['models']:
            continue
        if item['table'] in selected:
            raise ValueError('초기 데이터 목록의 모델·데이터가 중복됩니다: ' + item['table'])
        selected[item['table']] = item
    return selected, manifest.get('missing', [])


def load(cfg, version=None, *, verify=True, check_catalog=True, progress=None):
    root = store_root(cfg)
    if version is None:
        active = root / cfg['model'] / 'current.json'
        if not active.is_file():
            raise FileNotFoundError('수신 완료 자료가 없습니다. 먼저 receive_data.py를 실행해 주세요.')
        version = json.loads(active.read_text(encoding='utf-8'))['version']
    if not re.fullmatch('[a-f0-9]{64}', version):
        raise ValueError('수신 버전 형식이 올바르지 않습니다.')
    file = root / cfg['model'] / 'snapshots' / (version + '.json')
    value = json.loads(file.read_text(encoding='utf-8'))
    if value.get('status') != 'complete' or value.get('version') != version or value.get('model') != cfg['model']:
        raise ValueError('완료되지 않았거나 모델이 다른 수신 버전입니다.')
    expected_version = hub.signature({'model': value['model'], 'period': value['period'],
        'datasets': {key: item['version'] for key, item in value['datasets'].items()}})
    if expected_version != version:
        raise ValueError('수신 버전 목록의 내용이 변경되었습니다.')
    expected = {spec['table'] for spec in hub.catalog_entries(cfg)}
    if check_catalog and set(value['datasets']) != expected:
        raise ValueError('선택한 수신 버전의 데이터 목록이 현재 모델·기간과 다릅니다. 다시 수신해 주세요.')
    if check_catalog and value['period'] != cfg['period']:
        raise ValueError('수신 버전의 처리 기간이 설정과 다릅니다. 다시 수신해 주세요.')
    value['_manifest_file'] = str(file)
    if verify:
        checked = {}
        for key, item in value['datasets'].items():
            if progress is not None:
                progress({'phase': 'input_check', 'dataset': key, 'status': 'checking'})
            checked[key] = _validate_entry(data_root(cfg), item)
        value['datasets'] = checked
    return value


def _save_object(cfg, spec, files, source_hash, remote):
    if not files or not spec.get('allow_empty', False) and any(file.stat().st_size == 0 for file in files):
        raise ValueError('수신 데이터가 비어 있습니다: ' + spec['table'])
    names = [file.name for file in files]
    if len(names) != len(set(names)):
        raise ValueError('같은 수신 데이터 안의 저장 파일명이 중복됩니다.')
    content = [(file.name, file.stat().st_size, hub.digest(file)) for file in files]
    contract = _contract(spec)
    version = hub.signature({'content': content, 'contract': contract, 'source': source_hash})
    directory = store_root(cfg) / 'objects' / spec['table'] / version
    directory.mkdir(parents=True, exist_ok=True)
    records = []
    for source, (_, size, checksum) in zip(files, content, strict=True):
        target = directory / source.name
        if target.exists():
            if hub.digest(target) != checksum:
                raise ValueError('동일 버전의 기존 수신 파일이 손상되었습니다: ' + str(target))
        else:
            temporary = directory / ('.' + uuid.uuid4().hex + '.part')
            try:
                shutil.copyfile(source, temporary)
                if hub.digest(temporary) != checksum:
                    raise ValueError('수신 파일 복사 중 내용이 변경되었습니다.')
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        records.append({'path': target.relative_to(data_root(cfg)).as_posix(), 'size': size, 'sha256': checksum})
    return {'table': spec['table'], 'version': version, 'contract': contract, 'scope': 'configured_inputs',
            'source_settings_hash': source_hash, 'files': records, **remote}


def _bootstrap_entry(cfg, seed, spec):
    verified = _validate_entry(data_root(cfg), seed)
    entry = {key: value for key, value in seed.items() if key != 'models'}
    # Bootstrap data already has its own representation, not the future API's column mapping.
    entry['contract'] = _contract(entry['contract'])
    if entry['contract'].get('table') != spec['table']:
        raise ValueError('초기 자료의 데이터 식별자가 계약과 다릅니다.')
    if entry['contract'].get('representation') in ('adm_aggregate', 'poi_aggregate'):
        keys = ['stdr_ym', 'wkday_nm', 'adstr_dong_cd', 'tmzon_cd', 'gndr', 'age_group']
        if entry['contract']['representation'] == 'poi_aggregate':
            keys.insert(0, 'area_name')
        entry['contract'].setdefault('required_columns', keys + ['popltn_cnt'])
        entry['contract'].setdefault('types', {**{key: 'VARCHAR' for key in keys},
                                               'tmzon_cd': 'INTEGER', 'popltn_cnt': 'DOUBLE'})
    entry['version'] = hub.signature({'files': [(f['sha256'], f['size']) for f in verified['files']],
                                      'contract': entry['contract']})
    return entry


def datasrc_inputs(cfg, selected):
    from .datasrc import Source

    location = cfg.get('input', {}).get('datasrc')
    if not location:
        raise ValueError('Set a datasrc mapping file first')
    source = Source(hub._resolve(Path(cfg['_settings_file']).parent, location))
    configured = [spec for spec in selected if spec['table'] in source.datasets]
    if not configured:
        raise ValueError('No datasrc mappings apply to the selected model and period')
    for spec in configured:
        key = spec['table']
        if spec['stage'] == 'resource':
            raise ValueError('Binary reference resources must be supplied as files: ' + key)
        columns = source.datasets[key]['columns']
        mapping = spec.get('columns', {})
        if spec['stage'] == 'preprocessed':
            missing = ((set(mapping) - columns.keys()) |
                       (set(spec.get('required_columns', [])) - {mapping.get(col, col) for col in columns}))
            if missing:
                raise ValueError('datasrc projection is missing analysis input columns: '
                                 + key + ': ' + ', '.join(sorted(missing)))
    return source, configured


def check_datasrc(cfg, *, datasets=None):
    if not hub.enabled(cfg):
        raise ValueError('This model does not use the catalog-backed datasrc input')
    selected = hub.catalog_entries(cfg)
    source, configured = datasrc_inputs(cfg, selected)
    mapped = {spec['table'] for spec in configured}
    requested = set(datasets or mapped)
    if requested - mapped:
        raise ValueError('Missing datasrc mappings: ' + ', '.join(sorted(requested - mapped)))
    with source.session() as cursor:
        checks = [source.check(cursor, key) for key in sorted(requested)]
    return {'model': cfg['model'], 'schema': source.schema, 'checked': checks,
            'not_mapped': sorted({spec['table'] for spec in selected} - mapped)}


def receive(cfg, *, datasets=None, offline=False):
    if not hub.enabled(cfg):
        raise ValueError('receive_data.py는 데이터허브 입력 모드에서 사용합니다.')
    selected = hub.catalog_entries(cfg)
    keys = [spec['table'] for spec in selected]
    if len(set(keys)) != len(keys) or not keys:
        raise ValueError('모델별 수신 데이터 식별자가 중복되거나 비어 있습니다.')
    requested = set(datasets or keys)
    if requested - set(keys):
        raise ValueError('현재 모델에 없는 데이터: ' + ', '.join(sorted(requested - set(keys))))
    source = (datasrc_inputs(cfg, selected)[0]
              if not offline and cfg['input'].get('datasrc') else None)
    bootstrap, _ = _bootstrap(cfg)
    root = store_root(cfg)
    root.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:12]
    run_file = root / cfg['model'] / 'runs' / (run_id + '.json')
    log = {'run_id': run_id, 'model': cfg['model'], 'started_at': now(), 'status': 'running', 'datasets': {}}
    result = {'model': cfg['model'], 'period': cfg['period'], 'status': 'complete', 'created_at': now(), 'datasets': {}}
    current_table = None
    with hub._lock(root), ExitStack() as stack:
        db_cursor = None
        old = load(cfg, verify=False, check_catalog=False)['datasets'] if (root / cfg['model'] / 'current.json').is_file() else {}
        hub.atomic_json(run_file, log)
        try:
            for spec in selected:
                current_table = key = spec['table']
                if not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', key):
                    raise ValueError('수신 데이터 식별자가 올바르지 않습니다.')
                if spec.get('delivery', 'snapshot') != 'snapshot':
                    raise ValueError('증분 행은 키·삭제 규칙 확정 전에는 사용할 수 없습니다.')
                if spec.get('reference_files'):
                    raise ValueError('참조파일은 resources와 depends_on으로 등록해야 수신 버전에 함께 고정됩니다: ' + key)
                previous = old.get(key)
                if previous:
                    _validate_entry(data_root(cfg), previous)
                elif key in bootstrap:
                    previous = _bootstrap_entry(cfg, bootstrap[key], spec)
                local = sorted({Path(p) for pattern in spec.get('files', [])
                                for p in glob.glob(str(hub._resolve(hub.settings(cfg)[0].parent, pattern)))})
                configured_db = source is not None and key in source.datasets
                configured_http = source is None and bool(spec.get('http', {}).get('url'))
                configured = configured_db or configured_http or local
                if key not in requested or offline or not configured:
                    if not previous:
                        raise FileNotFoundError('기존·초기 데이터가 없습니다: ' + key)
                    if not offline and key in requested and not configured and key not in bootstrap and not spec.get('reuse_cached_when_source_absent', False):
                        raise FileNotFoundError('수신 경로가 없습니다. 기존 자료 재사용은 --offline 또는 명시적 정책으로 선택해 주세요: ' + key)
                    item = previous
                    status = 'bootstrap' if key not in old else 'retained'
                    reason = 'offline' if offline else 'not_selected' if key not in requested else 'no_upstream_bootstrap'
                else:
                    source_hash = hub.signature({k: v for k, v in spec.items() if k not in ('models',)})
                    remote = {}
                    # Downloads stay outside data until complete; population CSV/ZIP is never retained there.
                    if configured_db:
                        source_hash = hub.signature({'contract': source_hash, 'datasrc': source.definition(key)})
                    with tempfile.TemporaryDirectory(prefix='analysis_receive_') as temporary:
                        work = Path(temporary)
                        if configured_db:
                            if db_cursor is None:
                                db_cursor = stack.enter_context(source.session())
                            files, remote = source.export(db_cursor, key, work, allow_empty=spec.get('allow_empty', False))
                        elif configured_http:
                            valid = previous if previous and previous.get('source_settings_hash') == source_hash else {}
                            files, remote = hub._receive_http(spec['http'], work,
                                _validate_entry(data_root(cfg), valid) if valid else {})
                        else:
                            files = local
                        if files is None:
                            if not previous:
                                raise ValueError('304 응답에 대응하는 기존 자료가 없습니다.')
                            item, status, reason = previous, 'unchanged', 'http_304'
                        else:
                            effective = dict(spec)
                            if key.startswith('living_population_'):
                                if spec.get('stage') == 'raw' and any(p.suffix.lower() != '.parquet' for p in files):
                                    files = hub._raw_transform(cfg, spec, files, work)
                                    effective.update(stage='preprocessed', representation='grid_wide')
                                if any(p.suffix.lower() != '.parquet' for p in files):
                                    raise ValueError('생활인구 수신 자료는 Parquet로 저장해야 합니다.')
                                effective['stage'] = 'preprocessed'
                                effective.setdefault('representation', 'grid_wide')
                            item = _save_object(cfg, effective, files, source_hash, remote)
                            status = 'unchanged' if previous and item['version'] == previous['version'] else 'updated'
                            reason = 'same_content' if status == 'unchanged' else 'received'
                result['datasets'][key] = item
                log['datasets'][key] = {'status': status, 'reason': reason, 'version': item['version'],
                                         'files': len(item['files']), 'bytes': sum(f['size'] for f in item['files'])}
                hub.atomic_json(run_file, log)
            result['version'] = hub.signature({'model': cfg['model'], 'period': cfg['period'],
                'datasets': {key: item['version'] for key, item in result['datasets'].items()}})
            version_file = root / cfg['model'] / 'snapshots' / (result['version'] + '.json')
            if not version_file.exists():
                hub.atomic_json(version_file, result)
            hub.atomic_json(root / cfg['model'] / 'current.json', {'version': result['version'], 'completed_at': now()})
            log.update(status='complete', version=result['version'], completed_at=now())
            hub.atomic_json(run_file, log)
        except BaseException as exc:
            log.update(status='failed', failed_dataset=current_table, error_type=type(exc).__name__, completed_at=now())
            hub.atomic_json(run_file, log)
            raise
    return {'model': cfg['model'], 'version': result['version'], 'run_id': run_id,
            'manifest': str(version_file), 'datasets': log['datasets'], 'status': 'complete'}


def versions(cfg):
    directory = store_root(cfg) / cfg['model'] / 'snapshots'
    return [{'version': p.stem, 'created_at': value['created_at'], 'datasets': len(value['datasets'])}
            for p in sorted(directory.glob('*.json'))
            for value in [json.loads(p.read_text(encoding='utf-8'))] if value.get('status') == 'complete']
