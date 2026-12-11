from __future__ import annotations
import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from pyproj import Transformer
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / 'src'
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from cb.admin_dong_mapping import AdminDongMapper
from cb.customLogger import get_logger
from cb.juso_address import build_optional_juso_converter, choose_with_juso_fallback
DEFAULT_MAPPING_CSV = Path('행정동코드_법정동코드 매핑(말소코드포함).csv')
DEFAULT_BATCH_SIZE = 5000
SOURCE_CRS = 'EPSG:5174'
TARGET_CRS = 'EPSG:4326'
COORDINATE_TRANSFORMER = Transformer.from_crs(SOURCE_CRS, TARGET_CRS, always_xy=True)
LOGGER = get_logger(Path(__file__).stem, use_file=False)
BASE_COLUMNS = ['industry_name', 'industry_keyword', 'mng_no', 'opn_atmy_grp_cd', 'bplc_nm', 'sals_stts_cd', 'sals_stts_nm', 'dtl_sals_stts_cd', 'dtl_sals_stts_nm', 'dat_updt_se', 'lctn_zip', 'lotno_addr', 'road_nm_addr', 'road_nm_zip', 'telno', 'adstr_dong_cd', 'ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'lcpmt_date_raw', 'lcpmt_ymd', 'lcpmt_dt', 'lcpmt_rtrcn_date_raw', 'lcpmt_rtrcn_ymd', 'lcpmt_rtrcn_dt', 'clsbiz_date_raw', 'clsbiz_ymd', 'clsbiz_dt', 'tcbiz_bgng_date_raw', 'tcbiz_bgng_ymd', 'tcbiz_bgng_dt', 'tcbiz_end_date_raw', 'tcbiz_end_ymd', 'tcbiz_end_dt', 'dat_updt_pnt_raw', 'dat_updt_ts', 'last_mdfcn_pnt_raw', 'last_mdfcn_ts', 'crd_info_x', 'crd_info_y']
BASE_COLUMNS_WITH_SG = BASE_COLUMNS[:BASE_COLUMNS.index('sgg_nm')] + ['sg_nm'] + BASE_COLUMNS[BASE_COLUMNS.index('sgg_nm'):]
BASE_COLUMNS_WITH_SG_CD_NM = BASE_COLUMNS[:BASE_COLUMNS.index('sgg_nm')] + ['sg_cd', 'sg_nm'] + BASE_COLUMNS[BASE_COLUMNS.index('sgg_nm'):]

@dataclass(frozen=True)
class LocalGovLicenseSpec:
    key: str
    display_name: str
    input_csv: Path
    table_name: str
    insert_columns: list[str]
    default_sido_name: str | None = None
    input_encoding: str = 'utf-8-sig'
    source_column_map: dict[str, str] | None = None
SPECS = [LocalGovLicenseSpec(key='pharmacies', display_name='약국', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 약국.csv'), table_name='public.tn_lcl_gov_pharmacies_stat', default_sido_name='충청북도', input_encoding='cp949', insert_columns=BASE_COLUMNS_WITH_SG + ['sals_area', 'dsgn_date_raw', 'dsgn_ymd', 'dsgn_dt'], source_column_map={'개방자치단체코드': 'OPN_ATMY_GRP_CD', '관리번호': 'MNG_NO', '인허가일자': 'LCPMT_YMD', '인허가취소일자': 'LCPMT_RTRCN_YMD', '영업상태명': 'SALS_STTS_NM', '폐업일자': 'CLSBIZ_YMD', '휴업시작일자': 'TCBIZ_BGNG_YMD', '휴업종료일자': 'TCBIZ_END_YMD', '소재지우편번호': 'LCTN_ZIP', '도로명우편번호': 'ROAD_NM_ZIP', '사업장명': 'BPLC_NM', '데이터갱신구분': 'DAT_UPDT_SE', '데이터갱신시점': 'DAT_UPDT_PNT', '도로명주소': 'ROAD_NM_ADDR', '상세영업상태명': 'DTL_SALS_STTS_NM', '상세영업상태코드': 'DTL_SALS_STTS_CD', '약국영업면적': 'SALS_AREA', '영업상태코드': 'SALS_STTS_CD', '전화번호': 'TELNO', '좌표정보(X)': 'CRD_INFO_X', '좌표정보(Y)': 'CRD_INFO_Y', '지번주소': 'LOTNO_ADDR', '지정일자': 'DSGN_YMD', '최종수정시점': 'LAST_MDFCN_PNT'}), LocalGovLicenseSpec(key='hospitals', display_name='병원', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 병원.csv'), table_name='public.tn_lcl_gov_hospitals_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS_WITH_SG + ['bzstat_se_nm', 'lctn_area', 'gfa', 'hcwkr_cnt', 'hsptlzrm_cnt', 'mdexm_sbjct_cn', 'mdexm_sbjct_cn_nm', 'mdlcr_inst_btp_nm', 'mnath', 'sckbd_cnt']), LocalGovLicenseSpec(key='clinics', display_name='의원', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 의원.csv'), table_name='public.tn_lcl_gov_clinics_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS_WITH_SG + ['bzstat_se_nm', 'gfa', 'hcwkr_cnt', 'hsptlzrm_cnt', 'mdexm_sbjct_cn', 'mdexm_sbjct_cn_nm', 'mdlcr_inst_btp_nm', 'sckbd_cnt']), LocalGovLicenseSpec(key='swimming_pools', display_name='수영장업', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 수영장업.csv'), table_name='public.tn_lcl_gov_swimming_pools_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS_WITH_SG_CD_NM + ['bdst_bicou', 'bdst_tfa', 'corp_nm', 'cultr_spts_tpbiz_nm', 'insrnc_join_yn_cd', 'lder_cnt', 'mbr_rcrt_total_perne', 'pbp_se_nm']), LocalGovLicenseSpec(key='comprehensive_sports_facilities', display_name='종합체육시설업', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 종합체육시설업.csv'), table_name='public.tn_lcl_gov_cprs_spts_fclt_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS_WITH_SG_CD_NM), LocalGovLicenseSpec(key='fitness_centers', display_name='체력단련장업', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 체력단련장업.csv'), table_name='public.tn_lcl_gov_fitness_centers_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS_WITH_SG_CD_NM + ['lctn_area', 'bdst_bicou', 'bdst_tfa', 'charm_area', 'corp_nm', 'cultr_spts_tpbiz_nm', 'insrnc_join_yn_cd', 'lder_cnt', 'lnge_area', 'mbr_rcrt_total_perne', 'ofc_area', 'pbp_se_nm']), LocalGovLicenseSpec(key='martial_arts_dojo', display_name='체육도장업', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 체육도장업.csv'), table_name='public.tn_lcl_gov_martial_arts_dojo_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS_WITH_SG_CD_NM + ['bzstat_se_nm', 'bdst_bicou', 'bdst_tfa', 'corp_nm', 'cultr_spts_tpbiz_nm', 'insrnc_join_yn_cd', 'lder_cnt', 'mbr_rcrt_total_perne', 'pbp_se_nm']), LocalGovLicenseSpec(key='large_store', display_name='대규모 및 준대규모 점포', input_csv=Path('output/지방행정인허가/충청북도 지방행정인허가 대규모 및 준대규모 점포.csv'), table_name='public.tn_lcl_gov_large_store_stat', default_sido_name='충청북도', insert_columns=BASE_COLUMNS + ['bzstat_se_nm', 'lctn_area', 'robiz_date_raw', 'robiz_ymd', 'robiz_dt', 'stor_se_nm'])]
SPEC_BY_KEY = {spec.key: spec for spec in SPECS}
DATE_SOURCE_TO_COLUMNS = {'DSGN_YMD': ('dsgn_date_raw', 'dsgn_ymd', 'dsgn_dt'), 'LCPMT_YMD': ('lcpmt_date_raw', 'lcpmt_ymd', 'lcpmt_dt'), 'LCPMT_RTRCN_YMD': ('lcpmt_rtrcn_date_raw', 'lcpmt_rtrcn_ymd', 'lcpmt_rtrcn_dt'), 'CLSBIZ_YMD': ('clsbiz_date_raw', 'clsbiz_ymd', 'clsbiz_dt'), 'TCBIZ_BGNG_YMD': ('tcbiz_bgng_date_raw', 'tcbiz_bgng_ymd', 'tcbiz_bgng_dt'), 'TCBIZ_END_YMD': ('tcbiz_end_date_raw', 'tcbiz_end_ymd', 'tcbiz_end_dt'), 'ROBIZ_YMD': ('robiz_date_raw', 'robiz_ymd', 'robiz_dt')}

