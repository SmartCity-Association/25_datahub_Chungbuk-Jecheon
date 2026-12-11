"""Test demo-only table creation and rollback in an isolated PostgreSQL DB."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import sqlalchemy as sa

from module import hub_sources


PACKAGE = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(PACKAGE / 'operations'), *sys.path]):
    import operate
    import result_db

HOST = os.environ.get('CB_DATASRC_TEST_HOST')
DATABASE = 'cb_datasrc_test'
WRITER = 'cb_demo_autocreate_test'


def entry(name):
    return {'name': name, 'pk': ['crt_ym', 'dong'], 'period_column': 'crt_ym', 'comment': 'Demo result',
            'columns': [
                {'name': 'crt_ym', 'type': 'CHAR(6)', 'nullable': False},
                {'name': 'dong', 'type': 'VARCHAR(10)', 'nullable': False},
                {'name': 'cnt', 'type': 'INTEGER', 'nullable': False, 'comment': 'Result count'},
            ]}


class OperationsOptionsTest(unittest.TestCase):
    def test_creation_is_opt_in_and_requires_postgresql_schema(self):
        with TemporaryDirectory() as work:
            path = Path(work) / 'operations.json'
            settings = json.loads((PACKAGE / 'operations/operations.example.json').read_text('utf-8'))
            hub_sources.atomic_json(path, settings)
            db = operate.configuration(path)['database']
            self.assertNotIn('--create-missing-tables', operate.db_command('commercial', path, path.parent, db))
            settings['database'].update(create_missing_tables=True, schema='datamart')
            hub_sources.atomic_json(path, settings)
            db = operate.configuration(path)['database']
            self.assertFalse(db['enabled'])
            self.assertIn('--create-missing-tables', operate.db_command('commercial', path, path.parent, db))
            settings['database']['backend'] = 'mariadb'
            hub_sources.atomic_json(path, settings)
            with self.assertRaisesRegex(ValueError, 'requires PostgreSQL'):
                operate.configuration(path)


@unittest.skipUnless(HOST, 'Use an isolated, disposable PostgreSQL instance only')
class DatamartIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def engine(user, password):
            return sa.create_engine(sa.URL.create('postgresql+psycopg2', username=user, password=password,
                                                 host=HOST, database=DATABASE), hide_parameters=True)
        cls.admin = engine('postgres', os.environ['CB_DATASRC_TEST_ADMIN_PASSWORD'])
        cls.addClassCleanup(cls.admin.dispose)
        with cls.admin.begin() as conn:
            conn.exec_driver_sql("CREATE ROLE cb_demo_autocreate_test LOGIN PASSWORD 'demo_fixture_only'")
        cls.writer = engine(WRITER, 'demo_fixture_only')
        cls.addClassCleanup(cls.writer.dispose)

    def setUp(self):
        self.schema = self._testMethodName.removeprefix('test_')
        with self.admin.begin() as conn:
            conn.execute(sa.schema.CreateSchema(self.schema))
            conn.exec_driver_sql(f'GRANT USAGE, CREATE ON SCHEMA {self.schema} TO {WRITER}')
        self.plan = {'base_tables': [entry('base_points')], 'tables': [entry('llm_points')]}
        self.tables = result_db.tables(self.plan, result_db.PG, self.schema)
        self.rows = [{'crt_ym': '202512', 'dong': '001', 'cnt': 42}]
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        work = Path(temp.name)
        self.args = SimpleNamespace(backend=result_db.PG, database=DATABASE, schema=self.schema, check_write=True,
                                    connect_only=False, create_missing_tables=True, automatic=True,
                                    settings=work / 'model.json', results=work / 'results')
        self.config = {'model': 'commercial', 'load': {'mode': 'replace_period', 'batch_size': 10}}
        hub_sources.atomic_json(self.args.settings, self.config)
        hub_sources.atomic_json(work / 'status.json', {'status': 'running', 'stage': 'database',
                                                       'model': 'commercial', 'received_version': 'fixture'})
        hub_sources.atomic_json(work / 'results_ready.json', {'model': 'commercial', 'received_version': 'fixture',
                                         'settings_sha256': hub_sources.digest(self.args.settings)})

    def load(self, llm_rows=None):
        llm = SimpleNamespace(digest=hub_sources.digest,
                              source_records=lambda *_: ({'base_points': self.rows}, None),
                              prepared_snapshot=lambda _: [({'name': 'llm_points'},
                                                            self.rows if llm_rows is None else llm_rows)])
        return result_db.load(self.writer, self.args, self.tables, self.config, llm, self.plan)

    def test_empty_schema(self):
        report, ok = result_db.check(self.writer, self.args, self.tables)
        self.assertTrue(ok)
        self.assertTrue(all(row['would_create'] for row in report['tables']))
        self.assertEqual(sa.inspect(self.admin).get_table_names(schema=self.schema), [])
        self.assertEqual(self.load()['created_tables'], ['base_points', 'llm_points'])
        table = self.tables[0]
        with self.writer.begin() as conn:
            conn.execute(table.insert(), {'crt_ym': '202511', 'dong': '001', 'cnt': 7})
            self.assertEqual(sa.inspect(conn).get_table_comment(table.name, schema=self.schema)['text'],
                             'Demo result')
            self.assertEqual(sa.inspect(conn).get_pk_constraint(table.name, schema=self.schema)['constrained_columns'],
                             ['crt_ym', 'dong'])
        with self.admin.begin() as conn:
            conn.exec_driver_sql(f'REVOKE CREATE ON SCHEMA {self.schema} FROM {WRITER}')
        self.rows[0]['cnt'] = 43
        self.assertEqual(self.load()['created_tables'], [])
        with self.writer.connect() as conn:
            rows = conn.execute(sa.select(table.c.cnt).order_by(table.c.crt_ym)).scalars().all()
        self.assertEqual(rows, [7, 43])

    def test_transaction_rollback(self):
        base = self.tables[0]
        with self.writer.begin() as conn:
            base.create(conn)
            conn.execute(base.insert(), self.rows)
        self.rows = [{'crt_ym': '202512', 'dong': '001', 'cnt': 99}]
        with self.assertRaises(sa.exc.IntegrityError):
            self.load(self.rows + self.rows)
        with self.writer.connect() as conn:
            self.assertEqual(conn.execute(sa.select(base.c.cnt)).scalar_one(), 42)
        self.assertFalse(sa.inspect(self.admin).has_table('llm_points', schema=self.schema))

    def test_view_or_wrong_contract(self):
        with self.writer.begin() as conn:
            conn.exec_driver_sql(f'CREATE VIEW {self.schema}.llm_points AS SELECT 1 AS cnt')
        with self.assertRaisesRegex(ValueError, 'not a result table'):
            self.load()
        self.assertFalse(sa.inspect(self.admin).has_table('base_points', schema=self.schema))
        with self.writer.begin() as conn:
            conn.exec_driver_sql(f'DROP VIEW {self.schema}.llm_points')
            conn.exec_driver_sql(f'CREATE TABLE {self.schema}.llm_points (cnt text)')
        with self.assertRaisesRegex(ValueError, 'Destination schema differs'):
            self.load()
        self.assertFalse(sa.inspect(self.admin).has_table('base_points', schema=self.schema))

    def test_requires_create_and_existing_schema(self):
        with self.admin.begin() as conn:
            conn.exec_driver_sql(f'REVOKE CREATE ON SCHEMA {self.schema} FROM {WRITER}')
        with self.assertRaisesRegex(ValueError, 'Missing CREATE'):
            result_db.check(self.writer, self.args, self.tables)
        with self.assertRaisesRegex(ValueError, 'Missing CREATE'):
            self.load()
        self.args.schema = 'absent_demo_schema'
        with self.assertRaisesRegex(ValueError, 'must already exist'):
            self.load()
        self.assertFalse(sa.inspect(self.admin).has_schema(self.args.schema))


if __name__ == '__main__':
    unittest.main()
