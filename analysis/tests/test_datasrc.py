"""Scoped test against a fresh private PostgreSQL fixture; no production credentials."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import psycopg2

from module import datasrc, hub_sources, input_store


HOST = os.environ.get('CB_DATASRC_TEST_HOST')
DB = 'cb_datasrc_test'
READER = 'cb_datasrc_reader_test'
PASSWORD = 'datasrc_test_reader'
MODEL = 'population_risk'
TABLE = 'tn_adstr_age_popltn_stat'
AUX = 'cb_fixture_aux'
PACKAGE = Path(__file__).resolve().parents[1]


def operations_module():
    with patch.object(sys, 'path', [str(PACKAGE / 'operations'), *sys.path]):
        import operate
    return operate


class MappingTest(unittest.TestCase):
    def test_rejects_password_and_invalid_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'mapping.json'
            db = {'host': 'postgres.example.invalid', 'database': DB, 'user': READER}
            mapped = {TABLE: {'relation': 'resident', 'columns': {'id': 'source_id'}, 'order_by': ['id']}}
            hub_sources.atomic_json(config, {'connection': db | {'password': 'fixture_only'}, 'datasets': mapped})
            with self.assertRaisesRegex(ValueError, 'passwords are not allowed'):
                datasrc.Source(config)
            mapped[TABLE]['order_by'] = ['unmapped']
            hub_sources.atomic_json(config, {'connection': db, 'datasets': mapped})
            with self.assertRaisesRegex(ValueError, 'order_by'):
                datasrc.Source(config)

    def test_separate_datamart_settings_keep_write_gate_and_drop_inline_endpoint(self):
        operate = operations_module()
        config = json.loads((PACKAGE / 'operations/operations.example.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            settings, connection = root / 'operations.json', root / 'settings' / 'datamart.local.json'
            config['database'].update(connection_file='settings/datamart.local.json', port=5433, ca_file='old-ca.crt')
            hub_sources.atomic_json(settings, config)
            target = {'host': 'demo-db.example.invalid', 'database': 'another_db', 'user': 'writer',
                      'schema': 'demo_mart', 'sslmode': 'verify-full', 'ca_file': 'ca.crt'}
            hub_sources.atomic_json(connection, target)
            db = operate.configuration(settings)['database']
            self.assertFalse(db['enabled'])
            self.assertFalse(db['development_baseline_applied'])
            self.assertEqual(db['schema'], 'demo_mart')
            self.assertEqual(db['port'], 5432)
            self.assertEqual(db['ca_file'], str(connection.parent / 'ca.crt'))
            self.assertIn('another_db', operate.db_options(db))
            for invalid in ({'enabled': True}, {'password': 'fixture_only'}, {'port': 0}):
                hub_sources.atomic_json(connection, target | invalid)
                with self.assertRaises(ValueError):
                    operate.configuration(settings)


@unittest.skipUnless(HOST, 'Set CB_DATASRC_TEST_HOST to the isolated test DB only')
class IntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.admin = psycopg2.connect(host=HOST, dbname=DB, user='postgres',
                                     password=os.environ['CB_DATASRC_TEST_ADMIN_PASSWORD'])
        cls.addClassCleanup(cls.admin.close)
        cls.admin.autocommit = True
        with cls.admin.cursor() as cur:
            cur.execute("""
                CREATE SCHEMA datasrc;
                CREATE SCHEMA datamart;
                CREATE TABLE datasrc.resident (code text, pop bigint, label text, month text);
                INSERT INTO datasrc.resident VALUES
                    ('0000000002', 20, NULL, '202512'), ('0000000001', 10, 'sample, row', '202512'),
                    ('0000000003', 30, 'outside period', '202511');
                CREATE TABLE datasrc.aux (code text PRIMARY KEY);
                INSERT INTO datasrc.aux VALUES ('z');
                CREATE TABLE datamart.resident (code text);
                INSERT INTO datamart.resident VALUES ('ignored');
                CREATE SCHEMA demo_source;
                CREATE VIEW demo_source.resident AS SELECT * FROM datasrc.resident WHERE pop = 20;
                CREATE ROLE cb_datasrc_reader_test LOGIN PASSWORD 'datasrc_test_reader';
                GRANT USAGE ON SCHEMA datasrc TO cb_datasrc_reader_test;
                GRANT SELECT ON ALL TABLES IN SCHEMA datasrc TO cb_datasrc_reader_test;
                GRANT USAGE ON SCHEMA demo_source TO cb_datasrc_reader_test;
                GRANT SELECT ON demo_source.resident TO cb_datasrc_reader_test;
                CREATE ROLE cb_datamart_writer_test LOGIN PASSWORD 'datasrc_test_writer';
            """)

    def test_read_only_snapshots_and_failure(self):
        import duckdb

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {datasrc.PASSWORD_ENV: PASSWORD}):
            root = Path(directory)
            cfg = {'model': MODEL, 'period': {'year': 2025}, '_settings_file': str(root / 'model.json'),
                   'input': {'mode': 'datahub', 'catalog': 'catalog.json', 'cache_directory': 'prepared',
                             'data_directory': 'data', 'datasrc': 'datasrc.json'}}
            catalog = {'datasets': [
                {'table': TABLE, 'models': [MODEL], 'stage': 'preprocessed',
                 'required_columns': ['adstr_dong_cd', 'popltn_cnt', 'emd_nm']},
                {'table': AUX, 'models': [MODEL], 'stage': 'preprocessed', 'required_columns': ['code']},
            ]}
            hub_sources.atomic_json(root / 'catalog.json', catalog)
            config = {'connection': {'host': HOST, 'database': DB, 'user': READER, 'sslmode': 'disable'},
                      'datasets': {
                          TABLE: {'relation': 'resident', 'columns': {'adstr_dong_cd': 'code',
                                                                     'popltn_cnt': 'pop', 'emd_nm': 'label'},
                                  'order_by': ['adstr_dong_cd'], 'equals': {'month': '202512'}},
                          AUX: {'relation': 'aux', 'columns': {'code': 'code'}, 'order_by': ['code']},
                      }}
            path = root / 'datasrc.json'
            hub_sources.atomic_json(path, config)
            source = datasrc.Source(path)
            with source.session() as cur:
                cur.execute("SELECT current_setting('transaction_read_only'), current_setting('transaction_isolation')")
                self.assertEqual(cur.fetchone(), ('on', 'repeatable read'))
                with self.admin.cursor() as writer:
                    writer.execute("INSERT INTO datasrc.aux VALUES ('after_snapshot')")
                names, _ = source.export(cur, AUX, root, allow_empty=False)
                self.assertNotIn('after_snapshot', names[0].read_text(encoding='utf-8'))
            self.assertTrue(all(x['has_rows'] for x in input_store.check_datasrc(cfg)['checked']))
            first = input_store.receive(cfg)
            second = input_store.receive(cfg)
            self.assertEqual(first['version'], second['version'])
            received = input_store.load(cfg, second['version'])
            prepared = hub_sources.prepare(cfg, received=received)
            self.assertTrue(prepared['version'])
            table = hub_sources.manifest(cfg)['datasets'][TABLE]['files'][0]['path']
            with duckdb.connect() as db:
                rows = db.read_parquet(table).project('adstr_dong_cd, popltn_cnt, emd_nm').order('adstr_dong_cd').fetchall()
            self.assertEqual(rows, [('0000000001', 10, 'sample, row'), ('0000000002', 20, None)])

            operate = operations_module()
            operations = json.loads((PACKAGE / 'operations/operations.example.json').read_text(encoding='utf-8'))
            operations['receive'].update(mode='datahub', datasrc=str(path))
            operations['database']['connection_file'] = 'datamart.local.json'
            ops_path = root / 'operations.json'
            hub_sources.atomic_json(ops_path, operations)
            hub_sources.atomic_json(root / 'datamart.local.json', {
                'host': HOST, 'database': DB, 'user': 'cb_datamart_writer_test', 'sslmode': 'disable'})
            with patch.object(operate, 'APP', PACKAGE), patch.object(operate, 'STATE', root / 'state'), \
                    patch.object(operate, 'secrets', return_value={'MART_DB_PASSWORD': 'datasrc_test_writer'}):
                ops = operate.configuration(ops_path)
                self.assertEqual(operate.check_datasrc(ops, MODEL), 0)
                self.assertEqual(operate.check_database(ops, None), 0)

            config['connection']['schema'] = 'demo_source'
            hub_sources.atomic_json(path, config)
            check = input_store.check_datasrc(cfg, datasets=[TABLE])
            self.assertEqual(check['schema'], 'demo_source')
            different = datasrc.Source(path)
            with different.session() as cur:
                demo_files, _ = different.export(cur, TABLE, root, allow_empty=False)
            self.assertNotIn('0000000001', demo_files[0].read_text(encoding='utf-8'))
            config['connection'].pop('schema')
            hub_sources.atomic_json(path, config)

            with self.admin.cursor() as writer:
                writer.execute("UPDATE datasrc.resident SET pop=11 WHERE code='0000000001'")
                writer.execute("REVOKE SELECT ON datasrc.aux FROM cb_datasrc_reader_test")
            with self.assertRaisesRegex(ValueError, '42501'):
                input_store.receive(cfg)
            self.assertEqual(second['version'], input_store.load(cfg)['version'])
            with self.admin.cursor() as writer:
                writer.execute("GRANT SELECT ON datasrc.aux TO cb_datasrc_reader_test")
            self.assertNotEqual(second['version'], input_store.receive(cfg)['version'])
            config['datasets'][TABLE]['equals']['month'] = '000000'
            hub_sources.atomic_json(path, config)
            with self.assertRaisesRegex(ValueError, 'no rows'):
                input_store.receive(cfg)


if __name__ == '__main__':
    unittest.main()
