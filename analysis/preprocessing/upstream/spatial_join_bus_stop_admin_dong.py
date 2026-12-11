from __future__ import annotations
import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
import pandas as pd
import pyogrio
from openpyxl import load_workbook
from pyproj import Transformer
from shapely import from_wkb
from shapely.geometry import Point
from shapely.strtree import STRtree
DEFAULT_INPUT_CSV = Path('output/버스정류소 정보/충청북도 버스정류소 정보.csv')
DEFAULT_BOUNDARY_SHP = Path('output/BND_ADM_DONG_PG/BND_ADM_DONG_PG.shp')
DEFAULT_ADMIN_CODE_XLSX = Path('행정동코드.xlsx')
DEFAULT_OUTPUT_CSV = Path('output/버스정류소 정보/충청북도 버스정류소 정보_행정동매핑.csv')
DEFAULT_LOOKUP_CACHE_CSV = Path('output/BND_ADM_DONG_PG/BND_ADM_DONG_PG_adm_lookup.csv')

def log_step(message: str) -> None:
    print(message, flush=True)

@dataclass(frozen=True)
class AdminArea:
    adm_cd: str
    sd_nm: str | None
    sgg_nm: str | None
    emd_nm: str | None

def normalize_name(value: object) -> str:
    text = str(value or '').strip()
    return re.sub('[\\s·ㆍ,./()\\-]', '', text)

def load_current_admin_groups(admin_code_xlsx: Path) -> dict[tuple[str, str], set[str]]:
    started_at = perf_counter()
    log_step(f'행정동코드 엑셀 읽는 중: {admin_code_xlsx}')
    workbook = load_workbook(admin_code_xlsx, read_only=True, data_only=True)
    groups: dict[tuple[str, str], set[str]] = {}
    row_count = 0
    try:
        worksheet = workbook.active
        header = [str(value or '').strip() for value in next(worksheet.iter_rows(min_row=1, max_row=1, values_only=True))]
        code_col = header.index('행정동코드')
        sido_col = header.index('시도명')
        sgg_col = header.index('시군구명')
        emd_col = header.index('읍면동명')
        retired_col = header.index('말소일자')
        for row in worksheet.iter_rows(min_row=2, values_only=True):
            row_count += 1
            if row_count % 50000 == 0:
                log_step(f'행정동코드 엑셀 처리 중: {row_count:,}행')
            code = str(row[code_col] or '').strip()
            sido_name = str(row[sido_col] or '').strip()
            sgg_name = str(row[sgg_col] or '').strip()
            emd_name = str(row[emd_col] or '').strip()
            retired = str(row[retired_col] or '').strip()
            if retired or not code.endswith('00') or (not sido_name) or (not sgg_name) or (not emd_name):
                continue
            groups.setdefault((sido_name, sgg_name), set()).add(normalize_name(emd_name))
    finally:
        workbook.close()
    log_step(f'행정동코드 엑셀 읽기 완료: {row_count:,}행, {len(groups):,}개 시군구, {perf_counter() - started_at:.2f}초')
    return groups

def choose_best_admin_group(emd_names: set[str], admin_groups: dict[tuple[str, str], set[str]]) -> tuple[str | None, str | None]:
    if not emd_names:
        return (None, None)
    best_key: tuple[str, str] | None = None
    best_score = -1
    for key, candidate_names in admin_groups.items():
        score = len(emd_names & candidate_names)
        if score > best_score:
            best_score = score
            best_key = key
    if best_key is None or best_score <= 0:
        return (None, None)
    return best_key

