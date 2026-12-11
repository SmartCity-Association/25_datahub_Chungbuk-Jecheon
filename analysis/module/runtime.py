"""Public configuration, I/O, and stage execution. No private formula storage."""

from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sys
from types import FunctionType

PUBLIC_ROOT = Path(__file__).resolve().parents[1]
_STATE = ContextVar('analysis_execution')


@contextmanager
def execution(model, stage, settings, argv=()):
    root = Path(settings.get('work_root', PUBLIC_ROOT/'data/work')).resolve()
    workspace = root/model
    workspace.mkdir(parents=True, exist_ok=True)
    previous_directory, previous_argv = Path.cwd(), sys.argv
    token = _STATE.set(dict(model=model, stage=stage, settings=settings, workspace=workspace))
    try:
        os.chdir(workspace)
        sys.argv = [stage]+list(argv)
        yield
    finally:
        os.chdir(previous_directory)
        sys.argv = previous_argv
        _STATE.reset(token)


def state():
    try:
        return _STATE.get()
    except LookupError as exc:
        raise RuntimeError('Run through run_analysis.py or an explicit execution context') from exc


def setting(stage, name, fallback, path_type=None):
    ctx = state()
    values = ctx['settings'].get('stage_settings', {}).get(stage, {})
    if name in values and values[name] not in (None, ''):
        value = values[name]
    else:
        base = ctx['workspace']
        defaults = {
            'BASE': base, 'BASE_DIR': base, 'DASHBOARD_CODE_DIR': base,
        }
        if name not in defaults:
            return fallback()
        value = defaults[name]
    if path_type:
        return Path(value) if path_type=='Path' else str(value)
    if not isinstance(value, (str, Path)):
        return value
    try:
        original = fallback()
    except RuntimeError:
        original = None
    if isinstance(original, Path):
        return Path(value)
    if name not in ('BASE','BASE_DIR','DASHBOARD_CODE_DIR','CACHE_DIR','PREPROC_DIR','PREPROCESS_DIR',
                    'MART_DIR','DEV_MART_DIR','RESULT_DIR','OUTPUT_DIR'):
        if original is not None and not isinstance(original,str):
            return type(original)(value)
        return value
    return str(value)


def input_path(key):
    value = state()['settings'].get('path_bindings', {}).get(key)
    if not value:
        raise RuntimeError('Configure the source path: path_bindings.'+key)
    return str(Path(value).expanduser().resolve())


def database_url():
    from . import hub_sources
    cfg = state()['settings'].get('pipeline', state()['settings'].get('population_risk', {}))
    if hub_sources.enabled(cfg):
        return 'datahub://local-snapshot'
    try:
        key = state()['settings'].get('pipeline', {}).get('database', {}).get('source_url_env', 'ANALYSIS_DB_URL')
    except RuntimeError:
        key = 'ANALYSIS_DB_URL'
    value = os.environ.get(key)
    if not value:
        raise RuntimeError('Set ' + key + '. Original credentials are not embedded.')
    return value


def db_setting(name):
    if database_url().startswith('datahub:'):
        return dict(host='datahub', port=0, user='', password='', database='snapshot')[name]
    from sqlalchemy.engine import make_url
    url = make_url(database_url())
    values = dict(host=url.host or '', port=url.port or 5432, user=url.username or '',
                  password=url.password or '', database=url.database or '')
    return values[name]


def create_engine(*args, **kwargs):
    from . import hub_sources
    cfg = state()['settings'].get('pipeline', state()['settings'].get('population_risk', {}))
    if hub_sources.enabled(cfg):
        return hub_sources.SourceEngine(cfg)
    import sqlalchemy
    return sqlalchemy.create_engine(database_url(), *args[1:], **kwargs)


def run_public(module, name, namespace):
    template = getattr(module, name)
    if template.__closure__:
        raise RuntimeError('A public stage unexpectedly captures local variables')
    # Preserve the shared module state used by the original sequential scripts.
    return FunctionType(template.__code__, namespace, name, template.__defaults__)()


def preserve_name(value, name):
    value.__qualname__ = name
    return value


def district_codes(series, patches, *, ten_digits=False):
    from .code_strings import district_codes as normalize
    from .resources import settings
    return normalize(series, patches, ten_digits=ten_digits, chunk_size=settings()['code_chunk_rows'])


def map_strings(series, operation):
    from .code_strings import map_strings as transform
    from .resources import settings
    return transform(series, operation, settings()['code_chunk_rows'])


def map_values(series, operation):
    from .code_strings import map_values as transform
    from .resources import settings
    return transform(series, operation, settings()['code_chunk_rows'])


def parquet_columns(path):
    import pyarrow.parquet as pq
    columns = pq.ParquetFile(path).schema_arrow.names
    try:
        cfg = state()['settings'].get('pipeline', {})
    except RuntimeError:
        cfg = {}
    living = cfg.get('paths', {}).get('living_directory')
    if living and Path(path).parent.resolve() == Path(living).resolve():
        from .model_io import LIVING_COLUMNS
        columns = [LIVING_COLUMNS.get(name, name) for name in columns]
    return columns


