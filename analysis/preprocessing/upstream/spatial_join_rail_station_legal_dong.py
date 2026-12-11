from __future__ import annotations
import argparse
import csv
import time
from dataclasses import dataclass
from pathlib import Path
import pandas as pd
import pyogrio
from pyproj import Transformer
from shapely.geometry import Point
from shapely.strtree import STRtree
from cb.admin_dong_mapping import AdminDongMapper, canonicalize_sido_name
DEFAULT_INPUT_CSV = Path('output/철도역 정보/한국철도공사_역 위치 정보_20240401.csv')
DEFAULT_BOUNDARY_DIR = Path('법정동경계')
DEFAULT_ADMIN_BOUNDARY_SHP = Path('output/BND_ADM_DONG_PG/BND_ADM_DONG_PG.shp')
DEFAULT_LEGAL_CODE_TXT = Path('법정동코드 전체자료.txt')
DEFAULT_ADMIN_LEGAL_MAPPING_CSV = Path('행정동코드_법정동코드 매핑.csv')
DEFAULT_CENSUS_ADMIN_CODE_XLSX = Path('센서스 공간정보 지역 코드.xlsx')
DEFAULT_OUTPUT_CSV = Path('output/철도역 정보/한국철도공사_역 위치 정보_20240401_법정동매핑.csv')

@dataclass(frozen=True)
class LegalDongArea:
    stdg_dong_cd: str
    ctpv_nm: str | None
    sgg_nm: str | None
    emd_nm: str | None

@dataclass(frozen=True)
class AdminDongArea:
    census_adm_cd: str
    adstr_dong_cd: str | None
    adstr_dong_nm: str | None
    ctpv_nm: str | None
    sgg_nm: str | None
MANUAL_LEGAL_DONG_OVERRIDES = {'행신': LegalDongArea('4128112800', '경기도', '고양시 덕양구', '행신동'), '나주': LegalDongArea('4617010200', '전라남도', '나주시', '송월동'), '무안': LegalDongArea('4684032000', '전라남도', '무안군', '몽탄면'), '여수엑스포': LegalDongArea('4613012600', '전라남도', '여수시', '덕충동')}
MANUAL_ADMIN_DONG_OVERRIDES = {'행신': AdminDongArea('31101650', '4128164000', '행신1동', '경기도', '고양시 덕양구'), '나주': AdminDongArea('', '4617051000', '송월동', '전라남도', '나주시'), '무안': AdminDongArea('', '4684032000', '몽탄면', '전라남도', '무안군'), '여수엑스포': AdminDongArea('', '4613076500', '만덕동', '전라남도', '여수시')}
MANUAL_CENSUS_ADMIN_CODE_OVERRIDES = {'37580351': AdminDongArea('37580351', '4783035000', '금수강산면', '경상북도', '성주군')}

def log_step(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)

def read_csv_with_fallback(path: Path) -> pd.DataFrame:
    for encoding in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    return pd.read_csv(path)

def load_legal_code_lookup(path: Path) -> dict[str, tuple[str | None, str | None]]:
    lookup: dict[str, tuple[str | None, str | None]] = {}
    last_error: UnicodeDecodeError | None = None
    for encoding in ('utf-8-sig', 'cp949', 'euc-kr'):
        try:
            with path.open('r', encoding=encoding, newline='') as source:
                reader = csv.DictReader(source, delimiter='\t')
                for row in reader:
                    code = str(row.get('법정동코드', '')).strip()
                    name = str(row.get('법정동명', '')).strip()
                    exists = str(row.get('폐지여부', '')).strip()
                    if len(code) != 10 or exists == '폐지':
                        continue
                    parts = name.split()
                    if len(parts) < 2:
                        continue
                    ctpv_nm = canonicalize_sido_name(parts[0])
                    sgg_nm = ' '.join(parts[1:-1]) if len(parts) >= 3 else parts[1]
                    lookup[code] = (ctpv_nm, sgg_nm)
            break
        except UnicodeDecodeError as exc:
            last_error = exc
            lookup.clear()
            continue
    if last_error and (not lookup):
        raise last_error
    if not lookup:
        raise RuntimeError(f'법정동코드 lookup을 읽지 못했습니다: {path}')
    return lookup