def build_boundary_admin_lookup(adm_codes: list[str], adm_names: list[str], admin_code_xlsx: Path) -> dict[str, AdminArea]:
    started_at = perf_counter()
    log_step('경계 ADM_CD와 행정동코드 매핑 생성 중...')
    admin_groups = load_current_admin_groups(admin_code_xlsx)
    emd_names_by_prefix: dict[str, set[str]] = {}
    raw_names_by_code: dict[str, str] = {}
    for adm_cd, adm_nm in zip(adm_codes, adm_names, strict=True):
        adm_cd = str(adm_cd or '').strip()
        adm_nm = str(adm_nm or '').strip()
        if not adm_cd or not adm_nm:
            continue
        raw_names_by_code[adm_cd] = adm_nm
        emd_names_by_prefix.setdefault(adm_cd[:5], set()).add(normalize_name(adm_nm))
    log_step(f'경계 prefix 매칭 계산 중: {len(emd_names_by_prefix):,}개 prefix')
    group_by_prefix = {prefix: choose_best_admin_group(emd_names, admin_groups) for prefix, emd_names in emd_names_by_prefix.items()}
    lookup: dict[str, AdminArea] = {}
    for adm_cd, emd_nm in raw_names_by_code.items():
        sd_nm, sgg_nm = group_by_prefix.get(adm_cd[:5], (None, None))
        lookup[adm_cd] = AdminArea(adm_cd=adm_cd, sd_nm=sd_nm, sgg_nm=sgg_nm, emd_nm=emd_nm)
    unmatched_prefix_count = sum((1 for value in group_by_prefix.values() if value == (None, None)))
    log_step(f'경계 ADM_CD와 행정동코드 매핑 생성 완료: {len(lookup):,}개 경계, 미매칭 prefix {unmatched_prefix_count:,}개, {perf_counter() - started_at:.2f}초')
    return lookup

def save_admin_lookup_cache(cache_csv: Path, admin_lookup: dict[str, AdminArea]) -> None:
    cache_csv.parent.mkdir(parents=True, exist_ok=True)
    rows = [{'adm_cd': area.adm_cd, 'sd_nm': area.sd_nm, 'sgg_nm': area.sgg_nm, 'emd_nm': area.emd_nm} for area in admin_lookup.values()]
    pd.DataFrame(rows).sort_values('adm_cd').to_csv(cache_csv, index=False, encoding='utf-8-sig')

def load_admin_lookup_cache(cache_csv: Path) -> dict[str, AdminArea]:
    df = pd.read_csv(cache_csv, dtype=str).where(pd.notna, None)
    return {str(row['adm_cd']): AdminArea(adm_cd=str(row['adm_cd']), sd_nm=row.get('sd_nm'), sgg_nm=row.get('sgg_nm'), emd_nm=row.get('emd_nm')) for row in df.to_dict('records')}

def load_or_build_admin_lookup(adm_codes: list[str], adm_names: list[str], admin_code_xlsx: Path, lookup_cache_csv: Path, rebuild_cache: bool) -> dict[str, AdminArea]:
    if not rebuild_cache and lookup_cache_csv.exists():
        started_at = perf_counter()
        log_step(f'행정구역 lookup 캐시 읽는 중: {lookup_cache_csv}')
        admin_lookup = load_admin_lookup_cache(lookup_cache_csv)
        log_step(f'행정구역 lookup 캐시 읽기 완료: {len(admin_lookup):,}건, {perf_counter() - started_at:.2f}초')
        return admin_lookup
    admin_lookup = build_boundary_admin_lookup(adm_codes, adm_names, admin_code_xlsx)
    started_at = perf_counter()
    log_step(f'행정구역 lookup 캐시 저장 중: {lookup_cache_csv}')
    save_admin_lookup_cache(lookup_cache_csv, admin_lookup)
    log_step(f'행정구역 lookup 캐시 저장 완료: {perf_counter() - started_at:.2f}초')
    return admin_lookup

