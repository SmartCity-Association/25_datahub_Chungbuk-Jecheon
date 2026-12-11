from __future__ import annotations
import argparse
import csv
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import requests
PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / 'config' / 'api_keys.json'
DEFAULT_INPUT_CSV = PROJECT_ROOT / 'output' / '노인복지시설' / '충청북도_노인복지시설현황_202511.csv'
DEFAULT_OUTPUT_CSV = PROJECT_ROOT / 'output' / '노인복지시설' / '충청북도_노인복지시설현황_202511_좌표보강.csv'
DEFAULT_CACHE_JSON = PROJECT_ROOT / 'output' / '노인복지시설' / 'vworld_senior_welfare_fclt_coord_cache.json'
VWORLD_API_URL = 'https://api.vworld.kr/req/address'

@dataclass
class CoordResult:
    status: str
    refined_addr: str | None = None
    lon: str | None = None
    lat: str | None = None
    query_addr: str | None = None
    query_type: str | None = None
    error: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> 'CoordResult':
        return cls(status=str(data.get('status') or ''), refined_addr=blank_to_none(data.get('refined_addr')), lon=blank_to_none(data.get('lon')), lat=blank_to_none(data.get('lat')), query_addr=blank_to_none(data.get('query_addr')), query_type=blank_to_none(data.get('query_type')), error=blank_to_none(data.get('error')))

    def to_dict(self) -> dict[str, str | None]:
        return {'status': self.status, 'refined_addr': self.refined_addr, 'lon': self.lon, 'lat': self.lat, 'query_addr': self.query_addr, 'query_type': self.query_type, 'error': self.error}

@dataclass
class RunStats:
    total_rows: int = 0
    target_rows: int = 0
    existing_coord_rows: int = 0
    no_address_rows: int = 0
    cache_hit_rows: int = 0
    api_request_count: int = 0
    success_rows: int = 0
    not_found_rows: int = 0
    error_rows: int = 0
    road_query_rows: int = 0
    parcel_retry_rows: int = 0

def blank_to_none(value: object) -> str | None:
    normalized = str(value or '').strip()
    if not normalized or normalized.lower() in {'nan', 'none', 'null'}:
        return None
    return normalized

def has_coord(row: dict[str, str]) -> bool:
    return bool(blank_to_none(row.get('lat')) and blank_to_none(row.get('lon')))

def load_vworld_api_key(config_path: Path=CONFIG_PATH) -> str:
    if not config_path.exists():
        raise FileNotFoundError(f'API 키 설정 파일을 찾을 수 없습니다: {config_path}. config/api_keys.json.example 파일을 복사해 config/api_keys.json 을 생성하세요.')
    config = json.loads(config_path.read_text(encoding='utf-8'))
    api_key = str(config.get('vworld', {}).get('api_key', '')).strip()
    if not api_key:
        raise RuntimeError('config/api_keys.json 에 vworld.api_key 값이 없습니다.')
    return api_key

def load_cache(cache_path: Path) -> dict[str, CoordResult]:
    if not cache_path.exists():
        return {}
    data = json.loads(cache_path.read_text(encoding='utf-8'))
    return {key: CoordResult.from_dict(result) for key, result in data.items()}