def resolve_census_admin_code_xlsx(path: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f'Census code workbook not found: {path}')
    return path

def normalize_code_part(value: object, width: int) -> str:
    normalized = str(value or '').strip()
    if normalized.endswith('.0'):
        normalized = normalized[:-2]
    return normalized.zfill(width)

def load_census_admin_rows(path: Path) -> list[dict[str, str]]:
    census_path = resolve_census_admin_code_xlsx(path)
    df = pd.read_excel(census_path, sheet_name=0, header=1, dtype=str).dropna(how='all')
    rows: list[dict[str, str]] = []
    for row in df.itertuples(index=False):
        sido_cd = normalize_code_part(getattr(row, '시도코드'), 2)
        sgg_cd = normalize_code_part(getattr(row, '시군구코드'), 3)
        emd_cd = normalize_code_part(getattr(row, '읍면동코드'), 3)
        rows.append({'census_adm_cd': f'{sido_cd}{sgg_cd}{emd_cd}', 'ctpv_nm': canonicalize_sido_name(str(getattr(row, '시도명칭') or '').strip()), 'sgg_nm': str(getattr(row, '시군구명칭') or '').strip(), 'emd_nm': str(getattr(row, '읍면동명칭') or '').strip()})
    if not rows:
        raise RuntimeError(f'센서스 공간정보 지역 코드를 읽지 못했습니다: {census_path}')
    return rows

def choose_admin_mapping(mapper: AdminDongMapper, retired_mapper: AdminDongMapper, *, ctpv_nm: str, sgg_nm: str, emd_nm: str):
    candidate_sgg_names = [sgg_nm]
    if ctpv_nm == '세종특별자치시':
        candidate_sgg_names.append('')
    for current_mapper in (mapper, retired_mapper):
        if ctpv_nm == '세종특별자치시':
            mapping = current_mapper.choose_by_address(f'{ctpv_nm} {emd_nm}')
            if mapping:
                return mapping
        for candidate_sgg_nm in candidate_sgg_names:
            mapping = current_mapper.choose_by_names({'ctpv_nm': ctpv_nm, 'sgg_nm': candidate_sgg_nm, 'emd_nm': emd_nm}, sido_columns=('ctpv_nm',), sigungu_columns=('sgg_nm',), eup_myeon_dong_columns=('emd_nm',), reference_ymd=None)
            if mapping:
                return mapping
    return None

def load_census_to_admin_lookup(census_admin_code_xlsx: Path, admin_legal_mapping_csv: Path) -> dict[str, AdminDongArea]:
    mapper = AdminDongMapper.from_csv(admin_legal_mapping_csv)
    retired_mapper = AdminDongMapper.from_csv(admin_legal_mapping_csv.with_name('행정동코드_법정동코드 매핑(말소코드포함).csv'), include_retired=True)
    lookup: dict[str, AdminDongArea] = dict(MANUAL_CENSUS_ADMIN_CODE_OVERRIDES)
    unmatched_rows: list[dict[str, str]] = []
    for row in load_census_admin_rows(census_admin_code_xlsx):
        mapping = choose_admin_mapping(mapper, retired_mapper, ctpv_nm=row['ctpv_nm'], sgg_nm=row['sgg_nm'], emd_nm=row['emd_nm'])
        if mapping is None:
            unmatched_rows.append(row)
            continue
        lookup[row['census_adm_cd']] = AdminDongArea(census_adm_cd=row['census_adm_cd'], adstr_dong_cd=mapping.admin_dong_code, adstr_dong_nm=mapping.eup_myeon_dong_name, ctpv_nm=mapping.sido_name, sgg_nm=mapping.sigungu_name)
    if unmatched_rows:
        sample = ', '.join((f"{row['census_adm_cd']} {row['ctpv_nm']} {row['sgg_nm']} {row['emd_nm']}" for row in unmatched_rows[:5]))
        log_step(f'센서스→행정동코드 매핑 누락: {len(unmatched_rows):,}건 (예: {sample})')
    return lookup

