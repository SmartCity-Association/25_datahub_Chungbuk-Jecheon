"""Smoke-check the actual native modules and dependencies in the final image."""
from importlib import machinery, util
from pathlib import Path
import sys

import duckdb
import geopandas
import pyarrow
import shap
import esda
import libpysal

from module import pipeline, private_etl


def main():
    root = pipeline.PUBLIC
    assert not (root / 'module/analysis').exists()
    assert not (root / 'module/private_etl.py').exists()
    assert any(private_etl.__file__.endswith(suffix) for suffix in machinery.EXTENSION_SUFFIXES)
    stages = {'living_population_preprocessing'}
    for before, after in pipeline.STAGES.values():
        stages.update((*before, after))
    for stage in sorted(stages - {'living_population'}):
        path = pipeline.core_path(stage)
        spec = util.spec_from_file_location(stage, path)
        assert isinstance(spec.loader, machinery.ExtensionFileLoader)
        core = util.module_from_spec(spec)
        sys.modules[stage] = core
        spec.loader.exec_module(core)
        assert callable(getattr(core, 'run', None)) or stage == 'living_population_preprocessing'
        if stage == 'commercial_analysis':
            assert callable(getattr(core, '_tscore_from_reference', None)), 'Replace the old commercial analysis core'
    # Import-only checks cannot catch a worker that still imports removed sources.
    from unittest.mock import patch
    from module import elderly_welfare, resources
    assert callable(pipeline.load_core('settlement_fill').fill_infra_summary)
    with patch.object(resources, 'configure_worker'), patch.object(elderly_welfare, 'preprocess') as prepare:
        cfg = {'model': 'elderly_welfare'}
        pipeline.worker(cfg, 'elderly_welfare_preprocessing', False)
        prepare.assert_called_once_with(cfg)
    probe = RuntimeError('Stop after loading the welfare analysis core')
    with patch.object(resources, 'configure_worker'), \
            patch.object(elderly_welfare, 'check_cache', side_effect=probe), \
            patch.object(pipeline, 'load_core', wraps=pipeline.load_core) as load:
        try:
            pipeline.worker(cfg, 'elderly_welfare_analysis', False)
        except RuntimeError as error:
            assert error is probe
        else:
            raise AssertionError('Welfare analysis did not reach its input check')
        load.assert_called_once_with('elderly_welfare_analysis', False)
    assert not any(Path('/app/data').iterdir())
    print('Native cores and runtime dependencies OK')


if __name__ == '__main__':
    main()