@dataclass
class LoadStats:
    source_rows: int = 0
    loaded_rows: int = 0
    skipped_rows: int = 0
    missing_mapping_rows: int = 0
    invalid_date_values: int = 0
    invalid_numeric_values: int = 0

def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or '').strip()
    if not normalized:
        return None
    if normalized.lower() in {'none', 'nan', 'null'}:
        return None
    return normalized

def normalize_source_row(row: dict[str, str], spec: LocalGovLicenseSpec) -> dict[str, str]:
    if spec.source_column_map is None:
        return row
    return {'industry_name': spec.display_name, 'industry_keyword': spec.key, **{target: row.get(source, '') for source, target in spec.source_column_map.items()}}

def split_sg_sgg_name(ctpv_nm: str | None, raw_sgg_nm: str | None) -> tuple[str | None, str | None]:
    sgg_nm = blank_to_none(raw_sgg_nm)
    if sgg_nm is None or ctpv_nm == '세종특별자치시':
        return (None, None)
    if ctpv_nm == '서울특별시' or str(ctpv_nm or '').endswith('광역시'):
        return (sgg_nm, sgg_nm)
    match = re.fullmatch('(.+시)\\s+(.+구)', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    match = re.fullmatch('(.+시)(.+구)', sgg_nm)
    if match:
        return (match.group(1), sgg_nm)
    return (sgg_nm, sgg_nm)

def derive_sg_cd(adstr_dong_cd: str | None, sg_nm: str | None, sgg_nm: str | None) -> str | None:
    if adstr_dong_cd is None or sg_nm is None:
        return None
    if sg_nm != sgg_nm:
        return f'{adstr_dong_cd[:4]}0'
    return adstr_dong_cd[:5]

def normalize_insrnc_yn(value: str | None) -> str | None:
    normalized = blank_to_none(value)
    if normalized is None:
        return None
    normalized = normalized.upper()
    return normalized if normalized in {'Y', 'N'} else None

def parse_decimal(value: str | None) -> tuple[Decimal | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    try:
        return (Decimal(normalized.replace(',', '')), False)
    except InvalidOperation:
        return (None, True)

def parse_int(value: str | None) -> tuple[int | None, bool]:
    parsed, invalid = parse_decimal(value)
    if parsed is None or invalid:
        return (None if parsed is None else int(parsed), invalid)
    return (int(parsed), False)

def parse_yyyymmdd(value: str | None) -> tuple[str | None, date | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, None, False)
    numeric = re.sub('\\D', '', normalized)
    if len(numeric) != 8:
        return (None, None, True)
    try:
        parsed = date(int(numeric[:4]), int(numeric[4:6]), int(numeric[6:8]))
    except ValueError:
        return (None, None, True)
    return (numeric, parsed, False)

def parse_timestamp(value: str | None) -> tuple[datetime | None, bool]:
    normalized = blank_to_none(value)
    if normalized is None:
        return (None, False)
    try:
        return (datetime.fromisoformat(normalized.replace('T', ' ')), False)
    except ValueError:
        return (None, True)

def transform_coordinates(x_value: Decimal | None, y_value: Decimal | None) -> tuple[Decimal | None, Decimal | None, bool]:
    if x_value is None or y_value is None:
        return (x_value, y_value, False)
    try:
        longitude, latitude = COORDINATE_TRANSFORMER.transform(float(x_value), float(y_value))
    except Exception:
        return (None, None, True)
    return (Decimal(f'{longitude:.6f}'), Decimal(f'{latitude:.6f}'), False)

def parse_common_row(row: dict[str, str], mapper: AdminDongMapper, *, default_sido_name: str | None=None, address_converter=None) -> tuple[dict[str, object] | None, bool, int, int]:
    industry_name = blank_to_none(row.get('industry_name'))
    industry_keyword = blank_to_none(row.get('industry_keyword'))
    mng_no = blank_to_none(row.get('MNG_NO'))
    if not industry_name or not industry_keyword or (not mng_no):
        return (None, False, 0, 0)
    transformed: dict[str, object] = {'industry_name': industry_name, 'industry_keyword': industry_keyword, 'mng_no': mng_no, 'opn_atmy_grp_cd': blank_to_none(row.get('OPN_ATMY_GRP_CD')), 'bplc_nm': blank_to_none(row.get('BPLC_NM')), 'bzstat_se_nm': blank_to_none(row.get('BZSTAT_SE_NM')), 'sals_stts_cd': blank_to_none(row.get('SALS_STTS_CD')), 'sals_stts_nm': blank_to_none(row.get('SALS_STTS_NM')), 'dtl_sals_stts_cd': blank_to_none(row.get('DTL_SALS_STTS_CD')), 'dtl_sals_stts_nm': blank_to_none(row.get('DTL_SALS_STTS_NM')), 'dat_updt_se': blank_to_none(row.get('DAT_UPDT_SE')), 'lctn_zip': blank_to_none(row.get('LCTN_ZIP')), 'lotno_addr': blank_to_none(row.get('LOTNO_ADDR')), 'road_nm_addr': blank_to_none(row.get('ROAD_NM_ADDR')), 'road_nm_zip': blank_to_none(row.get('ROAD_NM_ZIP')), 'telno': blank_to_none(row.get('TELNO')), 'corp_nm': blank_to_none(row.get('CORP_NM')), 'cultr_spts_tpbiz_nm': blank_to_none(row.get('CULTR_SPTS_TPBIZ_NM')), 'insrnc_join_yn_cd': normalize_insrnc_yn(row.get('INSRNC_JOIN_YN_CD')), 'pbp_se_nm': blank_to_none(row.get('PBP_SE_NM')), 'stor_se_nm': blank_to_none(row.get('STOR_SE_NM')), 'mdexm_sbjct_cn': blank_to_none(row.get('MDEXM_SBJCT_CN')), 'mdexm_sbjct_cn_nm': blank_to_none(row.get('MDEXM_SBJCT_CN_NM')), 'mdlcr_inst_btp_nm': blank_to_none(row.get('MDLCR_INST_BTP_NM')), 'mnath': blank_to_none(row.get('MNATH'))}
    invalid_numeric_count = 0
    decimal_fields = {'sals_area': 'SALS_AREA', 'lctn_area': 'LCTN_AREA', 'crd_info_x': 'CRD_INFO_X', 'crd_info_y': 'CRD_INFO_Y', 'gfa': 'GFA', 'bdst_tfa': 'BDST_TFA', 'charm_area': 'CHARM_AREA', 'lnge_area': 'LNGE_AREA', 'ofc_area': 'OFC_AREA'}
    for target_column, source_column in decimal_fields.items():
        parsed, invalid = parse_decimal(row.get(source_column))
        transformed[target_column] = parsed
        invalid_numeric_count += int(invalid)
    transformed['crd_info_x'], transformed['crd_info_y'], invalid_coordinate = transform_coordinates(transformed.get('crd_info_x'), transformed.get('crd_info_y'))
    invalid_numeric_count += int(invalid_coordinate)
    int_fields = {'hcwkr_cnt': 'HCWKR_CNT', 'hsptlzrm_cnt': 'HSPTLZRM_CNT', 'sckbd_cnt': 'SCKBD_CNT', 'bdst_bicou': 'BDST_BICOU', 'lder_cnt': 'LDER_CNT', 'mbr_rcrt_total_perne': 'MBR_RCRT_TOTAL_PERNE'}
    for target_column, source_column in int_fields.items():
        parsed, invalid = parse_int(row.get(source_column))
        transformed[target_column] = parsed
        invalid_numeric_count += int(invalid)
    invalid_date_count = 0
    reference_ymd = None
    for source_column, (raw_column, ymd_column, dt_column) in DATE_SOURCE_TO_COLUMNS.items():
        raw_value = blank_to_none(row.get(source_column))
        ymd, parsed_date, invalid = parse_yyyymmdd(raw_value)
        transformed[raw_column] = raw_value
        transformed[ymd_column] = ymd
        transformed[dt_column] = parsed_date
        if source_column == 'LCPMT_YMD':
            reference_ymd = ymd
        invalid_date_count += int(invalid)
    dat_updt_raw = blank_to_none(row.get('DAT_UPDT_PNT'))
    dat_updt_ts, invalid_dat_updt = parse_timestamp(dat_updt_raw)
    transformed['dat_updt_pnt_raw'] = dat_updt_raw
    transformed['dat_updt_ts'] = dat_updt_ts
    invalid_date_count += int(invalid_dat_updt)
    if reference_ymd is None and dat_updt_ts is not None:
        reference_ymd = dat_updt_ts.strftime('%Y%m%d')
    last_mdfcn_raw = blank_to_none(row.get('LAST_MDFCN_PNT'))
    last_mdfcn_ts, invalid_last_mdfcn = parse_timestamp(last_mdfcn_raw)
    transformed['last_mdfcn_pnt_raw'] = last_mdfcn_raw
    transformed['last_mdfcn_ts'] = last_mdfcn_ts
    invalid_date_count += int(invalid_last_mdfcn)
    mapping = choose_with_juso_fallback(mapper=mapper, row=row, address_columns=('LOTNO_ADDR', 'ROAD_NM_ADDR'), juso_converter=address_converter, juso_source_columns=('ROAD_NM_ADDR',), reference_ymd=reference_ymd, default_sido_name=default_sido_name)
    adstr_dong_cd = None if mapping is None else mapping.admin_dong_code
    transformed['adstr_dong_cd'] = adstr_dong_cd
    transformed['ctpv_nm'] = None if mapping is None else mapping.sido_name
    sg_nm, sgg_nm = split_sg_sgg_name(None if mapping is None else mapping.sido_name, None if mapping is None else mapping.sigungu_name)
    transformed['sg_cd'] = derive_sg_cd(adstr_dong_cd, sg_nm, sgg_nm)
    transformed['sg_nm'] = sg_nm
    transformed['sgg_nm'] = sgg_nm
    transformed['emd_nm'] = None if mapping is None else mapping.eup_myeon_dong_name
    transformed['stdg_dong_cd'] = None if mapping is None else mapping.legal_dong_code
    return (transformed, mapping is None, invalid_date_count, invalid_numeric_count)

def flush_batch(channel, table_name: str, insert_columns: list[str], batch: list[dict[str, object]]) -> int:
    count = channel.write_rows(table_name, insert_columns, batch, source_srid=None)
    return count

def process_data(*, spec: LocalGovLicenseSpec, input_csv_path: Path, mapping_csv_path: Path, table_name: str, output, batch_size: int, dry_run: bool, encoding: str | None=None, use_address_api: bool=True) -> LoadStats:
    mapper = AdminDongMapper.from_csv(mapping_csv_path, include_retired=True)
    stats = LoadStats()
    batch: list[dict[str, object]] = []
    channel = None if output is None else output.channel()
    address_converter = build_optional_juso_converter() if use_address_api else None
    try:
        with input_csv_path.open('r', encoding=encoding or spec.input_encoding, newline='') as source:
            reader = csv.DictReader(source)
            if spec.source_column_map is not None:
                missing_columns = set(spec.source_column_map) - set(reader.fieldnames or [])
                if missing_columns:
                    raise ValueError(f"원천 CSV 필수 컬럼이 없습니다: {', '.join(sorted(missing_columns))}")
            for row in reader:
                stats.source_rows += 1
                transformed, missing_mapping, invalid_date_count, invalid_numeric_count = parse_common_row(normalize_source_row(row, spec), mapper, default_sido_name=spec.default_sido_name, address_converter=address_converter)
                stats.invalid_date_values += invalid_date_count
                stats.invalid_numeric_values += invalid_numeric_count
                if transformed is None:
                    stats.skipped_rows += 1
                    continue
                projected = {column: transformed.get(column) for column in spec.insert_columns}
                stats.missing_mapping_rows += int(missing_mapping)
                if dry_run:
                    stats.loaded_rows += 1
                    continue
                batch.append(projected)
                if len(batch) >= batch_size:
                    stats.loaded_rows += flush_batch(channel, table_name, spec.insert_columns, batch)
                    batch.clear()
        if not dry_run and batch:
            stats.loaded_rows += flush_batch(channel, table_name, spec.insert_columns, batch)
    except Exception:
        if output is not None:
            pass
        raise
    finally:
        if address_converter is not None:
            address_converter.close()
        if channel is not None:
            channel.close()
    return stats
