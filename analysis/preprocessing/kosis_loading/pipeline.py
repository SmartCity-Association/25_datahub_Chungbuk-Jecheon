from __future__ import annotations
import argparse
import csv
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import re
from typing import Any
from .regions import REFERENCE_PATH, load_region_index
from .rules import biz, birth_count, birth_rate, death, fiscal, move, reference, single, youth_move
ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger('kosis_loading')

@dataclass(frozen=True)
class Dataset:
    label: str
    table: str
    folder: str
    patterns: tuple[str, ...]
    table_ids: tuple[str, ...]
    required: tuple[str, ...]
    columns: tuple[str, ...]
    keys: tuple[str, ...]
BASE_FIELDS = ('TBL_ID', 'C1', 'C1_NM', 'ITM_NM', 'PRD_DE', 'DT')
FISCAL_COLUMNS = ('sgg_cd', 'ctpv_nm', 'sgg_nm', 'stdr_yr', 'grp_nm', 'fsc_indep_rt')
DATASETS = {'biz': Dataset('사업체 및 종사자', 'tn_biz_emply_stat', '사업체 및 종사자 현황', ('*.csv',), ('DT_118N_SAUPN78',), BASE_FIELDS + ('C2_NM', 'C3_NM'), tuple(biz.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr', 'induty_cl_cd', 'size_cl_cd')), 'birth_rate': Dataset('조출생률', 'tn_brth_rt_stat', '조출생률', ('전국*.csv',), ('DT_1B8000I',), BASE_FIELDS, tuple(birth_rate.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr', 'grp_nm')), 'move': Dataset('전입전출인구', 'tn_inout_popltn_stat', '전입전출인구', ('전입*.csv', '전출*.csv'), ('INH_1B26001_A022', 'INH_1B26001_A023'), BASE_FIELDS + ('C2_NM',), tuple(move.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr', 'gndr', 'inout_se_nm')), 'single': Dataset('1인가구', 'tn_one_person_hshld_stat', '1인가구', ('*.csv',), ('DT_1PL1502',), BASE_FIELDS, tuple(single.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr', 'gndr')), 'youth_move': Dataset('청년순이동', 'tn_youth_mvmn_rt_stat', '청년순이동률', ('전국*.csv',), ('DT_1YL20642',), BASE_FIELDS + ('C2_NM',), tuple(youth_move.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr')), 'fiscal': Dataset('전국 재정자립도', 'tn_fsc_indep_rt_stat', '재정자립도', ('전국*.csv',), ('DT_1YL20921',), BASE_FIELDS, FISCAL_COLUMNS, ('sgg_cd', 'stdr_yr', 'grp_nm')), 'fiscal_chungbuk': Dataset('충북 재정자립도', 'tn_cbn_fsc_indep_rt_stat', '재정자립도', ('충북*.csv',), ('DT_1YL20921',), BASE_FIELDS, FISCAL_COLUMNS, ('sgg_cd', 'stdr_yr', 'grp_nm')), 'birth_count': Dataset('출생아 수', 'tn_brth_cnt_stat', '출생아 수', ('*.csv',), ('DT_1B81A23',), BASE_FIELDS, tuple(birth_count.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr')), 'death': Dataset('사망자 수', 'tn_dcsd_mrtrt_stat', '사망자 수', ('*.csv',), ('DT_1B34E13',), ('TBL_ID', 'C2', 'C2_NM', 'C3_NM', 'ITM_NM', 'PRD_DE', 'DT'), tuple(death.INSERT_COLUMNS), ('sgg_cd', 'stdr_yr', 'gndr'))}

def resolve_inputs(dataset: Dataset, root: Path, explicit: list[Path] | None=None) -> list[Path]:
    if explicit:
        paths = [p.resolve() for p in explicit]
    else:
        directory = root / dataset.folder
        if not directory.is_dir():
            raise ValueError(f'입력 폴더가 없습니다: {directory}')
        paths = []
        for pattern in dataset.patterns:
            matches = sorted(directory.glob(pattern))
            if not matches:
                raise ValueError(f'원천 CSV가 없습니다: {directory / pattern}')
            latest: dict[str, Path] = {}
            for p in matches:
                logical = re.sub('_\\d{8}_\\d{6}(?=\\.csv$)', '', p.name)
                previous = latest.get(logical)
                if previous is None or (p.name, p.stat().st_mtime_ns) > (previous.name, previous.stat().st_mtime_ns):
                    latest[logical] = p
            paths.extend(latest.values())
    if len(set(paths)) != len(paths):
        raise ValueError('같은 원천 파일을 두 번 지정할 수 없습니다.')
    for path in paths:
        if not path.is_file():
            raise ValueError(f'원천 CSV가 없습니다: {path}')
    return sorted(paths)

