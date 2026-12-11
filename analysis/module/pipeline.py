"""Receive inputs, preprocess, analyze and save results for the public runner."""
from importlib import util
from importlib.machinery import EXTENSION_SUFFIXES
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys

from module import model_io, mart_load, population_io, population_mart_load, runtime, hub_sources, input_store

PUBLIC = Path(__file__).resolve().parents[1]
STAGES = {
    'commercial': (('living_population', 'commercial_card_etl', 'commercial_public_data'), 'commercial_analysis'),
    'settlement': (('living_population', 'settlement_card_etl', 'settlement_public_data'), 'settlement_analysis'),
    'population_risk': (('population_preprocessing',), 'population_analysis'),
    'jecheon_poi': (('commercial_grid_mapping',), 'commercial_poi_analysis'),
    'elderly_welfare': (('elderly_welfare_preprocessing',), 'elderly_welfare_analysis')}


def core_path(stage, development_source=False):
    for suffix in EXTENSION_SUFFIXES:
        native = PUBLIC / 'module/cores' / (stage + suffix)
        if native.is_file():
            return native
    if os.environ.get('ANALYSIS_REQUIRE_NATIVE') == '1':
        raise FileNotFoundError('Native analysis core missing: ' + stage)
    path = PUBLIC / 'module/analysis' / (stage + '.py')
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def load_core(stage, development_source=False):
    path = core_path(stage, development_source)
    spec = util.spec_from_file_location(stage, path)
    module = util.module_from_spec(spec)
    sys.modules[stage] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if sys.modules.get(stage) is module:
            sys.modules.pop(stage)
        raise
    module.__dict__.setdefault('display', print)
    return module


def worker(cfg, stage, development_source):
    from . import resources
    resources.configure_worker()
    print(json.dumps({'stage': stage, 'pid': os.getpid()}, ensure_ascii=False), flush=True)
    if cfg['model'] == 'elderly_welfare':
        from . import elderly_welfare
        if stage == 'elderly_welfare_preprocessing':
            load_core(stage, development_source).run(cfg)
        else:
            elderly_welfare.analyze(cfg, development_source=development_source)
        return
    population = cfg['model'] == 'population_risk'
    baseline_hash = model_io.check_tscore_base(cfg) if stage == STAGES[cfg['model']][1] else None
    context = (runtime.execution('population_risk', stage,
                    {'work_root': cfg['paths']['work_root'], 'population_risk': cfg})
               if population else model_io.execution(cfg, stage, development_source))
    with context:
        if stage == 'living_population':
            model_io.build_living_population(development_source)
            return
        if population:
            if stage == STAGES['population_risk'][0][0]:
                population_io.cache_status('building')
            else:
                population_io.check_cache()
                population_io.mart_status('building')
        module = load_core(stage, development_source)
        try:
            module.run()
            if baseline_hash and model_io.check_tscore_base(cfg) != baseline_hash:
                raise ValueError('분석 실행 중 T점수 기준파일이 변경되었습니다. 결과를 확정하지 않습니다.')
            if stage == STAGES[cfg['model']][1]:
                schema = population_mart_load.table_schema(cfg) if population else mart_load.tables(cfg)
                missing = {table['name'] for table in schema} - runtime.state()['settings'].get('exported_marts', set())
                if missing:
                    raise RuntimeError('이번 분석 실행에서 기본 DM이 생성되지 않았습니다. 이전 파일은 재사용하지 않습니다: '
                        + ', '.join(sorted(missing)) + (' (최신 업종별 점포 DM 생성·표준화 연결을 확인해 주세요.)'
                        if 'tn_dong_ksic_stor_stats' in missing else ''))
            if population:
                if stage == STAGES['population_risk'][0][0]:
                    population_io.cache_status('ready')
                else:
                    population_io.mart_status('ready')
        finally:
            engine = getattr(module, 'engine', None)
            if engine is not None:
                engine.dispose()


