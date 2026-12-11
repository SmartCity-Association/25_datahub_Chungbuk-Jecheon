"""Adapt ServiceBroker KOSIS records using the existing source loading rules."""

from decimal import Decimal, ROUND_HALF_UP
import re

from preprocessing.kosis_loading.rules import biz, birth_rate, fiscal, reference, youth_move

from . import api_collection as api


TABLE_IDS = {
    '33': 'DT_118N_SAUPN78',
    '34': 'DT_1YL20921', '35': 'DT_1YL20921',
    '37': 'DT_1B8000I', '38': 'DT_1YL20642',
}
FIELDS = {'C1': 'c1', 'C1_NM': 'c1Nm', 'C2_NM': 'c2Nm',
          'C3_NM': 'c3Nm', 'ITM_NM': 'itmNm', 'PRD_DE': 'prdDe', 'DT': 'dt'}
METADATA_FIELDS = {'id', 'type', 'datasetId', '@context'}
CRUDE_BIRTH_ITEM = '조출생률 (천명당)'
BIZ_ITEMS = ('사업체수', '총종사자수_계', '총종사자수_남자', '총종사자수_여자')
BIZ_METRICS = ('biz_cnt', 'ttl_emply_cnt', 'male_emply_cnt', 'female_emply_cnt')


def _kosis_rows(dataset, entities):
    for entity in entities:
        if set(entity) <= METADATA_FIELDS:
            continue
        row = {name: api.value(entity, key) for name, key in FIELDS.items()}
        if (dataset == '33' and api.value(entity, 'tblId') == TABLE_IDS[dataset]
                and str(row['C1']) not in reference.CHUNGBUK_BUSINESS_STATS_CODE_NAME_MAP):
            continue
        code_pattern = r'[0-9]{4}zone_[0-9]{4}' if dataset == '33' else r'[0-9]+'
        if (api.value(entity, 'tblId') != TABLE_IDS[dataset]
                or not re.fullmatch(r'[0-9]{4}', str(row['PRD_DE']))
                or not re.fullmatch(code_pattern, str(row['C1']))
                or not row['C1_NM'] or not row['ITM_NM']
                or (dataset == '38' and not row['C2_NM'])):
            raise ValueError(f'{dataset} 브로커 KOSIS 응답의 통계표, 기준연도 또는 분류값이 올바르지 않습니다.')
        yield {name: '' if value is None else str(value) for name, value in row.items()}


def _youth_rows(dataset, rows):
    selected = [r for r in rows if r['C2_NM'] in youth_move.TARGET_ITEMS]
    names, codes = youth_move.build_region_mapping(selected, reference.ADMIN_DONG_CODE_PATH)
    seen = {}
    for row in selected:
        raw_code, year, item = (row[k] for k in ('C1', 'PRD_DE', 'C2_NM'))
        if raw_code not in names:
            continue
        value = youth_move.parse_decimal(row['DT'])
        if value is None:
            continue
        key = (codes.get(raw_code, raw_code).zfill(5), year, item)
        if key in seen and seen[key] != value:
            raise ValueError(f'{dataset} 청년순이동 지표의 같은 지역·연도에 서로 다른 값이 있습니다.')
        seen[key] = value
    records, _, _ = youth_move.transform_rows(selected, admin_code_path=reference.ADMIN_DONG_CODE_PATH)
    return (row for row in records if all(row[k] is not None for k in youth_move.TARGET_ITEMS.values()))


def _business_rows(rows):
    admin = reference.load_admin_dong_sgg_mapping(reference.ADMIN_DONG_CODE_PATH)
    names, codes = reference.build_custom_kosis_sgg_mappings(reference.CHUNGBUK_BUSINESS_STATS_CODE_NAME_MAP, admin)
    grouped = {}
    for row in rows:
        code = row['C1']
        item = row['ITM_NM']
        if code not in names or item not in BIZ_ITEMS:
            continue
        key = (code, row['PRD_DE'], row['C2_NM'], row['C3_NM'])
        target = grouped.setdefault(key, {'TBL_ID': TABLE_IDS['33'], 'C1': codes[code],
                                          '시도': names[code][0], '시군구': names[code][1],
                                          **{field: row[field] for field in ('PRD_DE', 'C2_NM', 'C3_NM')}})
        if item in target and biz.parse_bigint(target[item]) != biz.parse_bigint(row['DT']):
            raise ValueError('33 같은 지역·연도·업종·규모의 사업체 지표가 중복됩니다.')
        target[item] = row['DT']
    for group in grouped.values():
        row = biz.transform_row(group)
        if row is not None and all(row[field] is not None for field in BIZ_METRICS):
            yield row


def transform(dataset, entities):
    rows = list(_kosis_rows(dataset, entities))
    if not rows:
        return
    if dataset == '33':
        yield from _business_rows(rows)
    elif dataset == '38':
        yield from _youth_rows(dataset, rows)
    elif dataset == '37':
        admin = reference.load_admin_dong_sgg_mapping(reference.ADMIN_DONG_CODE_PATH)
        names, codes = reference.build_nationwide_kosis_sgg_mappings(rows, admin)
        selected = [r for r in rows if r['ITM_NM'] == CRUDE_BIRTH_ITEM and r['C1'] in names]
        for row in reference.enrich_rows_with_admin_names(selected, names, ('시도', '시군구'), codes):
            if result := birth_rate.transform_row(row):
                yield result
    else:
        scope = 'chungbuk' if dataset == '35' else 'nation'
        mapping = fiscal.build_raw_region_mapping(rows, scope=scope)
        for row in rows:
            result = fiscal.transform_row(row, scope=scope, raw_region_mapping=mapping)
            if result is not None and result['fsc_indep_rt'] is not None:
                if dataset == '34' and result['fsc_indep_rt'].is_finite():
                    # The established nationwide analysis series uses one decimal place.
                    result['fsc_indep_rt'] = result['fsc_indep_rt'].quantize(
                        Decimal('0.1'), rounding=ROUND_HALF_UP)
                yield result


def scope_incoming(dataset, baseline, incoming):
    if dataset not in TABLE_IDS:
        return incoming
    periods = {row['stdr_yr'] for row in baseline.values()}
    if not periods:
        raise ValueError(f'{dataset} API와 대조할 기존 기준연도가 없습니다.')
    latest = max(periods)
    regions = {(r['sgg_cd'], r['ctpv_nm'], r['sgg_nm']) for r in baseline.values()}
    incoming = {k: r for k, r in incoming.items()
                if (r['sgg_cd'], r['ctpv_nm'], r['sgg_nm']) in regions}
    if dataset == '33':
        def group_key(row):
            return row['sgg_cd'], row['induty_cl_cd'], row['size_cl_cd']

        required = {group_key(row) for row in baseline.values() if row['stdr_yr'] == latest}
        future = {}
        for row in incoming.values():
            if row['stdr_yr'] > latest:
                future.setdefault(row['stdr_yr'], set()).add(group_key(row))
        complete = {year for year, keys in future.items() if required <= keys}
        return {k: r for k, r in incoming.items() if k in baseline or r['stdr_yr'] in complete}
    if dataset == '34':
        # The model uses the highest year to build the national benchmark.
        required = {r['sgg_cd'] for r in baseline.values() if r['stdr_yr'] == latest}
        future = {}
        for row in incoming.values():
            if row['stdr_yr'] > latest:
                future.setdefault(row['stdr_yr'], set()).add(row['sgg_cd'])
        complete = {year for year, codes in future.items() if required <= codes}
        incoming = {k: r for k, r in incoming.items() if k in baseline or r['stdr_yr'] in complete}
    return incoming