def read_sources(dataset: Dataset, paths: list[Path]) -> list[dict[str, str]]:
    result = []
    found_ids = set()
    for path in paths:
        with path.open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            fields = reader.fieldnames or []
            missing = set(dataset.required) - set(fields)
            if missing:
                raise ValueError(f'{path.name}: 원천 필수 컬럼 누락 {sorted(missing)}. 후처리 파일이 아닌 수집 원천 CSV를 지정하십시오.')
            count = 0
            for row in reader:
                if None in row or any((v is None for v in row.values())):
                    raise ValueError(f'{path.name}: CSV 열 개수가 맞지 않는 행입니다 ({reader.line_num}).')
                table_id = row.get('TBL_ID', '').strip()
                if table_id not in dataset.table_ids:
                    raise ValueError(f'{path.name}: 대상이 아닌 TBL_ID {table_id!r}')
                found_ids.add(table_id)
                result.append(row)
                count += 1
            if not count:
                raise ValueError(f'{path.name}: 원천 파일이 비어 있습니다.')
    if set(dataset.table_ids) != found_ids:
        raise ValueError(f'{dataset.label}: 필요한 원천 테이블이 누락됐습니다: {sorted(set(dataset.table_ids) - found_ids)}')
    return result

def preprocess_in_memory(name: str, paths: list[Path]) -> list[dict[str, str]]:
    dataset = DATASETS[name]
    spec = reference.PostprocessSpec(input_dir=Path(dataset.folder), output_dir=Path('.'), added_columns=('시도', '시군구'), code_length=5, custom_code_name_map=reference.CHUNGBUK_BUSINESS_STATS_CODE_NAME_MAP if name == 'biz' else reference.CHUNGBUK_KOSIS_CODE_NAME_MAP if name == 'single' else None, use_admin_dong_normalization=name in ('biz', 'single'), use_kosis_nationwide_sgg_normalization=name == 'birth_rate', allowed_itm_nm_values=('조출생률 (천명당)',) if name == 'birth_rate' else ())
    fields, grouped, _ = reference.build_postprocessed_rows_for_paths(spec, paths, reference.ADMIN_CODE_PATH)
    if fields is None:
        return []
    rows = reference.merge_rows_for_output(fields, grouped)
    if name == 'birth_rate':
        rows = reference.dedupe_normalized_stat_rows(rows, fields)
    elif name == 'move':
        rows = reference.sort_rows_by_c1_c2_prd(rows)
    elif name == 'biz':
        _, rows = reference.pivot_rows_by_itm_nm(rows, value_field='DT', item_field='ITM_NM', pivot_values=('사업체수', '총종사자수_계', '총종사자수_남자', '총종사자수_여자'))
        rows = reference.sort_business_pivot_rows(rows)
    return rows

def prepare_dataset(name: str, root: Path, explicit: list[Path] | None=None, *, region_policy: str='latest') -> tuple[list[dict[str, Any]], dict]:
    if region_policy not in ('latest','source'):
        raise ValueError('region_policy must be latest or source')
    dataset = DATASETS[name]
    paths = resolve_inputs(dataset, root, explicit)
    raw = read_sources(dataset, paths)
    invalid = 0
    skipped = 0
    if name in ('biz', 'birth_rate', 'move', 'single'):
        module = {'biz': biz, 'birth_rate': birth_rate, 'move': move, 'single': single}[name]
        processed = preprocess_in_memory(name, paths)
        transformed = []
        for row in processed:
            converted = module.transform_row(row)
            if converted is None:
                skipped += 1
            else:
                transformed.append(converted)
    elif name == 'youth_move':
        transformed, skipped, invalid = youth_move.transform_rows(raw, admin_code_path=reference.ADMIN_DONG_CODE_PATH)
    elif name in ('birth_count', 'death'):
        module = birth_count if name == 'birth_count' else death
        mapping, codes = module.build_sgg_mapping(raw)
        transformed, skipped, invalid = module.transform_rows(raw, mapping, codes)
    else:
        scope = 'chungbuk' if name == 'fiscal_chungbuk' else 'nation'
        mapping = fiscal.build_raw_region_mapping(raw, scope=scope)
        transformed = []
        for row in raw:
            converted = fiscal.transform_row(row, scope=scope, raw_region_mapping=mapping)
            if converted is None:
                skipped += 1
            else:
                transformed.append(converted)
    unique: dict[tuple, dict] = {}
    region_index = load_region_index() if region_policy=='latest' else None
    normalized_region_rows = 0
    for row in transformed:
        normalized = region_index.normalize(row) if region_index else row
        normalized_region_rows += normalized != row
        row = normalized
        key = tuple((row[k] for k in dataset.keys))
        if key in unique and unique[key] != row:
            raise ValueError(f'{dataset.label}: 같은 기본키의 상충 값이 있습니다: {key}')
        unique[key] = row
    if not unique:
        raise ValueError(f'{dataset.label}: 적재할 행이 0개입니다. DB를 변경하지 않습니다.')
    result = dict(dataset=name, label=dataset.label, table=dataset.table, inputs=[str(p) for p in paths], source_rows=len(raw), output_rows=len(unique), skipped_transformed_rows=skipped, duplicate_identical_keys=len(transformed) - len(unique), invalid_numeric_values=invalid, region_policy=region_policy, region_reference=REFERENCE_PATH.name if region_index else 'original dataset-specific mapping', normalized_region_rows=normalized_region_rows)
    return (list(unique.values()), result)
