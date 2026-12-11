"""Validate standardized mart snapshots and replace them in one transaction."""
import csv
from datetime import datetime
from decimal import Decimal, localcontext
import json
from pathlib import Path
import re

import sqlalchemy as sa


def tables(cfg):
    return json.loads(Path(cfg['mart_schema']).read_text(encoding='utf-8'))['tables']


def records(cfg, table):
    file = Path(cfg['paths']['standardized_directory']) / (table['name'] + '.csv')
    result = []
    with file.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != [c['name'] for c in table['columns']]:
            raise ValueError('마트 컬럼·순서 불일치: ' + file.name)
        for number, raw in enumerate(reader, 2):
            row = {}
            for col in table['columns']:
                value, typ = raw[col['name']], col['type'].upper()
                if value in ('', None):
                    if not col['nullable']:
                        raise ValueError(f'{file.name}:{number}: NULL 불가 {col["name"]}')
                    row[col['name']] = None
                    continue
                numeric = re.fullmatch(r'(?:NUMERIC|DECIMAL)\((\d+),\s*(\d+)\)', typ)
                if numeric or typ in ('INTEGER', 'BIGINT', 'SMALLINT'):
                    n = Decimal(value)
                    if not n.is_finite():
                        raise ValueError('유한하지 않은 수치: ' + col['name'])
                    if numeric:
                        precision, scale = map(int, numeric.groups())
                        with localcontext() as ctx:
                            ctx.prec = max(96, precision + scale + 4)
                            if abs(n) >= Decimal(10) ** (precision - scale) or n != n.quantize(Decimal(1).scaleb(-scale)):
                                raise ValueError(f'{file.name}:{number}: 정밀도 초과 {col["name"]}')
                        row[col['name']] = n
                    else:
                        bits = {'SMALLINT': 16, 'INTEGER': 32, 'BIGINT': 64}[typ]
                        if n != n.to_integral_value() or not -(2 ** (bits - 1)) <= n < 2 ** (bits - 1):
                            raise ValueError('정수 범위 초과: ' + col['name'])
                        row[col['name']] = int(n)
                else:
                    match = re.fullmatch(r'(CHAR|VARCHAR)\((\d+)\)', typ)
                    if not match:
                        raise ValueError('지원하지 않는 마트 자료형: ' + typ)
                    length = int(match[2])
                    if len(value) > length or (match[1] == 'CHAR' and len(value) != length):
                        raise ValueError(f'{file.name}:{number}: 길이 초과 {col["name"]}')
                    if typ == 'CHAR(8)' and col['name'].endswith('ymd'):
                        if not re.fullmatch('[0-9]{8}', value) or datetime.strptime(value, '%Y%m%d').strftime('%Y%m%d') != value:
                            raise ValueError('일자 형식 오류: ' + col['name'])
                    if typ == 'CHAR(6)' and col['name'] in ('crtr_ym', 'crt_ym'):
                        if not re.fullmatch('[0-9]{4}(0[1-9]|1[0-2])', value) or value.startswith('0000'):
                            raise ValueError('연월 형식 오류: ' + col['name'])
                    row[col['name']] = value
            if 'crt_ym' in row and row['crt_ym'] != cfg['period']['creation_year_month']:
                raise ValueError('생성연월 불일치: ' + file.name)
            result.append(row)
    if not result:
        raise ValueError('빈 마트는 자동 적재하지 않습니다: ' + file.name)
    keys = [tuple(r[k] for k in table['pk']) for r in result]
    if len(set(keys)) != len(keys):
        raise ValueError('기본키 중복: ' + file.name)
    return result


def validate_schema(conn, definitions, schema=None):
    inspector = sa.inspect(conn)
    for table in definitions:
        name = table['name']
        if name not in inspector.get_table_names(schema=schema):
            raise ValueError('생성 SQL을 먼저 실행해 주세요: ' + name)
        actual_columns = inspector.get_columns(name, schema=schema)
        expected_names = {c['name'] for c in table['columns']}
        if any(c.get('computed') is not None and c['name'] in expected_names for c in actual_columns):
            raise ValueError('DB 생성 컬럼은 적재 대상에 포함할 수 없습니다: ' + name)
        columns = [c for c in actual_columns if c.get('computed') is None]
        if [c['name'] for c in columns] != [c['name'] for c in table['columns']]:
            raise ValueError('DB 컬럼·순서 불일치: ' + name)
        for actual, expected in zip(columns, table['columns'], strict=True):
            typ, contract = actual['type'], expected['type'].upper()
            numeric = re.fullmatch(r'(?:NUMERIC|DECIMAL)\((\d+),\s*(\d+)\)', contract)
            if numeric:
                valid = isinstance(typ, sa.Numeric) and (typ.precision, typ.scale) == tuple(map(int, numeric.groups()))
            elif contract in ('BIGINT', 'INTEGER', 'SMALLINT'):
                family = {'BIGINT': sa.BigInteger, 'INTEGER': sa.Integer, 'SMALLINT': sa.SmallInteger}[contract]
                valid = isinstance(typ, family)
                if contract == 'INTEGER':
                    valid = valid and not isinstance(typ, (sa.BigInteger, sa.SmallInteger))
            else:
                match = re.fullmatch(r'(CHAR|VARCHAR)\((\d+)\)', contract)
                family = sa.CHAR if match[1] == 'CHAR' else sa.VARCHAR
                valid = isinstance(typ, family) and typ.length == int(match[2])
            if not valid or bool(actual['nullable']) != expected['nullable']:
                raise ValueError('DB 자료형·NULL 불일치: ' + name + '.' + expected['name'])
        if inspector.get_pk_constraint(name, schema=schema)['constrained_columns'] != table['pk']:
            raise ValueError('DB 기본키 불일치: ' + name)
        if conn.dialect.name in ('mysql', 'mariadb'):
            engine = conn.execute(sa.text('SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:n'), {'n': name}).scalar_one()
            if engine.upper() != 'INNODB':
                raise ValueError('InnoDB가 필요합니다: ' + name)


def load(cfg, engine):
    from .llm_mart_load import load_snapshots
    from .model_io import check
    check(cfg, 'analysis')
    definitions = tables(cfg)
    prepared = [(t, records(cfg, t)) for t in definitions]
    return [{'table': item['table'], 'rows': item['total_rows']}
            for item in load_snapshots(cfg, engine, prepared)]
