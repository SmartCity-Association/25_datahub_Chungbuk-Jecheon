"""Overlay completed broker inputs without deleting baseline or inferring missing values."""

from collections import defaultdict
from contextlib import closing
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import json
import re
import sqlite3
import tempfile

import broker_stage


SPORTS = {
    '25': 'tn_lcl_gov_cprs_spts_fclt_stat',
    '26': 'tn_lcl_gov_fitness_centers_stat',
    '27': 'tn_lcl_gov_martial_arts_dojo_stat',
}
SCHOOL = 'tn_emhsch_lctn_stat'
MOVEMENT = 'tn_inout_popltn_stat'
HOUSEHOLDS = 'tn_hh_mbr_cnt_hh_stat'
TABLES = {**SPORTS, '30': SCHOOL, '36': MOVEMENT, '39': HOUSEHOLDS}
MODELS = {**dict.fromkeys(SPORTS, {'commercial', 'settlement', 'population_risk'}),
          '30': {'settlement', 'population_risk'}, '36': {'population_risk'}, '39': {'population_risk'}}
CB = '충청북도'
CITIES = dict(zip('43110 43130 43150 43720 43730 43740 43745 43750 43760 43770 43800'.split(),
    '청주시 충주시 제천시 보은군 옥천군 영동군 증평군 진천군 괴산군 음성군 단양군'.split(), strict=True))
CENSUS_CODES = dict(zip('33040 33020 33030 33520 33530 33540 33590 33550 33560 33570 33580'.split(), CITIES, strict=True))
SEX = {'계': 'T', '남자': 'M', '여자': 'F'}
MOVEMENT_KEY = ('sgg_cd', 'stdr_yr', 'gndr', 'inout_se_nm')
REGION_FIELDS = ('adstr_dong_cd', 'ctpv_nm', 'sg_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd')
FACILITY_FIELDS = {
    'bplc_nm': ('bplcNm',), 'sals_stts_cd': ('salsSttsCd',), 'sals_stts_nm': ('salsSttsNm',),
    'dtl_sals_stts_cd': ('dtlSalsSttsCd',), 'dtl_sals_stts_nm': ('dtlSalsSttsNm',),
    'lotno_addr': ('lotnoAddr', 'lctnLotnoAddr'), 'road_nm_addr': ('roadNmAddr', 'lctnRoadNmAddr'),
    'opn_atmy_grp_cd': ('opnAtmyGrpCd',), 'lctn_zip': ('lctnZip',), 'road_nm_zip': ('roadNmZip',),
}
SPORTS_DATES = {'lcpmt': ('lcpmtYmd',), 'lcpmt_rtrcn': ('lcpmtRtrcnYmd',), 'clsbiz': ('clsbizYmd',),
                'tcbiz_bgng': ('tcbizBgngYmd',), 'tcbiz_end': ('tcbizEndYmd',)}
SCHOOL_FIELDS = {
    'schl_nm': ('schoolName',), 'schl_grd_se_nm': ('schoolLevel',), 'oper_stts_nm': ('operationStatus',),
    'lotno_addr': ('jibunAddress', 'lnmadr'), 'road_nm_addr': ('roadAddress', 'rdnmadr'),
    'fndn_frm_nm': ('foundationType',), 'bnhh_se_nm': ('mainBranchType',), 'ctpv_ofed_nm': ('sidoEduOfficeName',),
}
SCHOOL_DATES = {'fndn': ('foundationDate',), 'data_ref': ('dataReferenceDate',)}


def selected(catalog, root, state, entries, datasets, model):
    from module import api_collection as api

    for dataset in datasets:
        if model not in MODELS.get(dataset, ()):
            continue
        marker = state / 'broker_completed' / (dataset + '.json')
        if not marker.is_file():
            marker = state / 'broker_staged' / (dataset + '.json')
        if not marker.is_file():
            continue
        receipt = api.read(marker)
        if receipt.get('status') != 'complete' or receipt.get('dataset') != dataset:
            continue
        entry = entries[dataset]
        scopes = dict(broker_stage.scopes(entry))
        if [s['scope'] for s in receipt['scopes']] != list(scopes):
            continue
        output = []
        for item in receipt['scopes']:
            area, version = item['scope'], item['version']
            directory = api.location(root / 'broker_pending' / area, dataset, 'full')
            manifest = api.snapshot(directory, version)
            if (manifest.get('source_fingerprint') != api.source_fingerprint(
                    catalog['providers']['broker'], broker_stage.spec_for(entry), scopes[area])
                    or manifest['dataset'] != dataset or manifest['scope'] != 'full' or manifest['rows'] != item['rows']):
                break
            output.append({**item, 'dataset': dataset, 'file': directory / 'versions' / version / 'records.sqlite3'})
        else:
            yield from output


