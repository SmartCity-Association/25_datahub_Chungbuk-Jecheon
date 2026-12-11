"""Verify that analysis and database completion advance independently."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


PACKAGE = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(PACKAGE / 'operations'), *sys.path]):
    import operate


class LatestResultsTest(unittest.TestCase):
    model = 'commercial'

    def setUp(self):
        self.state = Path(self.enterContext(TemporaryDirectory()))
        for name, value in {
            'STATE': self.state, 'report': lambda **fields: None, 'api_paths': lambda: None,
            'model_settings': self.settings, 'receive': lambda *args: 'fixture-version',
            'check_database': lambda *args, **kwargs: 0,
        }.items():
            self.enterContext(patch.object(operate, name, value))
        self.cfg = {
            'receive': {'mode': 'datahub'}, 'enrichment_api': {'enabled': False},
            'jobs': {self.model: {}},
            'database': {'enabled': True, 'development_baseline_applied': True, 'password': 'fixture'},
        }

    @staticmethod
    def settings(model, run, *args, **kwargs):
        path = run / 'model.json'
        operate.write_json(path, {'model': model})
        return path

    def execute(self, *, csv_only=False, analysis_fails=False, db_fails=False):
        expected_database = operate.latest_results()[1]

        def child(command, **kwargs):
            if Path(command[2]).name == 'run_analysis.py':
                if analysis_fails:
                    raise subprocess.CalledProcessError(1, command)
                run = Path(command[command.index('--settings') + 1]).parent
                operate.write_json(run / 'results/llm/llm_manifest.json', {'status': 'ready'})
            else:
                self.assertFalse(csv_only)
                self.assertEqual(command[3], 'load')
                latest_analysis, latest_database = operate.latest_results()
                self.assertEqual(latest_database, expected_database)
                run = Path(command[command.index('--settings') + 1]).parent
                self.assertEqual(latest_analysis[self.model]['run'], run.name)
                self.assertEqual(operate.read_json(run / 'status.json')['stage'], 'database')
                if db_fails:
                    raise subprocess.CalledProcessError(1, command)

        with patch.object(operate.subprocess, 'run', side_effect=child):
            return operate.execute(self.cfg, self.model, csv_only=csv_only)

    def test_success_then_csv_only_or_failed_load_keeps_last_database_commit(self):
        self.assertEqual(self.execute(), 'complete')
        analysis, first_db = operate.latest_results()
        first_run = first_db[self.model]['run']
        self.assertEqual(analysis[self.model]['run'], first_run)
        self.assertTrue(first_db[self.model]['database_loaded'])

        self.assertEqual(self.execute(csv_only=True), 'complete')
        analysis, database = operate.latest_results()
        csv_run = analysis[self.model]['run']
        self.assertNotEqual(csv_run, first_run)
        self.assertEqual(database, first_db)
        self.assertFalse(operate.read_json(Path(analysis[self.model]['directory']) / 'status.json')['database_loaded'])

        self.assertEqual(self.execute(db_fails=True), 'failed')
        analysis, database = operate.latest_results()
        self.assertNotEqual(analysis[self.model]['run'], csv_run)
        self.assertEqual(database, first_db)
        state = operate.read_json(Path(analysis[self.model]['directory']) / 'status.json')
        self.assertEqual((state['status'], state['stage'], state['database_loaded']), ('failed', 'database', False))

        self.assertEqual(self.execute(analysis_fails=True), 'failed')
        self.assertEqual(operate.latest_results(), (analysis, first_db))

        self.assertEqual(self.execute(), 'complete')
        analysis, database = operate.latest_results()
        self.assertEqual(analysis[self.model]['run'], database[self.model]['run'])
        self.assertNotEqual(database[self.model]['run'], first_run)

    def test_failed_first_load_is_not_a_database_success(self):
        self.assertEqual(self.execute(db_fails=True), 'failed')
        analysis, database = operate.latest_results()
        self.assertEqual(analysis[self.model]['status'], 'complete')
        self.assertEqual(database, {})
        self.assertFalse((self.state / 'latest_database').exists())

    def test_legacy_records_only_imply_database_success_when_loaded(self):
        prior = {'run': 'legacy-db', 'status': 'complete', 'database_loaded': True}
        csv = {'run': 'legacy-csv', 'status': 'complete', 'database_loaded': False}
        operate.write_json(self.state / 'latest/commercial.json', prior)
        operate.write_json(self.state / 'latest/settlement.json', csv)
        self.assertEqual(self.execute(csv_only=True), 'complete')
        analysis, database = operate.latest_results()
        self.assertNotEqual(analysis['commercial']['run'], prior['run'])
        self.assertEqual(analysis['settlement'], csv)
        self.assertEqual(database, {'commercial': prior})