def read_frame(method, *args, **kwargs):
    import pandas
    if method == 'read_parquet' and kwargs.get('engine') == 'fastparquet':
        kwargs['engine'] = 'pyarrow'
    from .hub_sources import SourceEngine
    connection = args[1] if len(args) > 1 else kwargs.get('con')
    if method in ('read_sql', 'read_sql_query') and isinstance(connection, SourceEngine):
        from . import model_io
        kwargs.pop('con', None)
        kwargs.setdefault('params', model_io.params())
        return connection.read(args[0], **kwargs)
    if 'pipeline' in state()['settings']:
        from . import model_io
        cfg = model_io.config()
        if (method == 'read_parquet' and args and state()['stage'] == 'settlement_public_data'
                and isinstance(args[0], (str, Path))
                and cfg.get('paths', {}).get('cache_directory')
                and Path(args[0]).parent.resolve() == (Path(cfg['paths']['cache_directory']) / 'card').resolve()):
            from .parquet_input import settlement_monthly_totals
            rules = cfg.get('processing', {}).get('parquet_columns', {}).get(state()['stage'], {})
            projected = kwargs.copy()
            matching = [columns for pattern, columns in rules.items() if Path(args[0]).match(pattern)]
            if 'columns' not in projected and len(matching) == 1:
                projected['columns'] = matching[0]
            if set(projected.get('columns', [])) == {'crtr_ym', 'mois_dong_cd', 'utztn_amt'}:
                totals = settlement_monthly_totals(args[0], cfg, projected)
                if totals is not NotImplemented:
                    return totals
        if (method == 'read_parquet' and args and state()['stage'] == 'commercial_analysis'
                and isinstance(args[0], (str, Path))
                and Path(args[0]).parent.resolve() == (Path(cfg['paths']['cache_directory']) / 'card').resolve()):
            from .parquet_input import compact_strings
            compact = compact_strings(args[0], kwargs)
            if compact is not NotImplemented:
                return compact
        if (method == 'read_parquet' and args and state()['stage'] == 'commercial_analysis'
                and isinstance(args[0], (str, Path))
                and Path(args[0]).parent.resolve() == (Path(cfg['paths']['cache_directory']) / 'mvmn').resolve()):
            from . import movement_input
            prepared = movement_input.read(args[0], cfg, kwargs)
            if prepared is not NotImplemented:
                return prepared
            compact = movement_input.read_compact_strings(args[0], kwargs)
            if compact is not NotImplemented:
                return compact
        if method == 'read_parquet' and args and isinstance(args[0], (str, Path)) and 'columns' not in kwargs:
            rules = cfg.get('processing', {}).get('parquet_columns', {}).get(state()['stage'], {})
            matches = [columns for pattern, columns in rules.items() if Path(args[0]).match(pattern)]
            if len(matches) > 1:
                raise ValueError('Parquet 컬럼 조회 규칙이 중복됩니다: ' + str(args[0]))
            if matches:
                kwargs['columns'] = matches[0]
        if method in ('read_sql', 'read_sql_query'):
            import sqlalchemy as sa
            args = (sa.text(args[0]) if isinstance(args[0], str) else args[0], *args[1:])
            kwargs.setdefault('params', model_io.params())
        elif method == 'read_parquet' and args and Path(args[0]).parent.resolve() == Path(model_io.config()['paths']['living_directory']):
            return model_io.living_frame(*args, **kwargs)
    return getattr(pandas, method)(*args, **kwargs)


def read_geo(method, *args, **kwargs):
    import geopandas
    from .hub_sources import SourceEngine
    connection = args[1] if len(args) > 1 else kwargs.get('con')
    if method == 'read_postgis' and isinstance(connection, SourceEngine):
        from . import model_io
        kwargs.pop('con', None)
        kwargs.setdefault('params', model_io.params())
        kwargs.setdefault('crs', 'EPSG:5179')
        return connection.read(args[0], geo=True, **kwargs)
    if method == 'read_postgis' and 'pipeline' in state()['settings']:
        import sqlalchemy as sa
        from . import model_io
        args = (sa.text(args[0]) if isinstance(args[0], str) else args[0], *args[1:])
        kwargs.setdefault('params', model_io.params())
        kwargs.setdefault('crs', 'EPSG:5179')
    return getattr(geopandas, method)(*args, **kwargs)


def write_frame(frame, method, *args, **kwargs):
    target = args[0] if args else kwargs.get('path', kwargs.get('path_or_buf', kwargs.get('excel_writer')))
    if isinstance(target, (str, Path)):
        Path(target).parent.mkdir(parents=True, exist_ok=True)
    result = getattr(frame, method)(*args, **kwargs)
    if method in ('to_csv', 'to_excel'):
        from .mart_export import MartExporter
        target = args[0] if args else kwargs.get('path_or_buf', kwargs.get('excel_writer'))
        ctx = state()
        output = ctx['workspace']/'standardized'
        if ctx['model'] == 'population_risk' and 'population_risk' in ctx['settings']:
            output = Path(ctx['settings']['population_risk']['paths']['standardized_directory'])
        elif 'pipeline' in ctx['settings']:
            output = Path(ctx['settings']['pipeline']['paths']['standardized_directory'])
        contract_model = 'commercial' if ctx['model'] == 'jecheon_poi' else ctx['model']
        exported = MartExporter(PUBLIC_ROOT/'config/mart_contracts.json', contract_model, output).export(frame, target)
        if exported is not None:
            ctx['settings'].setdefault('exported_marts', set()).add(exported.stem)
    return result
