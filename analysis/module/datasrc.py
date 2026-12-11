"""Read-only PostgreSQL source for demo input snapshots."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re

from psycopg2 import Error, connect, sql


DEFAULT_SCHEMA = 'datasrc'
PASSWORD_ENV = 'DATASRC_DB_PASSWORD'
DATASET = re.compile(r'[A-Za-z_][A-Za-z_0-9]*\Z')


def identifier(value):
    if (not isinstance(value, str) or not value or len(value.encode('utf-8')) > 63
            or any(ord(ch) < 32 for ch in value)):
        raise ValueError('Invalid datasrc relation, column or alias')
    return sql.Identifier(value)


class Source:
    def __init__(self, path):
        path = Path(path)
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(value, dict) or set(value) != {'connection', 'datasets'}:
            raise ValueError('datasrc configuration requires connection and datasets')
        db = value['connection']
        allowed = {'host', 'port', 'database', 'user', 'schema', 'sslmode', 'ca_file'}
        if not isinstance(db, dict) or db.keys() - allowed:
            raise ValueError('Unsupported datasrc connection setting; passwords are not allowed in JSON')
        for key in ('host', 'database', 'user'):
            if not isinstance(db.get(key), str) or not db[key].strip():
                raise ValueError('Missing datasrc connection setting: ' + key)
        port, sslmode = db.get('port', 5432), db.get('sslmode', 'require')
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('Invalid datasrc PostgreSQL port')
        if sslmode not in ('disable', 'require', 'verify-ca', 'verify-full'):
            raise ValueError('Invalid datasrc SSL mode')
        self.schema = db.get('schema', DEFAULT_SCHEMA)
        identifier(self.schema)
        self.db = dict(host=db['host'], port=port, dbname=db['database'], user=db['user'], sslmode=sslmode)
        ca_file = db.get('ca_file')
        if ca_file is not None:
            if not isinstance(ca_file, str) or not ca_file.strip():
                raise ValueError('Invalid datasrc CA file path')
            self.db['sslrootcert'] = str((path.parent / ca_file).resolve())
        self.datasets = value['datasets']
        if not isinstance(self.datasets, dict) or not self.datasets:
            raise ValueError('No datasrc dataset mappings configured')
        for key, spec in self.datasets.items():
            if not DATASET.fullmatch(key) or not isinstance(spec, dict) or spec.keys() - {
                    'relation', 'columns', 'order_by', 'equals'}:
                raise ValueError('Invalid datasrc dataset mapping: ' + key)
            identifier(spec.get('relation'))
            columns, order, equals = spec.get('columns'), spec.get('order_by'), spec.get('equals', {})
            if not isinstance(columns, dict) or not columns:
                raise ValueError('Explicit datasrc columns are required: ' + key)
            for alias, column in columns.items():
                identifier(alias)
                identifier(column)
            if (not isinstance(order, list) or not order or any(not isinstance(k, str) or k not in columns for k in order)
                    or len(order) != len(set(order))):
                raise ValueError('datasrc order_by must name distinct projected aliases: ' + key)
            if not isinstance(equals, dict):
                raise ValueError('datasrc equals must be an object: ' + key)
            for column, filter_value in equals.items():
                identifier(column)
                if type(filter_value) not in (str, int, bool):
                    raise ValueError('datasrc equality filters must use strings, integers or booleans: ' + key)

    def definition(self, key):
        spec = self.datasets[key]
        return {'database': self.db, 'schema': self.schema, 'projection': spec, 'columns': list(spec['columns'])}

    @contextmanager
    def session(self):
        try:
            conn = connect(**self.db, password=os.environ.get(PASSWORD_ENV), connect_timeout=8,
                           application_name='cb_analysis_datasrc',
                           options='-c search_path=pg_catalog -c statement_timeout=300000')
        except Error as error:
            raise ValueError('datasrc connection failed; check host, TLS and read-only credentials'
                             + (f' ({error.pgcode})' if error.pgcode else '')) from None
        try:
            conn.set_session(readonly=True, isolation_level='REPEATABLE READ')
            with conn.cursor() as cursor:
                yield cursor
        finally:
            conn.close()

    def query(self, key, *, ordered=False):
        spec = self.datasets[key]
        projection = spec['columns']
        columns = sql.SQL(', ').join(sql.SQL('{} AS {}').format(identifier(column), identifier(alias))
                                     for alias, column in projection.items())
        query = sql.SQL('SELECT {} FROM {}.{}').format(columns, identifier(self.schema), identifier(spec['relation']))
        predicates = spec.get('equals', {})
        if predicates:
            query += sql.SQL(' WHERE ') + sql.SQL(' AND ').join(
                sql.SQL('{} = {}').format(identifier(column), sql.Literal(value))
                for column, value in sorted(predicates.items()))
        if ordered:
            positions = list(projection)
            query += sql.SQL(' ORDER BY ') + sql.SQL(', ').join(
                sql.Literal(positions.index(col) + 1) for col in spec['order_by'])
        return query

    def failure(self, key, error):
        relation = self.datasets[key]['relation']
        return ValueError(f'datasrc read failed: {key} ({self.schema}.{relation}, {error.pgcode or "unknown SQLSTATE"})')

    def check(self, cursor, key):
        try:
            cursor.execute(self.query(key) + sql.SQL(' LIMIT 1'))
            return {'dataset': key, 'relation': self.datasets[key]['relation'],
                    'columns': [column.name for column in cursor.description], 'has_rows': cursor.fetchone() is not None}
        except Error as error:
            raise self.failure(key, error) from None

    def export(self, cursor, key, directory, *, allow_empty):
        target = directory / (key + '.csv')
        try:
            if not allow_empty and not self.check(cursor, key)['has_rows']:
                raise ValueError('Required datasrc dataset contains no rows: ' + key)
            statement = sql.SQL(
                r"COPY ({}) TO STDOUT WITH (FORMAT CSV, HEADER true, NULL E'\\N', FORCE_QUOTE *, ENCODING 'UTF8')"
            ).format(self.query(key, ordered=True))
            with target.open('wb') as stream:
                cursor.copy_expert(statement.as_string(cursor), stream)
        except Error as error:
            raise self.failure(key, error) from None
        return [target], {'source_kind': DEFAULT_SCHEMA}