def save_cache(cache_path: Path, cache: dict[str, CoordResult]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = cache_path.with_suffix(cache_path.suffix + '.tmp')
    temp_path.write_text(json.dumps({key: result.to_dict() for key, result in cache.items()}, ensure_ascii=False, indent=2), encoding='utf-8')
    temp_path.replace(cache_path)

def normalize_address_space(address: str) -> str:
    return re.sub('\\s+', ' ', address.replace('\xa0', ' ')).strip()

def normalize_address(address: object) -> str | None:
    normalized = blank_to_none(address)
    if normalized is None:
        return None
    normalized = re.sub('\\b진천근\\b', '진천군', normalized)
    normalized = normalize_address_space(normalized)
    if normalized.startswith('충청북도'):
        return normalized
    return f'충청북도 {normalized}'

def strip_trailing_descriptors(address: str) -> str:
    cleaned = normalize_address_space(address)
    cleaned = re.sub('\\s*(내|앞|옆|인근|주변|부근|일원|정문|후문)\\s*$', '', cleaned).strip()
    return cleaned

def extract_road_address(address: str) -> str | None:
    cleaned = strip_trailing_descriptors(address)
    match = re.search('^(.+?(?:로|길)\\s*\\d+(?:-\\d+)?)', cleaned)
    if not match:
        return None
    return normalize_address_space(match.group(1))

def extract_until_lot_number(address: str) -> str | None:
    cleaned = strip_trailing_descriptors(address)
    match = re.search('^(.+?\\s+\\d+(?:-\\d+)?)', cleaned)
    if not match:
        return None
    return normalize_address_space(match.group(1))

def build_query_candidates(address: str) -> list[str]:
    candidates: list[str] = []
    for candidate in (address, strip_trailing_descriptors(address), extract_road_address(address), extract_until_lot_number(address)):
        normalized = normalize_address_space(candidate or '')
        if normalized and normalized not in candidates:
            candidates.append(normalized)
    return candidates

def cache_key(address_type: str, address: str) -> str:
    return f'{address_type.upper()}::{normalize_address_space(address)}'

def parse_vworld_response(payload: dict[str, Any], query_addr: str, address_type: str) -> CoordResult:
    response_body = payload.get('response', {})
    status = str(response_body.get('status', '')).upper()
    if status != 'OK':
        return CoordResult(status='NOT_FOUND', query_addr=query_addr, query_type=address_type)
    refined_addr = response_body.get('refined', {}).get('text')
    point = response_body.get('result', {}).get('point', {})
    lon = blank_to_none(point.get('x'))
    lat = blank_to_none(point.get('y'))
    if not lon or not lat:
        return CoordResult(status='NOT_FOUND', refined_addr=refined_addr, query_addr=query_addr, query_type=address_type)
    return CoordResult(status='OK', refined_addr=refined_addr, lon=lon, lat=lat, query_addr=query_addr, query_type=address_type)

def request_vworld_coord(session: requests.Session, *, api_key: str, address: str, address_type: str, timeout: int) -> CoordResult:
    last_error: str | None = None
    for query_addr in build_query_candidates(address):
        try:
            response = session.get(VWORLD_API_URL, params={'service': 'address', 'request': 'getcoord', 'crs': 'epsg:4326', 'format': 'json', 'type': address_type, 'address': query_addr, 'key': api_key}, timeout=timeout)
            response.raise_for_status()
            result = parse_vworld_response(response.json(), query_addr, address_type)
            if result.status == 'OK':
                return result
        except Exception as exc:
            last_error = f'{type(exc).__name__}: {exc}'
    if last_error:
        return CoordResult(status='ERROR', query_addr=address, query_type=address_type, error=last_error)
    return CoordResult(status='NOT_FOUND', query_addr=address, query_type=address_type)

def request_with_fallback(session: requests.Session, *, api_key: str, address: str, timeout: int) -> tuple[CoordResult, bool]:
    road_result = request_vworld_coord(session, api_key=api_key, address=address, address_type='ROAD', timeout=timeout)
    if road_result.status == 'OK':
        return (road_result, False)
    parcel_result = request_vworld_coord(session, api_key=api_key, address=address, address_type='PARCEL', timeout=timeout)
    if parcel_result.status == 'OK':
        return (parcel_result, True)
    return (road_result if road_result.status == 'ERROR' else parcel_result, True)

def append_after(fieldnames: list[str], target_column: str, new_columns: list[str]) -> list[str]:
    result: list[str] = []
    inserted = False
    for fieldname in fieldnames:
        result.append(fieldname)
        if fieldname == target_column:
            result.extend((column for column in new_columns if column not in result))
            inserted = True
    if not inserted:
        result.extend((column for column in new_columns if column not in result))
    return result

def enrich_row(row: dict[str, str], normalized_address: str | None, result: CoordResult | None) -> dict[str, str]:
    output = dict(row)
    output['lctn_daddr_after'] = normalized_address or ''
    output['lat'] = blank_to_none(row.get('lat')) or (None if result is None else result.lat) or ''
    output['lon'] = blank_to_none(row.get('lon')) or (None if result is None else result.lon) or ''
    output['coord_refined_addr'] = '' if result is None else result.refined_addr or ''
    output['coord_query_addr'] = '' if result is None else result.query_addr or ''
    output['coord_query_type'] = '' if result is None else result.query_type or ''
    output['coord_status'] = 'EXISTING' if has_coord(row) else '' if result is None else result.status
    output['coord_error'] = '' if result is None else result.error or ''
    return output

def process_csv(*, input_csv: Path, output_csv: Path, cache_json: Path, api_key: str, request_interval: float, retry_count: int, retry_interval: float, timeout: int, cache_save_interval: int, max_rows: int | None) -> RunStats:
    cache = load_cache(cache_json)
    stats = RunStats()
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with requests.Session() as session:
        with input_csv.open('r', encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source)
            original_fieldnames = list(reader.fieldnames or [])
            new_columns = ['lctn_daddr_after', 'lat', 'lon', 'coord_refined_addr', 'coord_query_addr', 'coord_query_type', 'coord_status', 'coord_error']
            fieldnames = append_after(original_fieldnames, 'lctn_daddr', new_columns)
            with output_csv.open('w', encoding='utf-8-sig', newline='') as target:
                writer = csv.DictWriter(target, fieldnames=fieldnames)
                writer.writeheader()
                for row in reader:
                    if max_rows is not None and stats.total_rows >= max_rows:
                        break
                    stats.total_rows += 1
                    normalized_address = normalize_address(row.get('lctn_daddr'))
                    if has_coord(row):
                        stats.existing_coord_rows += 1
                        writer.writerow(enrich_row(row, normalized_address, None))
                        continue
                    stats.target_rows += 1
                    if not normalized_address:
                        stats.no_address_rows += 1
                        writer.writerow(enrich_row(row, normalized_address, CoordResult(status='NO_ADDRESS')))
                        continue
                    stats.road_query_rows += 1
                    key = cache_key('BOTH', normalized_address)
                    if key in cache:
                        stats.cache_hit_rows += 1
                        result = cache[key]
                    else:
                        result = CoordResult(status='ERROR', query_addr=normalized_address, query_type='ROAD', error='요청 전 오류')
                        used_parcel_retry = False
                        for attempt in range(retry_count + 1):
                            result, used_parcel_retry = request_with_fallback(session, api_key=api_key, address=normalized_address, timeout=timeout)
                            stats.api_request_count += 1
                            if result.status in {'OK', 'NOT_FOUND'}:
                                break
                            if attempt < retry_count:
                                time.sleep(retry_interval)
                        stats.parcel_retry_rows += int(used_parcel_retry)
                        cache[key] = result
                        time.sleep(request_interval)
                    if result.status == 'OK':
                        stats.success_rows += 1
                    elif result.status == 'NOT_FOUND':
                        stats.not_found_rows += 1
                    else:
                        stats.error_rows += 1
                    writer.writerow(enrich_row(row, normalized_address, result))
                    if cache_save_interval > 0 and stats.target_rows % cache_save_interval == 0:
                        save_cache(cache_json, cache)
                        print('진행:', f'전체 {stats.total_rows:,}행', f'대상 {stats.target_rows:,}행', f'성공 {stats.success_rows:,}행', f'API {stats.api_request_count:,}회')
    save_cache(cache_json, cache)
    return stats
