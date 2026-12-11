"""Validate and transactionally load the seven standardized population-risk marts."""
import csv
import hashlib
from decimal import Decimal, localcontext
import json
from pathlib import Path
import re

import sqlalchemy as sa


def table_schema(config):
    return json.loads(Path(config['mart_schema']).read_text(encoding='utf-8'))['tables']


def records(config, table):
    file = Path(config['paths']['standardized_directory']) / (table['name'] + '.csv')
    with file.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != [c['name'] for c in table['columns']]:
            raise ValueError('표준 마트 컬럼 또는 순서 불일치: ' + file.name)
        result = []
        for line, raw in enumerate(reader, 2):
            row = {}
            for column in table['columns']:
                value = raw[column['name']]
                if value in ('', None):
                    if not column['nullable']:
                        raise ValueError(f'{file.name}:{line}: NULL 불가 {column["name"]}')
                    row[column['name']] = None
                    continue
                match = re.fullmatch(r'(NUMERIC|DECIMAL)\((\d+),(\d+)\)', column['type'])
                if match:
                    precision, scale = int(match[2]), int(match[3])
                    number = Decimal(value)
                    with localcontext() as context:
                        context.prec = max(96, precision + scale + 4)
                        if not number.is_finite() or abs(number) >= Decimal(10) ** (precision - scale) or number != number.quantize(Decimal(1).scaleb(-scale)):
                            raise ValueError(f'{file.name}:{line}: 정밀도·범위 오류 {column["name"]}')
                    row[column['name']] = number
                else:
                    length = int(re.search(r'\((\d+)\)', column['type'])[1])
                    if len(value) > length or (column['type'].startswith('CHAR(') and len(value) != length):
                        raise ValueError(f'{file.name}:{line}: 문자열 길이 오류 {column["name"]}')
                    row[column['name']] = value
            if row.get('crt_ym') != config['period']['creation_year_month']:
                raise ValueError('설정의 생성연월과 CSV 생성연월 불일치: ' + file.name)
            result.append(row)
    if not result:
        raise ValueError('빈 마트는 적재하지 않습니다: ' + file.name)
    keys = [tuple(row[key] for key in table['pk']) for row in result]
    if len(set(keys)) != len(keys):
        raise ValueError('마트 기본키 중복: ' + file.name)
    return result


def validate_schema(connection, tables):
    inspector = sa.inspect(connection)
    for table in tables:
        name = table['name']
        if not inspector.has_table(name):
            raise ValueError('결과 테이블이 없습니다. 제공한 create_marts_mariadb.sql을 먼저 실행해 주세요: ' + name)
        columns = inspector.get_columns(name)
        if [c['name'] for c in columns] != [c['name'] for c in table['columns']]:
            raise ValueError('DB 마트 컬럼·순서 불일치: ' + name)
        for actual, expected in zip(columns, table['columns'], strict=True):
            typ = actual['type']
            numeric = re.fullmatch(r'(NUMERIC|DECIMAL)\((\d+),(\d+)\)', expected['type'])
            if numeric:
                valid = isinstance(typ, sa.Numeric) and (typ.precision, typ.scale) == (int(numeric[2]), int(numeric[3]))
            else:
                length = int(re.search(r'\((\d+)\)', expected['type'])[1])
                family = sa.CHAR if expected['type'].startswith('CHAR(') else sa.VARCHAR
                valid = isinstance(typ, family) and typ.length == length
            if not valid or bool(actual['nullable']) != expected['nullable']:
                raise ValueError('DB 마트 자료형·NULL 정의 불일치: ' + name + '.' + expected['name'])
        if inspector.get_pk_constraint(name)['constrained_columns'] != table['pk']:
            raise ValueError('DB 마트 기본키 불일치: ' + name)
        if connection.dialect.name == 'mysql':
            engine = connection.execute(sa.text('SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=:name'), {'name': name}).scalar_one()
            if engine.upper() != 'INNODB':
                raise ValueError('트랜잭션을 위해 InnoDB가 필요합니다: ' + name)


def load_marts(config, engine):
    tables = table_schema(config)
    if len(tables) != 7:
        raise ValueError('인구소멸위험 마트 7종 계약을 확인해 주세요.')
    directory = Path(config['paths']['standardized_directory'])
    manifest = directory / 'population_mart_manifest.json'
    if manifest.is_file():
        value = json.loads(manifest.read_text(encoding='utf-8'))
        if value.get('status') != 'ready' or value.get('creation_year_month') != config['period']['creation_year_month']:
            raise ValueError('분석 마트 생성이 완료되지 않았거나 생성연월이 다릅니다.')
        for table in tables:
            expected = value.get('tables', {}).get(table['name'], {}).get('sha256')
            if hashlib.sha256((directory / (table['name'] + '.csv')).read_bytes()).hexdigest() != expected:
                raise ValueError('분석 완료 후 마트가 변경되었습니다: ' + table['name'])
    prepared = [(table, records(config, table)) for table in tables]
    report = []
    # No DDL/TRUNCATE: all seven period replacements commit or roll back together.
    with engine.begin() as connection:
        if connection.dialect.name not in ('mysql', 'sqlite'):
            raise ValueError('결과 적재 대상은 MariaDB이며 SQLite는 로컬 검증에만 지원합니다.')
        if connection.dialect.name == 'mysql':
            version = connection.execute(sa.text('SELECT VERSION()')).scalar_one()
            if 'MariaDB' not in version or not version.startswith('11.8.'):
                raise ValueError('MariaDB 11.8 결과 DB가 아닙니다.')
            connection.execute(sa.text("SET SESSION sql_mode='STRICT_ALL_TABLES,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION'"))
        validate_schema(connection, tables)
        quote = connection.dialect.identifier_preparer.quote
        for table, rows in prepared:
            name = quote(table['name'])
            period = config['period']['creation_year_month']
            before = connection.execute(sa.text(f'SELECT COUNT(*) FROM {name} WHERE {quote("crt_ym")}= :period'), {'period': period}).scalar_one()
            if config['load']['mode'] == 'replace_period':
                connection.execute(sa.text(f'DELETE FROM {name} WHERE {quote("crt_ym")}=:period'), {'period': period})
            columns = ', '.join(quote(c['name']) for c in table['columns'])
            values = ', '.join(':' + c['name'] for c in table['columns'])
            statement = sa.text(f'INSERT INTO {name} ({columns}) VALUES ({values})')
            for start in range(0, len(rows), config['load']['batch_size']):
                batch = rows[start:start + config['load']['batch_size']]
                if connection.dialect.name == 'sqlite':
                    batch = [{k: str(v) if isinstance(v, Decimal) else v for k, v in row.items()} for row in batch]
                result = connection.execute(statement, batch)
                result.close()
                if connection.dialect.name == 'mysql' and connection.exec_driver_sql('SHOW WARNINGS').fetchall():
                    raise ValueError('적재 경고 발생: ' + table['name'])
            count = connection.execute(sa.text(f'SELECT COUNT(*) FROM {name} WHERE {quote("crt_ym")}=:period'), {'period': period}).scalar_one()
            expected = len(rows) if config['load']['mode'] == 'replace_period' else before + len(rows)
            if count != expected:
                raise ValueError('적재 행 수 불일치: ' + table['name'])
            report.append({'table': table['name'], 'rows': count, 'creation_year_month': period})
    return report
