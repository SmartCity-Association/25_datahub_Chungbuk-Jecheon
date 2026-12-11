"""Merge verified API inputs into immutable analysis snapshots."""

from contextlib import ExitStack, closing
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sqlite3
import tempfile

from . import api_apartment_inputs as apartment, api_collection as api
from . import api_bulk_inputs as bulk
from . import api_facility_inputs as facility, api_resident_inputs as resident
from . import api_housing_inputs as housing, api_kosis_inputs as kosis
from . import api_land_inputs as land
from . import api_monthly_inputs as monthly, api_purpose_od_inputs as purpose_od
from . import api_transport_inputs as transport
from . import api_store_inputs as business
from . import hub_sources as hub, input_store as store


FOREIGNERS = 'tn_rgst_frgnr_rgn_age_stat'
KEY = ('stdr_yr', 'adstr_dong_cd', 'gndr_se_cd')
LABELS = ('ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'gndr_se_nm')
MEASURE = 'rgst_frgnr_cnt'
MAX_SMALL_TABLE_ROWS = 100_000


@dataclass(frozen=True)
class InputSpec:
    table: str
    key: tuple[str, ...]
    text: tuple[str, ...]
    counts: tuple[str, ...] = ()
    aliases: dict[str, str] = field(default_factory=dict)
    nullable: tuple[str, ...] = ()
    decimals: dict[str, tuple[int, int]] = field(default_factory=dict)
    revision: bool = False
    signed: tuple[str, ...] = ()
    dates: tuple[str, ...] = ()


INDUSTRY_FIELDS = {
    'induty_lclas_cd': 'ry_l_cd', 'induty_lclas_nm': 'ry_l_nm',
    'induty_mlsfc_cd': 'ry_m_cd', 'induty_mlsfc_nm': 'ry_m_nm',
    'induty_sclas_cd': 'ry_s_cd', 'induty_sclas_nm': 'ry_s_nm',
    'ksic_cl_no': 'classification_revision',
    'ksic_lclas_cd': 'ksic_large_code', 'ksic_lclas_nm': 'ksic_large_name',
    'ksic_mlsfc_cd': 'ksic_middle_code', 'ksic_mlsfc_nm': 'ksic_middle_name',
    'ksic_sclas_cd': 'ksic_small_code', 'ksic_sclas_nm': 'ksic_small_name',
}
MOVEMENT_COUNTS = tuple(f'{direction}_{measure}_cnt' for direction in ('mvin', 'mvout')
                        for measure in ('popltn', 'hh', 'male_indv', 'female_indv'))
REGION_YEAR = ('sgg_cd', 'stdr_yr')
KOSIS_FIELDS = (*REGION_YEAR, 'ctpv_nm', 'sgg_nm')
KOSIS_GROUP = ('grp_nm',)

SPECS = {
    '03': InputSpec(FOREIGNERS, KEY, (*KEY, *LABELS), (MEASURE,), nullable=LABELS[1:]),
    '13': InputSpec('tn_induty_ksic_map_stat',
                    ('induty_lclas_cd', 'induty_mlsfc_cd', 'induty_sclas_cd', 'ksic_cl_no'),
                    tuple(name for name in INDUSTRY_FIELDS if name != 'ksic_cl_no'),
                    aliases=INDUSTRY_FIELDS, revision=True),
    '28': InputSpec('tn_cadastral_stat', ('stdr_yr', 'ctpv_cd', 'sgg_cd', 'land_ctg_cd'),
                    ('stdr_yr', 'ctpv_cd', 'ctpv_nm', 'sgg_cd', 'sgg_nm', 'land_ctg_cd', 'land_ctg_nm'),
                    ('lot_cnt',), nullable=('ctpv_cd', 'sgg_cd', 'sgg_nm'), decimals={'land_area': (20, 1)}),
    '32': InputSpec('tn_adstr_stdg_dong_map', ('adstr_dong_cd', 'stdg_dong_cd'),
                    ('adstr_dong_cd', 'stdg_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'dong_ri_nm',
                     'crt_ymd', 'del_ymd', 'use_yn'), nullable=('ctpv_nm', 'sgg_nm', 'emd_nm', 'dong_ri_nm',
                     'crt_ymd', 'del_ymd', 'crt_dt', 'del_dt'), dates=('crt_dt', 'del_dt')),
    '33': InputSpec('tn_biz_emply_stat', (*REGION_YEAR, 'induty_cl_cd', 'size_cl_cd'),
                    (*KOSIS_FIELDS, 'tbl_id', 'induty_cl_cd', 'induty_cl_nm', 'size_cl_cd', 'size_cl_nm'),
                    kosis.BIZ_METRICS, nullable=('sgg_nm',)),
    '34': InputSpec('tn_fsc_indep_rt_stat', (*REGION_YEAR, *KOSIS_GROUP), (*KOSIS_FIELDS, *KOSIS_GROUP),
                    nullable=('sgg_nm',), decimals={'fsc_indep_rt': (5, 2)}),
    '35': InputSpec('tn_cbn_fsc_indep_rt_stat', (*REGION_YEAR, *KOSIS_GROUP), (*KOSIS_FIELDS, *KOSIS_GROUP),
                    nullable=('sgg_nm',), decimals={'fsc_indep_rt': (5, 2)}),
    '37': InputSpec('tn_brth_rt_stat', (*REGION_YEAR, *KOSIS_GROUP), (*KOSIS_FIELDS, *KOSIS_GROUP),
                    nullable=('sgg_nm',), decimals={'crd_brth_rt': (5, 2)}),
    '38': InputSpec('tn_youth_mvmn_rt_stat', REGION_YEAR, KOSIS_FIELDS, nullable=('sgg_nm',),
                    decimals={'youth_nt_mvmn_rt': (5, 2), 'youth_nt_mvmn_cnt': (18, 0),
                              'youth_midyr_popltn': (18, 1)},
                    signed=('youth_nt_mvmn_rt', 'youth_nt_mvmn_cnt')),
    '41': InputSpec('tn_jecheon_inout_popltn_stat', ('stdr_yr', 'emd_nm'),
                    ('stdr_yr', 'ctpv_nm', 'sgg_cd', 'sgg_nm', 'adstr_dong_cd', 'emd_nm'),
                    MOVEMENT_COUNTS),
}
SUPPORTED = {**{dataset: spec.table for dataset, spec in SPECS.items()},
             '07': business.TABLE, '09': transport.TABLE, '11': apartment.TABLE, '14': resident.TABLE, '20': housing.TABLE,
             **purpose_od.TABLES, **monthly.TABLES, **bulk.TABLES,
             **dict.fromkeys(land.DATASETS, land.TABLE),
             **{dataset: entry[0] for dataset, entry in facility.TABLES.items()}}


def _invalid(dataset, field):
    return ValueError(f'{dataset} API 데이터의 항목 값이 분석 입력 계약과 다릅니다: {field}')


def _entities(dataset, source, *, max_rows=MAX_SMALL_TABLE_ROWS):
    with closing(sqlite3.connect(source.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        for index, (body,) in enumerate(db.execute('SELECT body FROM records ORDER BY id'), 1):
            if index > max_rows:
                raise ValueError(f'{dataset} 수집 데이터가 분석 병합 상한을 초과했습니다.')
            yield json.loads(body, parse_float=Decimal)


def _source_rows(dataset, source):
    spec = SPECS[dataset]
    fields = (*spec.text, *spec.counts, *spec.decimals, *spec.dates,
              *(('ksic_cl_no',) if spec.revision else ()))
    patterns = {'stdr_yr': r'[0-9]{4}', 'adstr_dong_cd': r'[0-9]{10}',
                'stdg_dong_cd': r'[0-9]{10}', 'gndr_se_cd': r'[A-Za-z0-9]', 'ctpv_cd': r'[0-9]{2}',
                'sgg_cd': r'[0-9]{5}', 'crt_ymd': r'[0-9]{8}', 'del_ymd': r'[0-9]{8}', 'use_yn': r'[YN]'}
    with closing(_entities(dataset, source)) as entities:
        records = (kosis.transform(dataset, entities) if dataset in kosis.TABLE_IDS else
                   ({name: api.value(entity, spec.aliases.get(name, name)) for name in fields}
                    for entity in entities))
        for row in records:
            for name in spec.text:
                value = row[name]
                if name in spec.nullable and value is None:
                    continue
                if name in patterns:
                    if type(value) not in (str, int) or not re.fullmatch(patterns[name], str(value)):
                        raise _invalid(dataset, name)
                    row[name] = str(value)
                elif not isinstance(value, str) or (name not in spec.nullable and not value.strip()):
                    raise _invalid(dataset, name)
            for name in spec.counts:
                value = row[name]
                if type(value) not in (str, int) or not re.fullmatch(r'[0-9]{1,19}', str(value)):
                    raise _invalid(dataset, name)
                row[name] = int(value)
                if row[name] > 2**63 - 1:
                    raise _invalid(dataset, name)
            for name, (precision, scale) in spec.decimals.items():
                try:
                    if type(row[name]) not in (str, int, Decimal):
                        raise InvalidOperation
                    value = Decimal(row[name])
                    if (not value.is_finite() or (name not in spec.signed and value < 0)
                            or abs(value) >= 10**(precision - scale)
                            or value.quantize(Decimal(1).scaleb(-scale)) != value):
                        raise InvalidOperation
                    row[name] = value
                except InvalidOperation:
                    raise _invalid(dataset, name) from None
            for name in spec.dates:
                if row[name] is None and name in spec.nullable:
                    continue
                try:
                    row[name] = date.fromisoformat(row[name])
                except (TypeError, ValueError):
                    raise _invalid(dataset, name) from None
                if row[name].strftime('%Y%m%d') != row[name.replace('_dt', '_ymd')]:
                    raise _invalid(dataset, name)
            if spec.revision:
                if type(row['ksic_cl_no']) not in (str, int) or str(row['ksic_cl_no']) != '11':
                    raise _invalid(dataset, 'ksic_cl_no')
                row['ksic_cl_no'] = 11
            if dataset == '28' and (row['ctpv_cd'], row['land_ctg_cd'], row['land_ctg_nm']) != ('43', '00', '계'):
                raise _invalid(dataset, '충북 지적통계 합계 범위')
            if dataset == '28' and (row['sgg_cd'] is None) != (row['sgg_nm'] is None):
                raise _invalid(dataset, '시군구 코드·명칭')
            if dataset == '41' and (row['sgg_cd'] != '43150' or not row['adstr_dong_cd'].startswith('43150')):
                raise _invalid(dataset, '제천시 전입·전출 범위')
            yield row


def merge_input(dataset, baseline, source, work):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if dataset in facility.TABLES:
        with closing(_entities(dataset, source)) as entities:
            return facility.merge(dataset, baseline, entities, work)
    if dataset == '07':
        with closing(_entities(dataset, source, max_rows=1_000_000)) as entities:
            return business.merge(baseline, entities, work)
    if dataset in land.DATASETS:
        with closing(_entities(dataset, source, max_rows=500_000)) as entities:
            return land.merge(baseline, [entities], work)
    if dataset == '14':
        with closing(_entities(dataset, source, max_rows=2_000_000)) as entities:
            return resident.merge(baseline, entities, work)
    if dataset == '09':
        with closing(_entities(dataset, source, max_rows=1_000_000)) as entities:
            return transport.merge(baseline, entities, work)
    if dataset == '20':
        with closing(_entities(dataset, source)) as entities:
            return housing.merge(baseline, entities, work, max_rows=MAX_SMALL_TABLE_ROWS)
    if dataset == '11':
        with closing(_entities(dataset, source)) as entities:
            return apartment.merge(baseline, entities, work)
    if dataset in purpose_od.TABLES:
        with closing(_entities(dataset, source, max_rows=1_000_000)) as entities:
            return purpose_od.merge(dataset, baseline, entities, work)
    if dataset in monthly.TABLES:
        with closing(_entities(dataset, source, max_rows=300_000)) as entities:
            return monthly.merge(dataset, baseline, entities, work)

    spec = SPECS[dataset]

    def indexed(rows, label, *, allow_identical=False):
        result = {}
        for row in rows:
            key = tuple(row[k] for k in spec.key)
            if allow_identical and key in result and result[key] == row:
                continue
            if key in result or any(not value and not (value is None and name in spec.nullable)
                                    for name, value in zip(spec.key, key, strict=True)):
                raise ValueError(f'{dataset} 병합 키가 중복되거나 비어 있습니다: {label}')
            result[key] = row
        return result

    fields = ([(name, pa.string()) for name in spec.text]
              + [(name, pa.int64()) for name in spec.counts]
              + [(name, pa.decimal128(*shape)) for name, shape in spec.decimals.items()]
              + [(name, pa.date32()) for name in spec.dates])
    if spec.revision:
        fields.append(('ksic_cl_no', pa.int16()))
    schema = pa.schema([*fields, ('reg_dt', pa.timestamp('us'))])
    if not baseline:
        raise ValueError(f'{dataset} 기존 분석 입력이 비어 있습니다.')
    if sum(pq.read_metadata(p).num_rows for p in baseline) > MAX_SMALL_TABLE_ROWS:
        raise ValueError(f'{dataset} 기존 데이터가 소규모 병합 상한을 초과했습니다.')
    existing = [pq.read_schema(p).names for p in baseline]
    if any(set(names) != set(schema.names) for names in existing):
        raise ValueError(f'{dataset} 기존 분석 입력의 컬럼이 병합 계약과 다릅니다.')
    schema = pa.schema([schema.field(name) for name in existing[0]])
    rows = indexed((row for file in baseline
                    for row in pq.read_table(file, columns=schema.names).cast(schema).to_pylist()), 'baseline')
    incoming = indexed(_source_rows(dataset, source), 'api', allow_identical=dataset in kosis.TABLE_IDS)
    incoming = kosis.scope_incoming(dataset, rows, incoming)
    if not incoming:
        if dataset == '33':
            return None, {'new': 0, 'corrected': 0, 'eligible_input': 0}
        raise ValueError(f'{dataset} 수집 데이터가 비어 있습니다.')
    new = corrected = 0
    for key, row in incoming.items():
        before = rows.get(key)
        if before is None:
            new += 1
        elif any(before[k] != value for k, value in row.items()):
            corrected += 1
        rows[key] = {**row, 'reg_dt': before['reg_dt'] if before else None}
    changes = {'new': new, 'corrected': corrected}
    if not (new or corrected):
        return None, changes
    if len(rows) > MAX_SMALL_TABLE_ROWS:
        raise ValueError(f'{dataset} 병합 결과가 소규모 병합 상한을 초과했습니다.')
    target = work / (spec.table + '.parquet')
    ordered = sorted(rows, key=lambda key: tuple((v is not None, v) for v in key))
    pq.write_table(pa.Table.from_pylist([rows[key] for key in ordered], schema=schema), target, compression='zstd')
    return target, changes


def merge_foreigners(baseline, source, work):
    return merge_input('03', baseline, source, work)


def _apply_bulk(cfg, dataset, previous_entry, receipts, work):
    from collections import Counter
    from contextlib import nullcontext
    import pyarrow.parquet as pq

    versions = [item[1] for item in sorted(receipts)]
    provenance = {'base': previous_entry['version'], 'adapter': hub.digest(Path(bulk.__file__)),
                  'bridge': hub.digest(Path(__file__))}
    cache_key = hub.signature({**provenance, 'api_versions': versions})
    cached = store.store_root(cfg) / 'api_prepared' / (cache_key + '.json')
    if cached.is_file():
        saved = json.loads(cached.read_text(encoding='utf-8'))
        result = saved['entry']
        if all(store.contained(store.data_root(cfg), f['path']).is_file() for f in result['files']):
            return result, saved['changes']
    previous = store._validate_entry(store.data_root(cfg), previous_entry)
    baseline = [Path(f['path']) for f in previous['files']]
    if previous['contract'].get('stage') != 'preprocessed' or any(f.suffix.lower() != '.parquet' for f in baseline):
        raise ValueError('기존 대용량 분석 입력이 전처리 완료 Parquet이 아닙니다.')
    contract = previous['contract']
    if dataset == '42':
        contract = {**contract, 'representation': 'grid_wide',
                    'required_columns': ['etl_ymd', 'grid_id', 'admi_cd', 'time'], 'columns': {}, 'types': {}}
    if not receipts:
        return previous_entry, {'new': 0, 'corrected': 0}
    if previous.get('api_versions') == versions:
        return previous_entry, {'new': 0, 'corrected': 0}
    changes = {'new': 0, 'corrected': 0}
    kept_files = []
    changed_periods = {}
    if dataset != '42':
        field = bulk.PERIOD_FIELDS[dataset]
        requested = {item[0] for item in receipts}
        file_counts = [bulk.period_counts(path, field, requested) for path in baseline]
        existing = sum(file_counts, Counter())
        withheld = [item[0] for item in receipts if item[4] < existing[item[0]]]
        if withheld:
            changes['withheld_periods'] = sorted(withheld)
        receipts = [item for item in receipts if item[0] not in withheld]
        if not receipts:
            return previous_entry, changes
        changed_periods = {item[0] for item in receipts if existing[item[0]]}
        changes['corrected'] = sum(existing[scope] for scope in changed_periods)
        for path, file_record, counts in zip(baseline, previous_entry['files'], file_counts, strict=True):
            if changed_periods.isdisjoint(counts):
                kept_files.append(file_record)
    schema = bulk.schema_for(dataset, baseline)
    paths, total = [], 0
    monthly = work / (previous['table'] + '.parquet') if dataset == '42' else None
    output = pq.ParquetWriter(monthly, schema, compression='zstd') if monthly else nullcontext()
    with output as monthly_writer:
        for scope, _, db_file, _, rows in sorted(receipts):
            path = monthly or work / (previous['table'] + '_' + scope + '.parquet')
            with closing(_entities(dataset, db_file, max_rows=rows)) as rows_in:
                total += bulk.write_period(dataset, scope, schema, rows, rows_in, path, monthly_writer=monthly_writer)
            if not monthly:
                paths.append(path)
    if monthly:
        paths.append(monthly)
        changes['corrected'] = total
    else:
        changes['new'] = total - changes['corrected']
        # Only files containing a replaced period require rewriting.
        for index, (path, counts) in enumerate(zip(baseline, file_counts, strict=True)):
            if not changed_periods.isdisjoint(counts):
                remainder = work / (previous['table'] + f'_history_{index}.parquet')
                if bulk.retain_other_periods(path, field, changed_periods, remainder):
                    paths.append(remainder)
    applied = [item[1] for item in sorted(receipts)]
    source = hub.signature({**provenance, 'api_versions': applied})
    additional = store._save_object(cfg, contract, paths, source, {'api_versions': applied})
    if dataset != '42':
        additional['files'] = [*kept_files, *additional['files']]
        additional['version'] = hub.signature({'previous': previous['version'], 'additional': additional['version']})
    hub.atomic_json(cached, {'entry': additional, 'changes': changes})
    return additional, changes


def prepare(cfg, api_root, sources, *, base_version=None):
    if not hub.enabled(cfg):
        raise ValueError('API 병합은 수신 완료 스냅샷을 사용하는 분석에만 적용할 수 있습니다.')
    root = store.store_root(cfg)
    with hub._lock(root):
        base = store.load(cfg, base_version, verify=False)
        entries = base['datasets'].copy()
        changes = {}
        with tempfile.TemporaryDirectory(prefix='.api_merge_', dir=root) as temporary:
            grouped = {}
            for item in sources:
                dataset, scope, version = (item[k] for k in ('dataset', 'scope', 'version'))
                table = SUPPORTED[dataset]
                if dataset == '42':
                    table = table.format(month=scope[:6])
                    if table not in entries:
                        continue
                if (table not in entries or (dataset not in ('09', '14') and dataset not in bulk.TABLES
                                             and dataset not in land.DATASETS and scope != 'full')):
                    raise ValueError('현재 분석에 적용할 수 없는 API 수집 항목입니다: ' + dataset)
                directory = api.location(api_root, dataset, scope)
                manifest = api.snapshot(directory, version)
                if manifest.get('dataset') != dataset or manifest.get('scope') != scope:
                    raise ValueError('수집본의 데이터 식별자 또는 범위가 다릅니다.')
                rows = manifest.get('rows', 0)
                if dataset in bulk.TABLES and not bulk.full_scope(dataset, scope, rows):
                    continue
                if dataset in land.DATASETS:
                    scope = dataset + ':' + scope
                    dataset = '31'
                grouped.setdefault((dataset, table), []).append((scope, version,
                    directory / 'versions' / version / 'records.sqlite3', manifest.get('completed_at', ''), rows))
            for (dataset, table), receipts in grouped.items():
                if dataset in bulk.TABLES:
                    if len({item[0] for item in receipts}) != len(receipts):
                        raise ValueError('동일한 대용량 수집 범위가 중복됩니다: ' + table)
                    if dataset == '42' and not bulk.complete_living_month(table.rsplit('_', 1)[-1], [item[0] for item in receipts]):
                        continue
                    entries[table], changes[table] = _apply_bulk(cfg, dataset, entries[table], receipts, Path(temporary))
                    continue
                if table in changes or (dataset not in ('09', '14', '31') and len(receipts) != 1):
                    raise ValueError('동일 분석 입력의 API 수집본이 중복됩니다: ' + dataset)
                previous = store._validate_entry(store.data_root(cfg), entries[table])
                files = [Path(f['path']) for f in previous['files']]
                if previous['contract'].get('stage') != 'preprocessed' or any(f.suffix.lower() != '.parquet' for f in files):
                    raise ValueError('기존 입력이 전처리 완료 Parquet이 아닙니다: ' + table)
                if dataset == '31':
                    with ExitStack() as stack:
                        sources = [stack.enter_context(closing(_entities(key, path, max_rows=500_000)))
                                   for key, _, path, _, _ in sorted(receipts, key=lambda r: (r[3], not r[0].endswith(':full')))]
                        target, counts = land.merge(files, sources, Path(temporary))
                elif dataset in ('09', '14'):
                    adapter = resident if dataset == '14' else transport
                    target, counts = adapter.merge(files, adapter.scoped_entities(
                        (scope, _entities(dataset, path, max_rows=2_000_000))
                        for scope, _, path, _, _ in sorted(receipts, key=lambda r: (r[3], len(r[0])), reverse=True)),
                        Path(temporary))
                else:
                    target, counts = merge_input(dataset, files, receipts[0][2], Path(temporary))
                changes[table] = counts
                if target is not None:
                    adapter = {'foreigners_adapter': 1} if dataset == '03' else {'api_adapter': dataset, 'revision': 1}
                    source = hub.signature({'base': entries[table]['version'], **adapter})
                    entries[table] = store._save_object(cfg, previous['contract'], [target],
                                                       source, {'api_versions': [receipt[1] for receipt in receipts]})
        version = hub.signature({'model': cfg['model'], 'period': cfg['period'],
                                 'datasets': {k: x['version'] for k, x in entries.items()}})
        if version != base['version']:
            target = root / cfg['model'] / 'snapshots' / (version + '.json')
            if not target.is_file():
                hub.atomic_json(target, {'model': cfg['model'], 'period': cfg['period'], 'status': 'complete',
                                         'version': version, 'created_at': store.now(), 'datasets': entries})
        return version, changes