def entities(receipts):
    for receipt in receipts:
        with closing(sqlite3.connect(receipt['file'].resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
            count = 0
            for (body,) in db.execute('SELECT body FROM records ORDER BY id'):
                count += 1
                if count > receipt['rows'] or count > 100_000:
                    raise ValueError('Invalid broker input record count')
                yield receipt['scope'], json.loads(body, parse_float=Decimal)
            if count != receipt['rows']:
                raise ValueError('Invalid broker input record count')


def get(entity, *names):
    from module import api_collection as api

    return next((str(value).strip() for name in names if (value := api.value(entity, name)) is not None
                 and str(value).strip()), None)


def fields(entity, aliases):
    return {k: value for k, names in aliases.items() if (value := get(entity, *names)) is not None}


def dates(entity, aliases):
    result = {}
    for name, keys in aliases.items():
        raw = get(entity, *keys)
        if raw is None:
            continue
        match = re.fullmatch(r'(\d{4})-?(\d{2})-?(\d{2})(?:[T ].*)?', raw)
        try:
            parsed = date(*map(int, match.groups())) if match else None
        except ValueError:
            parsed = None
        if parsed:
            result.update({name + '_date_raw': raw, name + '_ymd': parsed.strftime('%Y%m%d'), name + '_dt': parsed})
    return result


def address_mapping(mapper, address):
    if not address or not address.startswith((CB + ' ', '충북 ')):
        return {}
    match = mapper.choose_by_address(address)
    if not match or not match.admin_dong_code.startswith('43'):
        return {}
    city = CITIES.get('43110' if match.admin_dong_code[:4] == '4311' else match.admin_dong_code[:5])
    if not city:
        return {}
    return dict(zip(REGION_FIELDS, (match.admin_dong_code, CB, city, match.sigungu_name,
                                    match.eup_myeon_dong_name, match.legal_dong_code), strict=True))


def coordinate(row, entity, dataset, schema):
    if dataset == '30':
        names, keys = ('lon', 'lat'), (('longitude',), ('latitude',))
    else:
        names, keys = ('crd_info_x', 'crd_info_y'), (('crdInfoX',), ('crdInfoY',))
    try:
        lon, lat = (Decimal(get(entity, *k) or 'NaN') for k in keys)
        if not lon.is_finite() or not lat.is_finite():
            return
        if dataset != '30' and not (abs(lon) <= 180 and abs(lat) <= 90):
            from pyproj import Transformer

            lon, lat = map(lambda n: Decimal(str(n)), Transformer.from_crs(5174, 4326, always_xy=True).transform(float(lon), float(lat)))
        if not (125 <= lon <= 130 and 33 <= lat <= 39):
            return
        for name, number in zip(names, (lon, lat), strict=True):
            field = schema.field(name)
            row[name] = number.quantize(Decimal(1).scaleb(-field.type.scale)) if hasattr(field.type, 'scale') else float(number)
    except (InvalidOperation, ValueError, OverflowError):
        return


def facilities(dataset, originals, records, mapper, schema):
    key_field = 'schl_id' if dataset == '30' else 'mng_no'
    index = defaultdict(list)
    for pos, row in enumerate(originals):
        index[row[key_field]].append(pos)
    output = {'new': 0, 'corrected': 0, 'unmapped': 0, 'outside_chungbuk': 0, 'ambiguous': 0,
              'missing_required': 0}
    seen = set()
    for _, entity in records:
        key = get(entity, 'schoolId' if dataset == '30' else 'mngNo')
        if not key or key in seen:
            raise ValueError(dataset + ': missing or duplicate facility identifier')
        seen.add(key)
        positions = index[key]
        if len(positions) > 1:
            output['ambiguous'] += 1
            continue
        old = originals[positions[0]] if positions else {}
        patch = fields(entity, SCHOOL_FIELDS if dataset == '30' else FACILITY_FIELDS)
        address = patch.get('lotno_addr') or patch.get('road_nm_addr')
        if (old and old.get('ctpv_nm') not in (None, CB)) or (address and not address.startswith((CB + ' ', '충북 '))):
            output['outside_chungbuk'] += 1
            continue
        if (not old or not old.get('adstr_dong_cd') or any(old.get(k) != patch[k] for k in ('lotno_addr', 'road_nm_addr') if k in patch)):
            mapping = address_mapping(mapper, address)
            if not mapping:
                output['unmapped'] += 1
                if not old:
                    continue
                # Keep the old address/code pair when a changed address cannot be mapped.
                for k in ('lotno_addr', 'road_nm_addr'):
                    patch.pop(k, None)
            else:
                patch.update(mapping)
                if dataset in SPORTS:
                    patch['sg_cd'] = '43110' if mapping['adstr_dong_cd'].startswith('4311') else mapping['adstr_dong_cd'][:5]
        patch.update(dates(entity, SCHOOL_DATES if dataset == '30' else SPORTS_DATES))
        if address is None or not old or any(k in patch for k in REGION_FIELDS) or (
                address == old.get('lotno_addr') or address == old.get('road_nm_addr')):
            coordinate(patch, entity, dataset, schema)
        if dataset in SPORTS and not old:
            sample = next((r for r in originals if r.get('industry_name')), {})
            patch.update({k: sample.get(k) for k in ('industry_name', 'industry_keyword')})
        merged = {**old, **{k: v for k, v in patch.items() if k in schema.names}, key_field: key}
        required = ('schl_nm', 'schl_grd_se_nm', 'oper_stts_nm', 'fndn_dt', 'lat', 'lon') if dataset == '30' else (
            'bplc_nm', 'sals_stts_nm', 'lcpmt_dt', 'crd_info_x', 'crd_info_y')
        if not old and any(merged.get(k) is None for k in required):
            output['missing_required'] += 1
            continue
        if old and merged != old:
            originals[positions[0]] = merged
            output['corrected'] += 1
        elif not old:
            originals.append(merged)
            output['new'] += 1
    return output


def integer(entity):
    value = get(entity, 'dt')
    if value in (None, '-', '...'):
        return None
    if not re.fullmatch(r'[0-9]{1,19}(?:\.0+)?', value) or (count := int(Decimal(value))) > 2**63 - 1:
        raise ValueError('Invalid broker KOSIS count')
    return count


def movement(originals, records):
    index = {tuple(row[k] for k in MOVEMENT_KEY): row for row in originals}
    incoming = {}
    for area, entity in records:
        year, code, item = get(entity, 'prdDe'), get(entity, 'c1'), get(entity, 'itmId')
        sex = SEX.get(get(entity, 'c2Nm'))
        if (area != code or code not in CITIES or item != 'T20' or get(entity, 'c1Nm') != CITIES[code]
                or not re.fullmatch(r'\d{4}', year or '') or sex is None):
            raise ValueError('36: invalid KOSIS outflow scope')
        value = integer(entity)
        if value is not None:
            key = (code, year, sex, '총전출')
            if incoming.setdefault(key, value) != value:
                raise ValueError('36: conflicting KOSIS outflow counts')
    output = {'new': 0, 'corrected': 0, 'no_inflow_pair': 0, 'unverified_old_boundary': 0}
    for key, value in incoming.items():
        code, year, sex, direction = key
        if code == '43110' and year < '2015':
            output['unverified_old_boundary'] += 1
            continue
        if (code, year, sex, '총전입') not in index:
            output['no_inflow_pair'] += 1
            continue
        old = index.get(key)
        if old is None:
            originals.append(dict(zip(MOVEMENT_KEY, key, strict=True)) | {
                'ctpv_nm': CB, 'sgg_nm': CITIES[code], 'inout_popltn_cnt': value})
            output['new'] += 1
        elif old['inout_popltn_cnt'] != value:
            old['inout_popltn_cnt'] = value
            output['corrected'] += 1
    return output


def household_reference(records, paths):
    import pyarrow.parquet as pq

    census = {}
    for area, entity in records:
        code = CENSUS_CODES.get(area)
        year = get(entity, 'prdDe')
        if (not code or get(entity, 'c1') != area or get(entity, 'c1Nm') != CITIES[code]
                or get(entity, 'c2') != '000' or not re.fullmatch(r'\d{4}', year or '')):
            raise ValueError('39: invalid KOSIS household scope')
        if get(entity, 'itmId') != 'T00':
            continue
        value = integer(entity)
        if value is not None and census.setdefault((code, year), value) != value:
            raise ValueError('39: conflicting KOSIS household counts')
    current = defaultdict(int)
    for path in paths:
        data = pq.read_table(path, columns=['sg_cd', 'stdr_yr', 'one_psn_hh_cnt'],
                             filters=[('ctpv_nm', '=', CB), ('stdr_mm', '=', '12'), ('emd_nm', '!=', '')])
        for row in data.to_pylist():
            key = (row['sg_cd'], row['stdr_yr'])
            if key in census and row['one_psn_hh_cnt'] is not None:
                current[key] += row['one_psn_hh_cnt']
    return [{'sgg_cd': code, 'sgg_nm': CITIES[code], 'stdr_yr': year, 'census_one_person': value,
             'registration_one_person': current.get((code, year))} for (code, year), value in sorted(census.items())]


def prepare(cfg, version, receipts, reference, work):
    import pyarrow.parquet as pq
    import pyarrow as pa
    from module import hub_sources as hub, input_store as store
    from preprocessing.src.cb.admin_dong_mapping import AdminDongMapper

    if not receipts:
        return version, {}, None
    root = store.store_root(cfg)
    with hub._lock(root), tempfile.TemporaryDirectory(prefix='.broker_merge_', dir=root) as temp:
        base = store.load(cfg, version, verify=False)
        entries = base['datasets'].copy()
        changes, by_dataset, comparison = {}, defaultdict(list), None
        for receipt in receipts:
            by_dataset[receipt['dataset']].append(receipt)
        mapper = None
        for dataset, batch in by_dataset.items():
            table = TABLES[dataset]
            previous = store._validate_entry(store.data_root(cfg), entries[table])
            files = [Path(f['path']) for f in previous['files']]
            if dataset == '39':
                comparison = household_reference(entities(batch), files)
                hub.atomic_json(work / 'households_reference.json', {
                    'source': 'DT1PL1502', 'applied_to_model': False, 'rows': comparison})
                changes[table + ':broker_reference'] = {'new': 0, 'corrected': 0, 'reference_rows': len(comparison)}
                continue
            if sum(pq.read_metadata(p).num_rows for p in files) > 100_000:
                raise ValueError('Broker baseline exceeds the small input row limit: ' + table)
            schema = pq.read_schema(files[0])
            records = [row for p in files for row in pq.read_table(p).cast(schema).to_pylist()]
            if dataset == '36':
                counts = movement(records, entities(batch))
            else:
                if mapper is None:
                    mapper = AdminDongMapper.from_csv(reference, sido_name=CB)
                counts = facilities(dataset, records, entities(batch), mapper, schema)
            changes[table] = counts
            if counts['new'] or counts['corrected']:
                path = Path(temp) / (table + '.parquet')
                pq.write_table(pa.Table.from_pylist(records, schema=schema), path, compression='zstd')
                source = hub.signature({'base': previous['version'], 'broker_adapter': hub.digest(Path(__file__)),
                                        'versions': [r['version'] for r in batch]})
                entries[table] = store._save_object(cfg, previous['contract'], [path], source,
                                                  {'broker_versions': [r['version'] for r in batch]})
        merged = hub.signature({'model': cfg['model'], 'period': cfg['period'],
                                'datasets': {key: entry['version'] for key, entry in entries.items()}})
        if merged != base['version']:
            target = root / cfg['model'] / 'snapshots' / (merged + '.json')
            if not target.is_file():
                hub.atomic_json(target, {'model': cfg['model'], 'period': cfg['period'], 'status': 'complete',
                                         'version': merged, 'created_at': store.now(), 'datasets': entries})
        return merged, changes, comparison
