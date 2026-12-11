"""Collect verified NGSI-LD inputs without publishing an analysis snapshot."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import time
from urllib.parse import urlsplit
import uuid

from . import hub_sources as hub
from .input_store import now


ROOT = Path(__file__).resolve().parents[1]
PAGE_BYTES = 16 * 1024 * 1024
TOKEN = r'[A-Za-z0-9][A-Za-z0-9_-]*'
VERSION = r'[a-f0-9]{64}'
SOURCE_PROVIDER = {'api': 'broker', 'file': 'file_etl'}


class RetryablePageError(ValueError):
    pass


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def catalog(path):
    cfg = read(path)
    if 'extends' in cfg:
        overlay = cfg
        path = (path.parent / overlay['extends']).resolve()
        cfg = read(path)
        if 'extends' in cfg or set(overlay) - {'extends', 'providers', 'datasets'}:
            raise ValueError('Invalid API catalog overlay')
        for section in ('providers', 'datasets'):
            for name, values in overlay.get(section, {}).items():
                if name not in cfg[section] or not isinstance(values, dict):
                    raise ValueError('Unknown API catalog entry: ' + name)
                if section == 'providers' and set(values) - {
                    'url', 'context_base', 'connect_timeout', 'read_timeout', 'ca_file', 'allow_http'
                }:
                    raise ValueError('Unsupported API provider setting: ' + name)
                if section == 'datasets' and set(values) - {'selector', 'context', 'page_size', 'max_pages'}:
                    raise ValueError('Unsupported API dataset setting: ' + name)
                cfg[section][name].update(values)
    tables = {row['table']: set(row['models']) for row in read(path.parent / cfg['analysis_catalog'])['datasets']}
    for spec in cfg['datasets'].values():
        models = tables[spec['table']].copy()
        if models.intersection({'settlement', 'population_risk'}) or spec['table'] == 'living_population_{month}':
            models.add('elderly_welfare')
        spec['models'] = sorted(models)
    return cfg


def scope_parameters(spec, value, *, probe=False):
    if spec.get('scope_kind') == 'land_parcel':
        if not value:
            return 'full', {}
        if not re.fullmatch(r'[0-9]{19}', value) or not value.startswith(spec['region_code']):
            raise ValueError('토지특성 범위는 선택한 시군구의 19자리 필지고유번호(PNU)여야 합니다.')
        return value, {'q': f'{spec["parcel_field"]}=="{value}"'}
    if spec.get('scope_kind') == 'transport_origin':
        if not value:
            return 'full', {}
        if not re.fullmatch(r'[0-9]{4}-[0-9]{1,12}', value):
            raise ValueError('수단별 OD는 --scope YYYY-출발지존코드로 지정합니다.')
        year, origin = value.split('-')
        return value, {'q': f'origin_zone_code=="{origin}";reference_year=="{year}"'}
    if spec.get('scope_kind') == 'resident_population':
        if not value and probe:
            return 'full', {}
        match = re.fullmatch(r'([0-9]{4})(0[1-9]|1[0-2])(?:-([0-9]{5})(?:-([0-9]{10}))?)?', value or '')
        if not match:
            raise ValueError('전국 주민등록인구는 --scope YYYYMM[-시군구코드[-행정동코드]]로 지정합니다.')
        year, month, district, dong = match.groups()
        expected = ({'adstr_dong_cd': dong} if dong else {'sgg_cd': district} if district else {})
        expected.update(stdr_yr=year, stdr_mm=month)
        return value, {'q': ';'.join(f'{f}=="{v}"' for f, v in expected.items())}
    field = spec.get('scope_field')
    if not value and (not field or probe or spec.get('scope_optional')):
        since = spec.get('collection_since_year')
        if since is not None:
            if not re.fullmatch(r'[0-9]{4}', str(since)):
                raise ValueError('월별 전체 수집 기준연도가 올바르지 않습니다.')
            return 'full', {'q': f'stdr_yr>="{since}"'}
        return 'full', {}
    if not field or not value:
        raise ValueError('이 데이터셋에는 설정된 형식의 --scope가 필요합니다.')
    digits = spec['scope_digits']
    period, _, region = value.partition('-')
    formats = {4: '%Y', 6: '%Y%m', 8: '%Y%m%d'}
    if digits not in formats or not re.fullmatch(rf'[0-9]{{{digits}}}', period):
        raise ValueError('수집 기준일은 설정된 YYYY, YYYYMM 또는 YYYYMMDD 형식입니다.')
    datetime.strptime(period, formats[digits])
    scope_filters = {field: period}
    if '-' in value:
        region_field = spec.get('scope_region_field', {}).get(str(len(region)))
        if not region_field or not re.fullmatch(r'[0-9]{5}|[0-9]{10}', region):
            raise ValueError('수집 지역코드 범위가 올바르지 않습니다.')
        scope_filters[region_field] = region
    return value, {'q': ';'.join(f'{k}=={json.dumps(v)}' for k, v in scope_filters.items())}


def location(root, dataset, scope):
    if not re.fullmatch(TOKEN, dataset) or not re.fullmatch(TOKEN, scope):
        raise ValueError('데이터셋 ID 또는 수집 구간 형식이 올바르지 않습니다.')
    return root / dataset / scope


def parameters(ep, spec, filters):
    url = urlsplit(ep['url'])
    schemes = ('https', 'http') if ep.get('allow_http') is True else ('https',)
    if url.scheme not in schemes or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError('API URL must not include credentials or query parameters; HTTPS is required by default')
    if not spec.get('selector'):
        raise ValueError('확정된 조회 유형 또는 데이터셋 ID가 없습니다.')
    env = ep['credential_env']
    credential = os.environ.get(env)
    if not credential:
        raise ValueError('인증 환경변수 미설정: ' + env)
    headers = {'Accept': 'application/json', ep['credential_header']: ep.get('credential_prefix', '') + credential}
    if spec.get('context'):
        headers['Link'] = '<' + ep['context_base'].rstrip('/') + '/' + spec['context'] + '.jsonld>'
    return headers, {ep['selector_param']: spec['selector'], 'count': 'true', **filters}


def page(session, ep, headers, params, *, offset, limit):
    timeout = (ep.get('connect_timeout', 10), ep.get('read_timeout', 90))
    if any(type(value) not in (int, float) or not 0 < value <= 3600 for value in timeout):
        raise ValueError('API timeouts must be positive seconds up to 3600')
    ca = ep.get('ca_file')
    if ca is not None and (not Path(ca).is_absolute() or not Path(ca).is_file()):
        raise ValueError('API CA file must be an existing absolute container path')
    try:
        with session.get(ep['url'], params={**params, 'offset': offset, 'limit': limit}, headers=headers,
                         timeout=timeout, allow_redirects=False, stream=True,
                         **({'verify': ca} if ca is not None else {})) as response:
            if response.status_code in (408, 429, 500, 502, 503, 504):
                raise RetryablePageError(f'API 조회 실패: HTTP {response.status_code}')
            if response.status_code != 200:
                raise ValueError(f'API 조회 실패: HTTP {response.status_code}')
            content = bytearray()
            for chunk in response.iter_content(65536):
                if len(content) + len(chunk) > PAGE_BYTES:
                    raise ValueError('API 페이지 응답 크기 초과. --page-size를 낮춰 다시 조회해야 합니다.')
                content.extend(chunk)
            records = json.loads(content, parse_float=Decimal)
            header = response.headers.get('NGSILD-Results-Count')
    except OSError as exc:
        raise RetryablePageError('API 연결 오류: ' + type(exc).__name__) from None
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError('API 연결 또는 JSON 응답 오류: ' + type(exc).__name__) from None
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise ValueError('API 응답이 NGSI-LD 객체 배열이 아닙니다.')
    if len(records) > limit or header is not None and not re.fullmatch('[0-9]+', header):
        raise ValueError('API 페이지 크기 또는 전체 건수 헤더가 올바르지 않습니다.')
    return records, None if header is None else int(header)


def fetch_page(session, ep, headers, params, *, offset, limit, retries):
    for attempt in range(retries + 1):
        try:
            return page(session, ep, headers, params, offset=offset, limit=limit)
        except RetryablePageError:
            if attempt == retries:
                raise
            time.sleep(2 ** (attempt + 1))


def iter_pages(session, ep, headers, params, limit, maximum, workers, retries):
    first, total = fetch_page(session, ep, headers, params, offset=0, limit=limit, retries=retries)
    yield first, total
    if not first or total is not None and len(first) >= total:
        return
    if workers > 1 and total is not None and len(first) == limit:
        from concurrent.futures import ThreadPoolExecutor
        import requests

        if (total + limit - 1) // limit > maximum:
            return

        def fetch(offset):
            with requests.Session() as worker_session:
                rows, count = fetch_page(worker_session, ep, headers, params, offset=offset, limit=limit, retries=retries)
                if count == total and len(rows) != min(limit, total - offset):
                    raise ValueError('페이지가 명시된 건수보다 적거나 많습니다.')
                return rows, count

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for start in range(limit, total, workers * limit):
                yield from pool.map(fetch, range(start, min(start + workers * limit, total), limit))
        return
    read = len(first)
    for _ in range(1, maximum):
        rows, total = fetch_page(session, ep, headers, params, offset=read, limit=limit, retries=retries)
        yield rows, total
        read += len(rows)
        if not rows or total is not None and read >= total:
            return


def value(row, key):
    raw = row.get(key)
    return raw.get('value') if isinstance(raw, dict) else raw


def json_line(row):
    if isinstance(row, Decimal):
        return str(row)
    if isinstance(row, list):
        return '[' + ','.join(map(json_line, row)) + ']'
    if isinstance(row, dict):
        return '{' + ','.join(json_line(key) + ':' + json_line(v) for key, v in sorted(row.items())) + '}'
    return json.dumps(row, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def observation_period(row, spec, scope):
    if spec.get('scope_kind') == 'land_parcel':
        return None
    if scope != 'full':
        return scope.split('-', 1)[0]
    parts = [str(value(row, key)) for key in spec.get('period_fields', [])]
    if len(parts) == 1 and re.fullmatch(r'\d{4}(?:\d{2}(?:\d{2})?)?', parts[0]):
        return parts[0]
    if len(parts) == 2 and re.fullmatch(r'\d{4}', parts[0]) and re.fullmatch(r'0?[1-9]|1[0-2]', parts[1]):
        return parts[0] + parts[1].zfill(2)
    return None


def record(row, spec, scope):
    key = row.get('id')
    if not isinstance(key, str) or not key or not isinstance(row.get('type'), str):
        raise ValueError('응답 레코드에 id 또는 type이 없습니다.')
    if spec.get('scope_kind') == 'land_parcel':
        pnu = str(value(row, spec['parcel_field']))
        if not re.fullmatch(r'[0-9]{19}', pnu) or not pnu.startswith(spec['region_code']) or scope not in ('full', pnu):
            raise ValueError('응답에 토지특성 수집 범위 밖의 필지가 있습니다.')
    elif scope != 'full':
        if spec.get('scope_kind') == 'resident_population':
            period, *areas = scope.split('-')
            expected = {'stdr_yr': period[:4], 'stdr_mm': period[4:]}
            expected.update(zip(('sgg_cd', 'adstr_dong_cd'), areas))
        elif spec.get('scope_kind') == 'transport_origin':
            year, origin = scope.split('-')
            expected = {'reference_year': year, 'origin_zone_code': origin}
        else:
            period, _, region = scope.partition('-')
            expected = {spec['scope_field']: period}
            if region:
                expected[spec['scope_region_field'][str(len(region))]] = region
        if any(str(value(row, name)) != expected_value for name, expected_value in expected.items()):
            raise ValueError('응답에 수집 범위 밖의 데이터가 있어 저장을 중단했습니다.')
    since = spec.get('collection_since_year')
    if since is not None and (not re.fullmatch(r'[0-9]{4}', str(value(row, 'stdr_yr')))
                              or str(value(row, 'stdr_yr')) < str(since)):
        raise ValueError('응답에 월별 수집 기준연도보다 이전인 데이터가 있습니다.')
    substantive = {k: v for k, v in row.items() if k not in {'createdAt', 'modifiedAt'}}
    return key, hashlib.sha256(json_line(substantive).encode('utf-8')).hexdigest(), json_line(row), observation_period(row, spec, scope)


def download(db, session, ep, spec, scope, filters, limit, maximum):
    headers, params = parameters(ep, spec, filters)
    db.execute('PRAGMA page_size=16384')
    db.execute('CREATE TABLE records (id TEXT PRIMARY KEY, hash TEXT NOT NULL, body TEXT NOT NULL, period TEXT) WITHOUT ROWID')
    db.execute('CREATE INDEX record_fingerprints ON records (id, hash)')
    workers = spec.get('page_workers', 1)
    retries = spec.get('page_retries', 0)
    if type(workers) is not int or not 1 <= workers <= 3 or type(retries) is not int or not 0 <= retries <= 3:
        raise ValueError('페이지 동시 조회는 1~3, 재시도는 0~3으로 설정합니다.')
    with closing(iter_pages(session, ep, headers, params, limit, maximum, workers, retries)) as pages:
        return write_pages(db, ep, spec, scope, pages)


def write_pages(db, ep, spec, scope, pages):
    offset, count = 0, None
    for rows, total in pages:
        if ep.get('require_count') and total is None:
            raise ValueError('전체 건수 헤더가 없어 File ETL 수집을 확정할 수 없습니다.')
        if offset and count != total:
            raise ValueError('수집 중 API 전체 건수가 변경되었습니다.')
        count = total
        if count in ep.get('unverified_totals', []):
            raise ValueError(f'API 전체 제공 범위 미확인: 응답 건수 {count}. 운영 스냅샷으로 저장하지 않습니다.')
        if not rows:
            if count not in (None, offset):
                raise ValueError('전체 건수에 도달하기 전에 빈 페이지가 반환되었습니다.')
            break
        try:
            with db:
                db.executemany('INSERT INTO records VALUES (?, ?, ?, ?)', (record(row, spec, scope) for row in rows))
        except sqlite3.IntegrityError:
            raise ValueError('API 페이지에서 동일 엔터티 ID가 중복되어 수집을 확정할 수 없습니다.') from None
        offset += len(rows)
        if count is not None and offset >= count:
            if offset != count:
                raise ValueError('API 전체 건수와 수집 건수가 다릅니다.')
            break
    else:
        raise ValueError('최대 페이지에 도달했습니다. 불완전한 수집본은 저장하지 않습니다.')
    if not offset:
        raise ValueError('조회 결과가 비어 있습니다. 기존 수집본은 유지합니다.')
    digest = hashlib.sha256()
    # Read the small covering index instead of scanning the cached entity bodies.
    for key, fingerprint in db.execute('SELECT id, hash FROM records INDEXED BY record_fingerprints ORDER BY id'):
        digest.update((json_line([key, fingerprint]) + '\n').encode('utf-8'))
    return offset, digest.hexdigest()


def current(directory):
    pointer = directory / 'current.json'
    return snapshot(directory, read(pointer)['version']) if pointer.is_file() else None


def snapshot(directory, version):
    if not re.fullmatch(VERSION, version):
        raise ValueError('수집 버전 형식이 올바르지 않습니다.')
    folder = directory / 'versions' / version
    data = read(folder / 'manifest.json')
    if data.get('version') != version or data.get('status') != 'complete' or not (folder / 'records.sqlite3').is_file():
        raise ValueError('완료된 수집 버전이 아닙니다.')
    return data


def change_summary(db, previous_file, changes_file):
    if previous_file is not None:
        db.execute('ATTACH DATABASE ? AS previous', (previous_file.resolve().as_uri() + '?mode=ro',))
        removed = db.execute('SELECT COUNT(*) FROM previous.records p WHERE NOT EXISTS '
                             '(SELECT 1 FROM records r WHERE r.id=p.id)').fetchone()[0]
        if removed:
            raise ValueError(f'기존 엔터티 {removed}건 미반환. 삭제 또는 누락 여부 확인 전까지 기존 수집본을 유지합니다.')
        records = db.execute('SELECT r.body, (p.id IS NULL), r.period, p.period FROM records r LEFT JOIN previous.records p '
                             'ON r.id=p.id WHERE p.id IS NULL OR r.hash<>p.hash ORDER BY r.id')
    else:
        return None, None, [p for (p,) in db.execute('SELECT DISTINCT period FROM records WHERE period IS NOT NULL ORDER BY period')]
    added, updated = 0, 0
    periods = set()
    with changes_file.open('w', encoding='utf-8', newline='\n') as dest:
        for body, is_added, period, old_period in records:
            dest.write(body + '\n')
            added += is_added
            updated += not is_added
            periods.update(p for p in (period, old_period) if p)
    return added, updated, sorted(periods)


def source_fingerprint(ep, spec, filters):
    return hub.signature({'url': ep['url'], 'selector': spec['selector'], 'context': spec.get('context'),
                          'filters': filters, 'period_fields': spec.get('period_fields')})


def collect(root, ep, dataset, spec, scope, filters, page_size, maximum):
    import requests

    if spec.get('hold'):
        raise ValueError('운영 수집 보류: ' + spec['hold'])
    if 'source_kind' in spec:
        provider = SOURCE_PROVIDER.get(spec['source_kind'])
        if provider is None or spec.get('provider') != provider:
            raise ValueError('원천의 수급 방식과 운영 수집 경로가 다릅니다.')
    directory = location(root, dataset, scope)
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '_' + uuid.uuid4().hex[:8]
    run_file = directory / 'runs' / (run_id + '.json')
    log = {'dataset': dataset, 'scope': scope, 'started_at': now(), 'status': 'running'}
    with hub._lock(directory):
        hub.atomic_json(run_file, log)
        try:
            previous = current(directory)
            source = source_fingerprint(ep, spec, filters)
            if previous and previous['source_fingerprint'] != source:
                raise ValueError('API 출처 또는 조회 조건이 기존 수집본과 다릅니다. 별도 수집 기준을 설정해야 합니다.')
            versions = directory / 'versions'
            versions.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.collect_', dir=directory) as temp:
                stage = Path(temp) / 'stage'
                stage.mkdir()
                previous_file = versions / previous['version'] / 'records.sqlite3' if previous else None
                db_path = stage / 'records.sqlite3'
                with closing(sqlite3.connect(str(db_path), uri=True)) as db, requests.Session() as session:
                    rows, digest = download(db, session, ep, spec, scope, filters, page_size, maximum)
                    if previous and previous['content_hash'] == digest:
                        result = {**previous, 'outcome': 'unchanged', 'added': 0, 'updated': 0, 'periods': []}
                    else:
                        added, updated, periods = change_summary(db, previous_file, stage / 'changes.jsonl')
                        version = hub.signature([source, digest, previous['version'] if previous else None])
                        result = {'source_fingerprint': source, 'content_hash': digest, 'rows': rows,
                                  'dataset': dataset, 'scope': scope, 'models': spec['models'],
                                  'version': version, 'status': 'complete', 'completed_at': now(),
                                  'outcome': 'changed' if previous else 'baseline', 'added': added, 'updated': updated,
                                  'periods': periods}
                if result['outcome'] != 'unchanged':
                    hub.atomic_json(stage / 'manifest.json', result)
                    # A failed pointer write can leave a valid, unpublished immutable version.
                    final = versions / result['version']
                    if not final.exists():
                        stage.rename(final)
                    else:
                        snapshot(directory, result['version'])
                    hub.atomic_json(directory / 'current.json', {'version': result['version']})
            hub.atomic_json(run_file, {**log, 'status': 'complete', 'completed_at': now(), **result})
            return result
        except BaseException as exc:
            hub.atomic_json(run_file, {**log, 'status': 'failed', 'error_type': type(exc).__name__, 'completed_at': now()})
            raise


def applied_status(directory, spec):
    latest = current(directory)
    versions = {model: read(file)['version'] if (file := directory / 'applied' / (model + '.json')).is_file()
                else None for model in spec['models']}
    return {'collected': latest, 'applied': versions,
            'pending_models': [model for model, version in versions.items() if latest and version != latest['version']]}


def main(argv=None):
    parser = argparse.ArgumentParser(description='데이터허브 API 수집 및 분석 반영 상태 관리 (업무 DB 미변경)')
    parser.add_argument('action', choices=('list', 'probe', 'collect', 'status', 'export', 'mark-applied'))
    parser.add_argument('--config', type=Path, default=ROOT / 'config/api_collection.json')
    parser.add_argument('--store', type=Path, default=ROOT / 'data/api_received')
    parser.add_argument('--dataset', help='수집 설정 ID (list로 확인)')
    parser.add_argument('--scope', help='데이터셋별 수집 기준 연도·월·일 (YYYY, YYYYMM, YYYYMMDD)')
    parser.add_argument('--page-size', type=int, default=200)
    parser.add_argument('--max-pages', type=int, default=10000)
    parser.add_argument('--model', help='반영을 확인한 모델 (mark-applied 전용)')
    parser.add_argument('--version', help='수집 완료 버전 (export, mark-applied 전용)')
    args = parser.parse_args(argv)
    try:
        cfg = catalog(args.config)
        if args.action == 'list':
            result = cfg['datasets']
        else:
            if args.dataset not in cfg['datasets']:
                raise ValueError('알 수 없는 --dataset입니다. list를 먼저 확인해야 합니다.')
            if not 1 <= args.page_size <= 1000 or args.max_pages < 1:
                raise ValueError('page-size는 1~1000, max-pages는 양수여야 합니다.')
            spec = cfg['datasets'][args.dataset]
            scope, filters = scope_parameters(spec, args.scope, probe=args.action == 'probe')
            directory = location(args.store, args.dataset, scope)
            ep = cfg['providers'].get(spec.get('provider'))
            if args.action == 'status':
                result = applied_status(directory, spec)
            elif args.action == 'mark-applied':
                if args.model not in spec['models'] or not args.version:
                    raise ValueError('등록 가능한 --model과 확인된 --version이 필요합니다.')
                with hub._lock(directory):
                    snapshot(directory, args.version)
                    result = {'model': args.model, 'version': args.version, 'applied_at': now()}
                    hub.atomic_json(directory / 'applied' / (args.model + '.json'), result)
            elif args.action == 'export':
                item = snapshot(directory, args.version) if args.version else current(directory)
                if item is None:
                    raise ValueError('내보낼 수집 완료 버전이 없습니다.')
                db_file = directory / 'versions' / item['version'] / 'records.sqlite3'
                with closing(sqlite3.connect(db_file.resolve().as_uri() + '?mode=ro', uri=True)) as db:
                    for (body,) in db.execute('SELECT body FROM records ORDER BY id'):
                        print(body)
                return 0
            elif ep is None:
                raise ValueError(spec.get('hold', 'API 제공 경로 미설정'))
            elif args.action == 'probe':
                import requests

                headers, params = parameters(ep, spec, filters)
                with requests.Session() as session:
                    rows, total = page(session, ep, headers, params, offset=0, limit=min(args.page_size, 5))
                result = {'dataset': args.dataset, 'rows': len(rows), 'api_total': total,
                          'fields': sorted({key for row in rows for key in row}), 'hold': spec.get('hold')}
            else:
                result = collect(args.store, ep, args.dataset, spec, scope, filters, args.page_size, args.max_pages)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        print(f'API 수집 오류: {exc}', file=sys.stderr)
        return 1