def load_boundaries(boundary_shp: Path, admin_code_xlsx: Path, lookup_cache_csv: Path, rebuild_cache: bool):
    started_at = perf_counter()
    log_step(f'SHP 정보 읽는 중: {boundary_shp}')
    info = pyogrio.read_info(boundary_shp)
    boundary_crs = info['crs'] or 'EPSG:5186'
    log_step(f"SHP 정보 확인 완료: CRS={boundary_crs}, features={info.get('features')}, geometry_type={info.get('geometry_type')}, {perf_counter() - started_at:.2f}초")
    started_at = perf_counter()
    log_step('SHP geometry/속성 읽는 중...')
    _meta, table = pyogrio.read_arrow(boundary_shp, columns=['ADM_CD', 'ADM_NM'])
    data = table.to_pydict()
    log_step(f"SHP geometry/속성 읽기 완료: {len(data['ADM_CD']):,}건, {perf_counter() - started_at:.2f}초")
    started_at = perf_counter()
    log_step('WKB geometry 변환 중...')
    adm_codes = [str(value or '').strip() for value in data['ADM_CD']]
    adm_names = [str(value or '').strip() for value in data['ADM_NM']]
    geometries = [from_wkb(value) for value in data['wkb_geometry']]
    log_step(f'WKB geometry 변환 완료: {len(geometries):,}건, {perf_counter() - started_at:.2f}초')
    admin_lookup = load_or_build_admin_lookup(adm_codes, adm_names, admin_code_xlsx, lookup_cache_csv, rebuild_cache)
    areas = [admin_lookup.get(adm_cd) for adm_cd in adm_codes]
    return (boundary_crs, geometries, areas)

def find_area(point: Point, tree: STRtree, geometries: list, areas: list[AdminArea | None]) -> AdminArea | None:
    candidate_indexes = tree.query(point)
    for index in candidate_indexes:
        geometry = geometries[int(index)]
        if geometry.covers(point):
            return areas[int(index)]
    return None

def enrich_bus_stops(input_csv: Path, output_csv: Path, boundary_shp: Path, admin_code_xlsx: Path, *, lon_column: str, lat_column: str, lookup_cache_csv: Path, rebuild_cache: bool) -> tuple[int, int]:
    started_at = perf_counter()
    boundary_crs, geometries, areas = load_boundaries(boundary_shp, admin_code_xlsx, lookup_cache_csv, rebuild_cache)
    log_step(f'경계 로딩 완료: {perf_counter() - started_at:.2f}초')
    started_at = perf_counter()
    log_step('공간 인덱스 생성 중...')
    tree = STRtree(geometries)
    transformer = Transformer.from_crs('EPSG:4326', boundary_crs, always_xy=True)
    log_step(f'공간 인덱스 생성 완료: {perf_counter() - started_at:.2f}초')
    started_at = perf_counter()
    log_step(f'입력 CSV 읽는 중: {input_csv}')
    df = pd.read_csv(input_csv)
    log_step(f'입력 CSV 읽기 완료: {len(df):,}행, {perf_counter() - started_at:.2f}초')
    for column in ('sd_nm', 'sgg_nm', 'emd_nm', 'bnd_adm_cd'):
        if column not in df.columns:
            df[column] = None
    started_at = perf_counter()
    log_step('공간조인 시작...')
    matched_count = 0
    for idx, row in df.iterrows():
        lon = pd.to_numeric(row.get(lon_column), errors='coerce')
        lat = pd.to_numeric(row.get(lat_column), errors='coerce')
        if pd.isna(lon) or pd.isna(lat):
            continue
        x, y = transformer.transform(float(lon), float(lat))
        area = find_area(Point(x, y), tree, geometries, areas)
        if area is None:
            continue
        df.at[idx, 'sd_nm'] = area.sd_nm
        df.at[idx, 'sgg_nm'] = area.sgg_nm
        df.at[idx, 'emd_nm'] = area.emd_nm
        df.at[idx, 'bnd_adm_cd'] = area.adm_cd
        matched_count += 1
        if matched_count % 1000 == 0:
            log_step(f'매핑 완료: {matched_count:,}건')
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    log_step(f'결과 CSV 저장 중: {output_csv}')
    df.to_csv(output_csv, index=False, encoding='utf-8-sig')
    log_step(f'공간조인/저장 완료: {perf_counter() - started_at:.2f}초')
    return (len(df), matched_count)
