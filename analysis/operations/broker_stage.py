"""Receive broker data independently of the primary API batch."""

import json
import os
import re


def scopes(entry):
    if set(entry) - {'selector', 'context', 'query', 'districts'} or not all(
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', entry.get(k, '')) for k in ('selector', 'context')):
        raise ValueError('별도 브로커 조회 유형 또는 컨텍스트가 올바르지 않습니다.')
    query = entry.get('query', {})
    if not isinstance(query, dict) or any(not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*', field)
            or not isinstance(value, str) or not value or any(c in value for c in '"\\;\r\n')
            for field, value in query.items()):
        raise ValueError('별도 브로커 조회 조건은 속성별 문자열 비교로 지정합니다.')
    districts = entry.get('districts', [])
    if (not isinstance(districts, list) or any(not isinstance(d, str) or not re.fullmatch(r'[0-9]{5}', d) for d in districts)
            or len(set(districts)) != len(districts) or (districts and 'c1' in query)):
        raise ValueError('별도 브로커 시군구 코드 목록이 올바르지 않습니다.')
    for district in districts or ['all']:
        fields = query if district == 'all' else {'c1': district, **query}
        filters = {'q': ';'.join(f'{k}=={json.dumps(v, ensure_ascii=False)}' for k, v in fields.items())} if fields else {}
        yield district, filters


def spec_for(entry):
    spec = {k: entry[k] for k in ('selector', 'context')}
    spec.update(provider='broker', source_kind='api', models=[], page_retries=1)
    return spec


def collect(api, root, provider, dataset, entry, token):
    spec = spec_for(entry)
    endpoint = {**provider, 'connect_timeout': min(provider.get('connect_timeout', 8), 8),
                'read_timeout': min(provider.get('read_timeout', 20), 20)}
    env_name = provider['credential_env']
    previous = os.environ.get(env_name)
    if token:
        os.environ[env_name] = token
    result = {'dataset': dataset, 'status': 'complete', 'scopes': []}
    try:
        for area, filters in scopes(entry):
            try:
                receipt = api.collect(root / area, endpoint, dataset, spec, 'full', filters, 100, 100)
            except (OSError, ValueError, RuntimeError) as error:
                result.update(status='failed', failed_scope=area, error_type=type(error).__name__, error=str(error))
                break
            result['scopes'].append({'scope': area, **{key: receipt[key] for key in ('rows', 'version', 'outcome')}})
    finally:
        if previous is None:
            os.environ.pop(env_name, None)
        else:
            os.environ[env_name] = previous
    result['rows'] = sum(scope['rows'] for scope in result['scopes'])
    return result