def run_stage(cfg, stage, development_source):
    log_dir = Path(cfg['paths']['log_directory'])
    log_dir.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, '-B', '-X', 'utf8', str(PUBLIC / 'run_analysis.py'),
               '--model', cfg['model'], '--settings', cfg['_settings_file'], '--worker', stage]
    if cfg.get('_input_version'):
        command += ['--input-version', cfg['_input_version']]
    if development_source:
        command.append('--development-source')
    log = log_dir / (stage + '.log')
    print('실행: ' + stage, flush=True)
    with log.open('w', encoding='utf-8') as stream:
        from . import resources
        result = resources.run(command, stream, log.with_suffix('.resources.json'))
    if result.returncode:
        raise RuntimeError(f'{stage} 실패. 후속 실행·적재 중단. 로그: {log}')
    print('완료: ' + stage + ' (프로세스 종료·메모리 반환)', flush=True)


def preprocessing_files(cfg):
    cache = Path(cfg['paths']['cache_directory'])
    months = model_io.living.month_range(cfg['period']['start'], cfg['period']['end'])
    years = sorted({month[:4] for month in months})

    def partitions(directory, prefix, periods):
        paths = [Path(directory) / (prefix + period + '.parquet') for period in periods]
        missing = [p.name for p in paths if not p.is_file()]
        if missing:
            raise FileNotFoundError('분석 기간의 캐시 파티션 누락: ' + ', '.join(missing))
        return paths

    if cfg['model'] == 'settlement':
        required = [cache / 'df_krihs_input.parquet', cache / 'df_infra_points.parquet']
        required += partitions(cache / 'card', 'card_', years)
        required += partitions(cfg['paths']['living_directory'], 'native_pop_',
            model_io.living.month_range(cfg['period'].get('living_start', cfg['period']['start']), cfg['period']['end']))
    elif cfg['model'] == 'jecheon_poi':
        required = partitions(cache, 'card_regional_', years)
        required += partitions(cache, 'native_pop_regional_', months)
    else:
        required = [cache / name for name in ('gdf_grid.parquet', 'store_joined.parquet', 'df_pop.parquet',
            'df_hh.parquet', 'df_frgnr.parquet', 'gdf_market.parquet', 'gdf_mall.parquet', 'gdf_univ.parquet',
            'gdf_hospital.parquet', 'gdf_clinic.parquet', 'gdf_sports.parquet',
            'bus_stop_joined.parquet', 'rail_joined.parquet', 'terminal_joined.parquet')]
        required += partitions(cache / 'card', 'card_', years)
        required += partitions(cache / 'mvmn', 'mvmn_', months)
        required += partitions(cfg['paths']['living_directory'], 'native_pop_', months)
        required += [p for p in cache.glob('*.parquet') if p not in required]
    for path in required:
        if not path.is_file():
            raise FileNotFoundError('전처리 산출물 누락: ' + str(path))
    return required


def load_config(model, settings_file=None, bind_inputs=True):
    settings_file = settings_file or PUBLIC / 'config' / (model + '.json')
    if model == 'elderly_welfare':
        from . import elderly_welfare
        loader = elderly_welfare.load_settings
    else:
        loader = population_io.load_settings if model == 'population_risk' else model_io.load_settings
    cfg = loader(settings_file, bind_inputs=bind_inputs)
    if cfg['model'] != model:
        raise ValueError('--model과 설정 파일의 model이 다릅니다.')
    return cfg


def result_tables(cfg):
    return population_mart_load.table_schema(cfg) if cfg['model'] == 'population_risk' else mart_load.tables(cfg)


WELFARE_SHARED = {
    'settlement': ('cache_directory', 'df_krihs_input.parquet'),
    'population_risk': ('intermediate_directory', 'cb_year_emd_extinction_risk_key_drivers_data_nafill.parquet'),
}