def iter_boundary_shp_files(boundary_dir: Path) -> list[Path]:
    return sorted((path for path in boundary_dir.glob('LSMD_ADM_SECT_UMD_*/*.shp') if path.is_file()))

def load_legal_boundaries(boundary_dir: Path, legal_code_txt: Path) -> tuple[str, list[object], list[LegalDongArea]]:
    code_lookup = load_legal_code_lookup(legal_code_txt)
    geometries: list[object] = []
    areas: list[LegalDongArea] = []
    crs: str | None = None
    shp_files = iter_boundary_shp_files(boundary_dir)
    if not shp_files:
        raise RuntimeError(f'법정동 경계 SHP를 찾지 못했습니다: {boundary_dir}')
    log_step(f'법정동 경계 SHP {len(shp_files):,}개 로딩 시작')
    for shp_path in shp_files:
        info = pyogrio.read_info(shp_path)
        shp_crs = info.get('crs')
        if crs is None:
            crs = shp_crs
        elif shp_crs != crs:
            raise RuntimeError(f'SHP 좌표계가 서로 다릅니다: {shp_path} / {shp_crs} != {crs}')
        gdf = pyogrio.read_dataframe(shp_path, columns=['EMD_CD', 'COL_ADM_SE', 'EMD_NM'], encoding='cp949')
        for row in gdf.itertuples(index=False):
            emd_cd = str(getattr(row, 'EMD_CD', '') or '').strip()
            stdg_dong_cd = f'{emd_cd}00' if len(emd_cd) == 8 else emd_cd
            ctpv_nm, sgg_nm = code_lookup.get(stdg_dong_cd, (None, None))
            geometries.append(row.geometry)
            areas.append(LegalDongArea(stdg_dong_cd=stdg_dong_cd, ctpv_nm=ctpv_nm, sgg_nm=sgg_nm, emd_nm=str(getattr(row, 'EMD_NM', '') or '').strip() or None))
    if crs is None:
        raise RuntimeError('법정동 경계 좌표계를 확인하지 못했습니다.')
    log_step(f'법정동 경계 로딩 완료: {len(geometries):,}개 polygon, CRS={crs}')
    return (crs, geometries, areas)

def load_admin_boundaries(boundary_shp: Path, census_admin_code_xlsx: Path, admin_legal_mapping_csv: Path) -> tuple[str, list[object], list[AdminDongArea]]:
    admin_lookup = load_census_to_admin_lookup(census_admin_code_xlsx, admin_legal_mapping_csv)
    info = pyogrio.read_info(boundary_shp)
    crs = info.get('crs')
    log_step(f'행정동 경계 SHP 로딩 시작: {boundary_shp}')
    gdf = pyogrio.read_dataframe(boundary_shp, columns=['ADM_CD', 'ADM_NM'], encoding='cp949')
    geometries: list[object] = []
    areas: list[AdminDongArea] = []
    missing_admin_lookup_count = 0
    for row in gdf.itertuples(index=False):
        census_adm_cd = str(getattr(row, 'ADM_CD', '') or '').strip()
        area = admin_lookup.get(census_adm_cd)
        if area is None:
            missing_admin_lookup_count += 1
            area = AdminDongArea(census_adm_cd=census_adm_cd, adstr_dong_cd=None, adstr_dong_nm=str(getattr(row, 'ADM_NM', '') or '').strip() or None, ctpv_nm=None, sgg_nm=None)
        geometries.append(row.geometry)
        areas.append(area)
    if crs is None:
        raise RuntimeError(f'행정동 경계 좌표계를 확인하지 못했습니다: {boundary_shp}')
    if missing_admin_lookup_count:
        log_step(f'행정동 경계 ADM_CD→행정동코드 변환 누락: {missing_admin_lookup_count:,}건')
    log_step(f'행정동 경계 로딩 완료: {len(geometries):,}개 polygon, CRS={crs}')
    return (crs, geometries, areas)

