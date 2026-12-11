"""Offline extraction of the delivered SQL plans into portable JSON contracts.

Run from the public-code directory with:
python -m module.llm_mart_contracts --repository-root <repository>
No delivery builder, Docker command, API, or database is invoked.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from .llm_mart_expr import compile_expr, expression_type, union_type

CONFIG = Path(__file__).resolve().parents[1] / 'config'


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def parse_branch(query):
    projection, remainder = query.strip().split('\nFROM ', 1)
    fields = []
    for line in projection.splitlines()[1:]:
        match = re.fullmatch(r'\s*(.+) AS `([a-z0-9_]+)`,?', line)
        if not match:
            raise ValueError('Unsupported delivered projection: ' + line)
        fields.append({'name': match[2], 'expression': compile_expr(match[1])})
    lines = remainder.splitlines()
    match = re.fullmatch(r'`(\w+)` AS ([ds])', lines[0])
    if not match:
        raise ValueError('Unsupported delivered FROM: ' + lines[0])
    branch = {'source': match[1], 'alias': match[2], 'fields': fields, 'filters': [], 'group_by': []}
    for line in lines[1:]:
        if line.startswith('LEFT JOIN '):
            match = re.fullmatch(r'LEFT JOIN `(\w+)` AS s ON (.+)', line)
            if not match:
                raise ValueError('Unsupported delivered JOIN: ' + line)
            pairs = [part.split('=') for part in match[2].split(' AND ')]
            if any(not re.fullmatch(r's\.\w+', left) or not re.fullmatch(r'd\.\w+', right)
                   for left, right in pairs):
                raise ValueError('Unsupported delivered JOIN keys')
            branch['join'] = {'source': match[1], 'left': [right for _, right in pairs],
                              'right': [left for left, _ in pairs]}
        elif line.startswith('WHERE '):
            for condition in line[6:].split(' AND '):
                match = re.fullmatch(r'([ds]\.\w+) IN \((.+)\)', condition)
                if match:
                    values = [compile_expr(value)['value'] for value in match[2].split(',')]
                    branch['filters'].append({'column': match[1], 'values': values})
                else:
                    match = re.fullmatch(r'([ds]\.\w+)=(.+)', condition.replace('`', ''))
                    if not match:
                        raise ValueError('Unsupported delivered WHERE: ' + condition)
                    branch['filters'].append({'column': match[1], 'values': [compile_expr(match[2])['value']]})
        elif line.startswith('GROUP BY '):
            branch['group_by'] = [part.strip() for part in line[9:].split(',')]
        else:
            raise ValueError('Unsupported delivered SQL clause: ' + line)
    return branch


def compile_view(view, base_tables):
    branches = [parse_branch(query) for query in view['query'].split('\nUNION ALL\n')]
    # Older projection packages quote column identifiers; normalize only identifiers.
    columns_by_branch = []
    for branch in branches:
        columns = {branch['alias'] + '.' + c['name']: c for c in base_tables[branch['source']]['columns']}
        if branch.get('join'):
            columns.update({'s.' + c['name']: c for c in base_tables[branch['join']['source']]['columns']})
        columns_by_branch.append(columns)
    names = [field['name'] for field in branches[0]['fields']]
    if any([f['name'] for f in b['fields']] != names for b in branches):
        raise ValueError('Delivered UNION column order differs: ' + view['name'])
    if 'keys' in view:
        keys = view['keys']
    elif view['name'] == 'vw_dong_ksic_stor_srvl_rt':
        keys = ['mois_dong_cd', 'crtr_ym', 'ksic_sclsf_cd']
    elif branches[0]['group_by']:
        keys = [field['name'] for field in branches[0]['fields']
                if field['expression'].get('value') in branches[0]['group_by']]
    else:
        mapping = {f['expression'].get('value'): f['name'] for f in branches[0]['fields']
                   if f['expression']['op'] == 'column'}
        keys = [mapping[branches[0]['alias'] + '.' + key] for key in base_tables[branches[0]['source']]['pk']]
        if len(branches) > 1:
            keys.append('rsdnt_vstr_se_cd')
    descriptions = {f['name']: f.get('description', '') for f in view.get('fields', view.get('columns', []))}
    definitions = []
    for index, name in enumerate(names):
        typ = union_type([expression_type(branch['fields'][index]['expression'], cols)
                          for branch, cols in zip(branches, columns_by_branch, strict=True)])
        definitions.append({'name': name, 'type': typ, 'nullable': name not in keys,
                            'description': descriptions.get(name, '')})
    return {'name': 'tn_llm_' + view['name'].removeprefix('vw_'), 'view': view['name'],
            'title': view.get('title', ''), 'query': view['query'], 'pk': keys,
            'columns': definitions, 'branches': branches}


def extract(repository_root, config_directory=CONFIG):
    """Mechanically extract contracts; preserve existing model mappings."""
    root, config = Path(repository_root), Path(config_directory)
    commercial_path = root / '90_작업이력/개발검증/tmp/cbsm_delivery_261106/plan.json'
    jecheon_path = root / '90_작업이력/개발검증/tmp/jecheon_llm_261106/plan.json'
    others_path = root / '90_작업이력/개발검증/tmp/other_llm_261102/plan.json'
    commercial, jecheon, others = map(read_json, [commercial_path, jecheon_path, others_path])
    schema = read_json(config / 'commercial_mart_schema.json')
    new = commercial['tables'][-1]
    if new['table_name'] != 'tn_dong_ksic_stor_stats':
        raise ValueError('Unexpected latest commercial store contract')
    if new['table_name'] not in {t['name'] for t in schema['tables']}:
        schema['tables'].append({'name': new['table_name'], 'logical': new['description'], 'pk': new['pk_columns'],
                                 'columns': [{'name': c['target'], 'type': c['db_type'],
                                              'nullable': c['target'] not in new['pk_columns'],
                                              'description': c['description']} for c in new['columns']]})
        write_json(config / 'commercial_mart_schema.json', schema)
    mart = read_json(config / 'mart_contracts.json')
    if new['table_name'] not in {t['target'] for t in mart['models']['commercial']}:
        mart['models']['commercial'].append({'source': Path(new['input_file']).stem, 'target': new['table_name'],
                                            'pk': new['pk_columns'], 'columns': deepcopy(new['columns'])})
        write_json(config / 'mart_contracts.json', mart)
    models = {}
    jobs = [('commercial', commercial, commercial_path, 'commercial_mart_schema.json'),
            ('jecheon_poi', jecheon, jecheon_path, 'jecheon_poi_mart_schema.json')]
    jobs += [(name, package, others_path, filename) for name, package, filename in
             zip(['settlement', 'population_risk'], others['packages'],
                 ['settlement_mart_schema.json', 'population_mart_schema.json'], strict=True)]
    for model, plan, source, filename in jobs:
        base = read_json(config / filename)['tables']
        lookup = {t['name']: t for t in base}
        # Backticks are identifier quoting, not changes to SQL or literal text.
        tables = []
        for view in plan['views']:
            normalized = deepcopy(view)
            normalized['query'] = re.sub(r'([ds])\.`(\w+)`', r'\1.\2', view['query'])
            table = compile_view(normalized, lookup)
            table['query'] = view['query']
            tables.append(table)
        models[model] = {'source_plan': source.relative_to(root).as_posix(),
                         'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                         'delivery': '261106' if model in ('commercial', 'jecheon_poi') else '261102',
                         'base_tables': base, 'tables': tables}
    contract = {'version': 1, 'numeric_policy': 'Decimal; MariaDB div_precision_increment=4; ROUND_HALF_UP',
                'mapping': 'vw_<suffix> -> tn_llm_<suffix>', 'models': models}
    write_json(config / 'llm_contracts.json', contract)
    return contract


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository-root', required=True, type=Path)
    args = parser.parse_args()
    result = extract(args.repository_root)
    print({name: len(model['tables']) for name, model in result['models'].items()})