def welfare_shared_cache(cfg):
    key, name = WELFARE_SHARED[cfg['model']]
    path = Path(cfg['paths'][key]) / name
    if not path.is_file():
        raise FileNotFoundError('복지취약 공유 캐시가 없습니다: ' + str(path))
    return {'path': str(path.resolve()), 'sha256': hub_sources.digest(path)}


def describe(cfg):
    preprocessing, analysis = STAGES[cfg['model']]
    return {'model': cfg['model'], 'paths': cfg['paths'], 'period': cfg['period'],
            'preprocessing_stages': preprocessing, 'analysis_stage': analysis,
            'source_query_count': len(cfg['_sources']), 'source_schema': 'provisional',
            'input_mode': cfg.get('input', {}).get('mode', 'database'),
            'llm_enabled': cfg.get('output', {}).get('llm_enabled', False),
            'result_tables': [t['name'] for t in result_tables(cfg)], 'database_access': False}


def database_requested(cfg, mode, load_db=False, skip_load=False):
    if skip_load or mode not in ('all', 'analysis', 'llm', 'load'):
        return False
    return mode == 'load' or load_db or cfg.get('output', {}).get(
        'database_enabled', not hub_sources.enabled(cfg))


def execution_plan(cfg, mode, do_load):
    preprocessing, analysis = STAGES[cfg['model']]
    return {'model': cfg['model'], 'mode': mode,
            'receive': hub_sources.enabled(cfg) and mode == 'receive',
            'prepare_received': hub_sources.enabled(cfg) and mode in ('all', 'preprocess'),
            'preprocessing': preprocessing if mode in ('all', 'preprocess') else (),
            'analysis': analysis if mode in ('all', 'analysis') else None,
            'save_results': mode in ('all', 'analysis', 'llm', 'load'),
            'database_load': do_load}


def validate_run(cfg, mode, do_load, development_source):
    if cfg.get('output', {}).get('format', 'csv') != 'csv':
        raise ValueError('현재 실행본의 기본 DM·LLM 출력 형식은 csv입니다.')
    preprocessing, analysis = STAGES[cfg['model']]
    stages = (*preprocessing, analysis) if mode == 'all' else preprocessing if mode == 'preprocess' else (analysis,) if mode == 'analysis' else ()
    source_needed = cfg['model'] != 'elderly_welfare' and not hub_sources.enabled(cfg) and (mode in ('all', 'preprocess') or (cfg['model'] == 'jecheon_poi' and mode == 'analysis'))
    for key in ([cfg['database']['source_url_env']] if source_needed else []) + ([cfg['database']['result_url_env']] if do_load else []):
        if not os.environ.get(key):
            raise RuntimeError('DB 환경변수를 설정해 주세요: ' + key)
    for stage in stages:
        if cfg['model'] == 'elderly_welfare':
            core_path(stage, development_source)
            if stage == analysis:
                for package in ('libpysal', 'esda', 'numba'):
                    if util.find_spec(package) is None:
                        raise ModuleNotFoundError('복지 취약 분석 필수 패키지 누락: ' + package)
            continue
        core_path('living_population_preprocessing' if stage == 'living_population' else stage, development_source)
    if analysis in stages:
        model_io.check_tscore_base(cfg)


def receive_data(cfg):
    if cfg['model'] == 'elderly_welfare':
        raise ValueError('복지 분석 API 수신 명세는 미확정입니다. 수신 완료 파일은 config/elderly_welfare.json의 inputs에 지정하세요.')
    if not hub_sources.enabled(cfg):
        return
    result = input_store.receive(cfg)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def prepare_received_data(cfg, version=None):
    if not hub_sources.enabled(cfg):
        return
    received = input_store.load(cfg, version, progress=lambda event: print(json.dumps(event, ensure_ascii=False), flush=True))
    result = hub_sources.prepare(cfg, received=received)
    cfg['_received_version'] = received['version']
    hub_sources.bind_paths(cfg, version=result['version'])
    print(json.dumps({'received_version': received['version'], 'prepared_version': result['version']}, ensure_ascii=False))
    return result