def find_area(point: Point, tree: STRtree, geometries: list[object], areas: list[LegalDongArea]) -> LegalDongArea | None:
    for candidate in tree.query(point):
        idx = int(candidate)
        geometry = geometries[idx]
        if geometry.contains(point) or geometry.touches(point):
            return areas[idx]
    return None

def enrich_rail_stations(input_csv: Path, output_csv: Path, boundary_dir: Path, admin_boundary_shp: Path, legal_code_txt: Path, admin_legal_mapping_csv: Path, census_admin_code_xlsx: Path, *, lon_column: str, lat_column: str) -> tuple[int, int]:
    boundary_crs, geometries, areas = load_legal_boundaries(boundary_dir, legal_code_txt)
    admin_boundary_crs, admin_geometries, admin_areas = load_admin_boundaries(admin_boundary_shp, census_admin_code_xlsx, admin_legal_mapping_csv)
    log_step('법정동 공간 인덱스 생성')
    tree = STRtree(geometries)
    log_step('행정동 공간 인덱스 생성')
    admin_tree = STRtree(admin_geometries)
    transformer = Transformer.from_crs('EPSG:4326', boundary_crs, always_xy=True)
    admin_transformer = Transformer.from_crs('EPSG:4326', admin_boundary_crs, always_xy=True)
    log_step(f'철도역 CSV 읽기: {input_csv}')
    df = read_csv_with_fallback(input_csv)
    for column in ('ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'stdg_dong_nm', 'adstr_dong_cd', 'adstr_dong_nm'):
        if column not in df.columns:
            df[column] = None
    matched_count = 0
    manual_matched_count = 0
    ambiguous_admin_mapping_count = 0
    for idx, row in df.iterrows():
        lon = pd.to_numeric(row.get(lon_column), errors='coerce')
        lat = pd.to_numeric(row.get(lat_column), errors='coerce')
        area = None
        admin_area = None
        if not pd.isna(lon) and (not pd.isna(lat)):
            x, y = transformer.transform(float(lon), float(lat))
            area = find_area(Point(x, y), tree, geometries, areas)
            admin_x, admin_y = admin_transformer.transform(float(lon), float(lat))
            admin_area = find_area(Point(admin_x, admin_y), admin_tree, admin_geometries, admin_areas)
        if area is None:
            rail_station_name = str(row.get('역명') or '').strip()
            area = MANUAL_LEGAL_DONG_OVERRIDES.get(rail_station_name)
            if area is None:
                continue
            if admin_area is None:
                admin_area = MANUAL_ADMIN_DONG_OVERRIDES.get(rail_station_name)
            manual_matched_count += 1
        df.at[idx, 'ctpv_nm'] = area.ctpv_nm
        df.at[idx, 'sgg_nm'] = area.sgg_nm
        df.at[idx, 'emd_nm'] = area.emd_nm
        df.at[idx, 'stdg_dong_cd'] = area.stdg_dong_cd
        df.at[idx, 'stdg_dong_nm'] = area.emd_nm
        if admin_area:
            df.at[idx, 'adstr_dong_cd'] = admin_area.adstr_dong_cd
            df.at[idx, 'adstr_dong_nm'] = admin_area.adstr_dong_nm
        else:
            ambiguous_admin_mapping_count += 1
        matched_count += 1
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False, encoding='utf-8-sig')
    if manual_matched_count:
        log_step(f'수동 보정 적용: {manual_matched_count:,}건')
    if ambiguous_admin_mapping_count:
        log_step(f'행정동 공간조인 실패: {ambiguous_admin_mapping_count:,}건')
    log_step(f'저장 완료: {output_csv}')
    return (len(df), matched_count)
