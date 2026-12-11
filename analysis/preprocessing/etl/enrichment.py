from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
import importlib
import json
import os
import re
import tempfile
from pathlib import Path

from .sources import csv_header, json_records, normalized_row, read_csv, write_csv, xml_records


class EnrichmentRequired(ValueError):
    pass


def snapshot_key(keys, values):
    result = []
    for key, value in zip(keys, values, strict=True):
        text = str(value or '').strip()
        if text and key in ('gpslati', 'gpslong', '위도', '경도', 'latitude', 'longitude'):
            try:
                number = Decimal(text)
                if number.is_finite():
                    text = format(number.normalize(), 'f') if number else '0'
            except InvalidOperation:
                pass
        result.append(text)
    return json.dumps(result, ensure_ascii=False, separators=(',', ':'))


def same_snapshot_patch(left, right):
    def canonical(patch):
        output = dict(patch)
        for key, value in patch.items():
            if key not in ('latitude_after', 'longitude_after', 'latitude', 'longitude', 'gpslati', 'gpslong', '위도', '경도', 'x', 'y'):
                continue
            try:
                number = Decimal(str(value))
                if number.is_finite():
                    output[key] = format(number.normalize(), 'f') if number else '0'
            except InvalidOperation:
                pass
        return output
    return canonical(left) == canonical(right)


class ApiContext:
    def __init__(self, config, work: Path, *, allow_api=False):
        self.config = config
        self.work = work
        self.enabled = bool(config.get('external_api', {}).get('enabled')) and allow_api
        if config.get('external_api', {}).get('enabled') and not allow_api:
            raise ValueError('external_api.enabled requires the explicit --allow-api option')
        self.calls = {'vworld': 0, 'juso': 0}
        self.cache_hits = 0
        self.unavailable = {}
        self.unresolved = {'vworld': 0, 'juso': 0}
        self.cache = {}
        self.sessions = {}
        self.juso = None
        self.cache_dirty = False
        default_cache = work.parent / 'api_response_cache.json'
        cache = Path(config.get('external_api', {}).get('cache_path') or default_cache)
        if cache.exists():
            self.cache = json.loads(cache.read_text(encoding='utf-8'))
        self.cache_path = cache

    def _session(self, provider):
        import requests
        context = self

        class CountingSession(requests.Session):
            def get(self, *args, **kwargs):
                if provider in context.unavailable:
                    raise requests.ConnectionError('Enrichment provider paused for this run')
                context.calls[provider] += 1
                try:
                    kwargs['allow_redirects'] = False
                    response = super().get(*args, **kwargs)
                except requests.RequestException as exc:
                    context.unavailable[provider] = type(exc).__name__
                    raise
                code = response.status_code
                if code in (401, 403, 407, 408, 429) or 300 <= code < 400 or code >= 500:
                    context.unavailable[provider] = f'HTTP {code}'
                    response.close()
                    raise requests.HTTPError('Enrichment endpoint unavailable; request details omitted')
                return response

        if provider not in self.sessions:
            self.sessions[provider] = CountingSession()
        return self.sessions[provider]

    def _key(self, provider, default):
        if not self.enabled or provider in self.unavailable:
            return None
        name = self.config['external_api'].get(f'{provider}_key_env', default)
        key = os.environ.get(name)
        if not key:
            self.unavailable[provider] = 'missing_key'
        return key

    def _remember(self, cache_key, value):
        self.cache[cache_key] = value
        self.cache_dirty = True

    def vworld(self, address: str, *, address_type='PARCEL'):
        address = (address or '').strip()
        if not address:
            self.unresolved['vworld'] += 1
            return None
        cache_key = f'vworld::{address_type}::{address}'
        cached = self.cache.get(cache_key)
        if isinstance(cached, dict) and cached.get('lon') and cached.get('lat'):
            self.cache_hits += 1
            return cached
        key = self._key('vworld', 'VWORLD_API_KEY')
        if key:
            module = importlib.import_module('upstream.preprocess_kndrgtn_bsc_info_coord')
            result = module.request_vworld_coord(self._session('vworld'), api_key=key, address=address,
                                                 address_type=address_type,
                                                 timeout=self.config['external_api'].get('timeout_seconds', 15))
            if result.status == 'OK' and result.lon and result.lat:
                payload = result.to_dict()
                self._remember(cache_key, payload)
                return payload
            if result.status == 'ERROR':
                self.unavailable.setdefault('vworld', 'invalid_or_failed_response')
        self.unresolved['vworld'] += 1
        return None

    def juso_converter(self):
        if self.juso is not None:
            return self.juso
        from cb.juso_address import JusoAddressResult, JusoRoadAddressConverter, build_juso_query_address
        context = self

        class CachedConverter:
            def convert_to_parcel_address(self, address):
                query = build_juso_query_address(address)
                if not query:
                    return None
                cache_key = 'juso::' + query
                value = context.cache.get(cache_key)
                if isinstance(value, dict) and value.get('parcel_address'):
                    context.cache_hits += 1
                    return JusoAddressResult(**value)
                key = context._key('juso', 'JUSO_API_KEY')
                if key:
                    if not hasattr(context, '_juso_client'):
                        context._juso_client = JusoRoadAddressConverter(api_key=key, session=context._session('juso'),
                            timeout=context.config['external_api'].get('timeout_seconds', 15))
                    result = context._juso_client.convert_to_parcel_address(address)
                    if result and result.parcel_address:
                        context._remember(cache_key, vars(result))
                        return result
                context.unresolved['juso'] += 1
                return None

            def close(self):
                pass

        self.juso = CachedConverter()
        return self.juso

    def install(self, engine):
        context = self
        if hasattr(engine, 'build_optional_juso_converter'):
            engine.build_optional_juso_converter = lambda **kwargs: context.juso_converter()
        if hasattr(engine, 'JusoRoadAddressConverter'):
            class Factory:
                @classmethod
                def from_config(cls, **kwargs):
                    return context.juso_converter()
            engine.JusoRoadAddressConverter = Factory

    def close(self):
        for session in self.sessions.values():
            session.close()
        if self.cache_dirty:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.cache_path.parent, mode='w', encoding='utf-8', delete=False) as stream:
                temp = Path(stream.name)
                json.dump(self.cache, stream, ensure_ascii=False, indent=2)
            try:
                temp.replace(self.cache_path)
            finally:
                temp.unlink(missing_ok=True)