def preprocess_data(cfg, development_source=False):
    if cfg['model'] == 'elderly_welfare':
        run_stage(cfg, STAGES[cfg['model']][0][0], development_source)
        return
    population = cfg['model'] == 'population_risk'
    preprocessing, analysis = STAGES[cfg['model']]
    if hub_sources.enabled(cfg):
        try:
            if population:
                with runtime.execution('population_risk', 'population_preprocessing', {'population_risk': cfg, 'work_root': cfg['paths']['work_root']}):
                    population_io.check_cache()
            else:
                model_io.check(cfg, 'preprocess')
            print('입력·코드·설정 변경 없음: 기존 분석 입력 캐시 재사용', flush=True)
            return
        except (FileNotFoundError, KeyError, ValueError):
            pass
    if not population:
        model_io.mark(cfg, 'preprocess', 'building')
        model_io.mark(cfg, 'analysis', 'building')
        for directory in ('cache_directory', 'mart_directory', 'standardized_directory', 'living_directory'):
            Path(cfg['paths'][directory]).mkdir(parents=True, exist_ok=True)
        if cfg['model'] == 'commercial':
            (Path(cfg['paths']['cache_directory']) / 'mvmn').mkdir(parents=True, exist_ok=True)
    for stage in preprocessing:
        run_stage(cfg, stage, development_source)
    if not population:
        with model_io.execution(cfg, analysis):
            files = preprocessing_files(cfg)
        model_io.mark(cfg, 'preprocess', 'ready', files)


def analyze_data(cfg, development_source=False):
    if cfg['model'] == 'elderly_welfare':
        run_stage(cfg, STAGES[cfg['model']][1], development_source)
        return
    population = cfg['model'] == 'population_risk'
    analysis = STAGES[cfg['model']][1]
    if not population:
        model_io.check(cfg, 'preprocess')
        model_io.mark(cfg, 'analysis', 'building')
    run_stage(cfg, analysis, development_source)
    if not population:
        files = []
        for table in result_tables(cfg):
            mart_load.records(cfg, table)
            files.append(Path(cfg['paths']['standardized_directory']) / (table['name'] + '.csv'))
        model_io.mark(cfg, 'analysis', 'ready', files)


def check_completed_analysis(cfg):
    if cfg['model'] == 'elderly_welfare':
        from . import elderly_welfare

        elderly_welfare.completed_results(cfg)
    elif cfg['model'] == 'population_risk':
        with runtime.execution('population_risk', 'population_analysis',
                               {'work_root': cfg['paths']['work_root'], 'population_risk': cfg}):
            population_io.check_marts()
    else:
        model_io.check(cfg, 'analysis')


def save_results(cfg, do_load=False):
    from module import mart_output

    population = cfg['model'] == 'population_risk'
    engine = None
    if do_load:
        import sqlalchemy as sa
        engine = sa.create_engine(os.environ[cfg['database']['result_url_env']])
    try:
        if cfg['model'] == 'elderly_welfare':
            from . import elderly_welfare
            result = elderly_welfare.export(cfg, engine)
        else:
            result = mart_output.export(cfg, engine=engine, load_base=do_load,
                                        include_llm=cfg.get('output', {}).get('llm_enabled', False))
    finally:
        if engine is not None:
            engine.dispose()
    name = ('population_mart_load.json' if population else 'mart_load.json') if do_load else 'csv_export.json'
    file = Path(cfg['paths']['log_directory']) / name
    file.parent.mkdir(parents=True, exist_ok=True)
    hub_sources.atomic_json(file, {**result, 'completed_at': datetime.now(timezone.utc).isoformat(),
        'input_version': cfg.get('_input_version'), 'database_load': do_load})
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return result