ENRICHED_COLUMNS = {
    '06': ('sd_nm', 'sgg_nm', 'emd_nm', 'bnd_adm_cd'),
    '10': ('x', 'y'),
    '12': ('arcode', 'sigungu_name'),
    '15': ('coord_status',),
    '19': ('lnmadr_after', 'latitude_after', 'longitude_after'),
    '29': ('ctpv_nm', 'sgg_nm', 'emd_nm', 'stdg_dong_cd', 'stdg_dong_nm', 'adstr_dong_cd', 'adstr_dong_nm'),
}


def needs_stage(profile, path):
    if path.suffix.lower() in ('.json', '.xml') or profile.get('input_stage') == 'raw':
        return True
    if path.suffix.lower() != '.csv':
        return False
    columns = csv_header(path)
    extra = ENRICHED_COLUMNS.get(profile['id'], ())
    if any(c not in columns for c in extra):
        return True
    if profile.get('input_stage') == 'ready':
        return False
    expected = profile.get('source_columns') or []
    from .sources import canonical
    lookup = {canonical(c): c for c in expected if c}
    return any(canonical(c) in lookup and lookup[canonical(c)] != c for c in columns if c)


def stage_csv(profile, path: Path, config, work: Path, api: ApiContext, snapshots):
    if profile['id'] == '28' and path.suffix.lower() == '.json':
        from cb.convert_cadastral_stats_json_to_csv import build_fieldnames_from_column_map, extract_rows, infer_column_map, load_json, write_csv as write_cadastral_csv
        column_json = profile.get('options', {}).get('column_json')
        if column_json:
            column_json = Path(column_json)
            if not column_json.is_absolute():
                column_json = Path(config['input_root']) / column_json
        elif api.enabled and api.config['external_api'].get('allow_stat_columns_web', True):
            import requests
            column_json = work / 'cadastral_columns.json'
            response = requests.get('https://stat.molit.go.kr/portal/stat/columns.do', params={'formId': '2300', 'styleNum': '2'}, timeout=config['external_api'].get('timeout_seconds', 15))
            response.raise_for_status()
            column_json.write_text(json.dumps(response.json(), ensure_ascii=False), encoding='utf-8')
            api.calls['stat_columns'] = api.calls.get('stat_columns', 0) + 1
        else:
            raise EnrichmentRequired('Cadastral JSON requires options.column_json or explicit permission for the column-metadata web query')
        column_map = infer_column_map(load_json(column_json))
        if not column_map:
            raise ValueError('Cadastral column metadata could not be interpreted')
        rows = extract_rows(load_json(path))
        target = work / 'prepared' / (path.stem + '.csv')
        write_cadastral_csv(rows, target, build_fieldnames_from_column_map(column_map, rows), column_map)
        return target, {'source_file': str(path), 'stage': 'web_json_to_csv', 'snapshot_hits': 0}
    if not needs_stage(profile, path):
        return path, {'snapshot_hits': 0, 'source_file': str(path), 'stage': 'ready'}
    number = profile['id']
    expected = profile.get('source_columns') or []
    record_path = profile.get('record_path', '')
    rows = json_records(path, record_path) if path.suffix.lower() == '.json' else xml_records(path, record_path) if path.suffix.lower() == '.xml' else read_csv(path)
    snapshot = snapshots.get(number, {})
    records = {}
    for old_key, value in snapshot.get('records', {}).items():
        canonical_key = snapshot_key(snapshot.get('keys', []), json.loads(old_key))
        if canonical_key in records and not same_snapshot_patch(records[canonical_key], value):
            raise ValueError('Conflicting enrichment snapshots after coordinate normalization')
        records[canonical_key] = value
    hits = 0
    spatial_required = False
    normalized = []
    for row in rows:
        row = normalized_row(row, expected, profile.get('request_context', {}), number)
        if number == '06' and not row.get('citycode'):
            raise EnrichmentRequired('Bus-stop API records require the request citycode in request_context or the source row')
        key = snapshot_key(snapshot.get('keys', []), [row.get(k) for k in snapshot.get('keys', [])])
        patch = records.get(key)
        if patch is not None:
            hits += 1
            for name, value in patch.items():
                if not row.get(name):
                    row[name] = value
        if number in ('06', '29'):
            if patch is None:
                spatial_required = True
        elif number == '10' and (not row.get('x') or not row.get('y')):
            result = api.vworld(row.get('terminal_addr', ''), address_type='PARCEL')
            fill_coordinates(row, result, 'x', 'y')
        elif number == '12':
            if not row.get('arcode') or not row.get('sigungu_name'):
                raise EnrichmentRequired('Childcare records require the collection request context: arcode and sigungu_name')
        elif number == '15' and (not row.get('lttdcdnt') or not row.get('lngtcdnt')):
            address = row.get('addr', '')
            result = api.vworld(address, address_type='ROAD') or api.vworld(address, address_type='PARCEL')
            fill_coordinates(row, result, 'lngtcdnt', 'lttdcdnt', status=True)
        elif number == '19':
            row['lnmadr_after'] = row.get('lnmadr_after') or row.get('lnmadr', '')
            row['latitude_after'] = row.get('latitude_after') or row.get('latitude', '')
            row['longitude_after'] = row.get('longitude_after') or row.get('longitude', '')
            if not row.get('latitude_after') or not row.get('longitude_after'):
                address = row.get('lnmadr_after') or row.get('lnmadr') or row.get('rdnmadr') or ''
                address_type = 'PARCEL' if row.get('lnmadr_after') or row.get('lnmadr') else 'ROAD'
                result = api.vworld(address, address_type=address_type)
                fill_coordinates(row, result, 'longitude_after', 'latitude_after', status=True)
        normalized.append(row)
    if not normalized and path.suffix.lower() == '.csv':
        header = csv_header(path) or expected
        if not header:
            raise ValueError('CSV source has no header: ' + path.name)
        staged = work / 'prepared' / (path.stem + '.csv')
        staged.parent.mkdir(parents=True, exist_ok=True)
        with staged.open('w', encoding='utf-8-sig', newline='') as stream:
            csv.writer(stream).writerow(header)
        return staged, {'snapshot_hits': hits, 'source_file': str(path), 'stage': 'empty_csv_member'}
    observed = {key for row in normalized for key in row}
    # Wide annual files have different year-labelled fields in each file.
    expected = [key for key in expected if key in observed or not re.match(r'^(?:19|20)\d{2}년', key)]
    columns = list(dict.fromkeys([*expected, *(k for row in normalized for k in row)]))
    staged = work / 'prepared' / (path.stem + '.csv')
    write_csv(staged, normalized, columns)
    if spatial_required:
        staged = spatial_enrichment(number, staged, config, work)
    return staged, {'snapshot_hits': hits, 'source_file': str(path), 'stage': 'raw_to_ready'}


def fill_coordinates(row, result, lon, lat, *, status=False):
    for key, point in ((lon, 'lon'), (lat, 'lat')):
        row[key] = row.get(key) or (result[point] if result else '')
    if status:
        row['coord_refined_addr'] = row.get('coord_refined_addr') or (result.get('refined_addr') if result else '') or ''
        row['coord_status'] = row.get('coord_status') or ('OK' if result else '')


def spatial_enrichment(number, staged, config, work):
    spatial = config.get('spatial', {})
    admin = spatial.get('admin_boundary_shp')
    if not admin or not Path(admin).is_file():
        raise EnrichmentRequired('A new coordinate needs the administrative-boundary SHP; configure spatial.admin_boundary_shp')
    reference = Path(config['reference_root'])
    target = work / 'prepared' / ('spatial_' + staged.name)
    if number == '06':
        module = importlib.import_module('upstream.spatial_join_bus_stop_admin_dong')
        module.enrich_bus_stops(staged, target, Path(admin), reference / '행정동코드.xlsx', lon_column='gpslong', lat_column='gpslati', lookup_cache_csv=work / 'boundary_admin_lookup.csv', rebuild_cache=False)
    else:
        legal = spatial.get('legal_boundary_dir')
        if not legal or not Path(legal).is_dir():
            raise EnrichmentRequired('Rail stations need the legal-boundary directory: spatial.legal_boundary_dir')
        module = importlib.import_module('upstream.spatial_join_rail_station_legal_dong')
        module.enrich_rail_stations(staged, target, Path(legal), Path(admin), reference / '법정동코드 전체자료.txt', reference / '행정동코드_법정동코드 매핑.csv', reference / '센서스 공간정보 지역 코드.xlsx', lon_column='경도', lat_column='위도')
    return target
