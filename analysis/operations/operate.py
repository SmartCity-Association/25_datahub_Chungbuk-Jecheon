"""Run collection and analysis manually or on independent schedules."""

import argparse
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
import fcntl
from getpass import getpass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import uuid
from zoneinfo import ZoneInfo

from receiver import receive
import broker_inputs
import welfare_inputs


APP = Path("/app")
OPS = Path(__file__).resolve().parent
STATE = APP / "data" / "operations"
MODELS = ("commercial", "settlement", "population_risk", "jecheon_poi", "elderly_welfare")
ENRICHMENT_KEYS = ("VWORLD_API_KEY", "JUSO_API_KEY")
FILE_KEYS = ("sources", "source_specs", "mart_schema", "living_population_settings", "delivery_rules", "llm_contracts")
INPUT_PATHS = ("catalog", "cache_directory", "data_directory", "bootstrap_manifest", "reference_root",
               "preprocessor_root", "input_root", "output_root", "datasrc")
DB_CONNECTION_KEYS = ("backend", "host", "port", "database", "user", "schema", "sslmode", "ca_file")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, value, mode=0o640):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name("." + path.name + "." + uuid.uuid4().hex)
    try:
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode), "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def report(**fields):
    print(json.dumps(dict(at=timestamp(), **fields), ensure_ascii=False), flush=True)


def validate_schedule(job):
    if job.get('time') is not None and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', job['time']):
        raise ValueError('job time must be null or HH:MM')
    day = job.get('day')
    if day is not None and (type(day) is not int or not 1 <= day <= 31):
        raise ValueError('job day must be null or between 1 and 31')


def database_connection(config, parent):
    file = config.get('connection_file')
    if file is None:
        return config
    if not isinstance(file, str) or not file.strip():
        raise ValueError('database.connection_file must be a path or null')
    if config.get('password') is not None:
        raise ValueError('Set database.password to null and register MART_DB_PASSWORD for a separate connection file')
    path = (parent / file).resolve()
    connection = read_json(path)
    if not isinstance(connection, dict) or connection.keys() - set(DB_CONNECTION_KEYS):
        raise ValueError('Datamart connection file may contain connection settings only, not passwords or write flags')
    connection = {'backend': 'postgresql', 'port': 5432, 'schema': 'datamart',
                  'sslmode': 'require', **connection}
    if connection['backend'] != 'postgresql':
        raise ValueError('The separate datamart connection file requires PostgreSQL')
    for key in ('host', 'database', 'user', 'schema'):
        if not isinstance(connection.get(key), str) or not connection[key].strip():
            raise ValueError('Missing datamart connection setting: ' + key)
    if type(connection['port']) is not int or not 1 <= connection['port'] <= 65535:
        raise ValueError('Invalid datamart PostgreSQL port')
    if connection['sslmode'] not in ('disable', 'require', 'prefer', 'verify-ca', 'verify-full'):
        raise ValueError('Invalid datamart SSL mode')
    if (ca_file := connection.get('ca_file')) is not None:
        if not isinstance(ca_file, str) or not ca_file.strip():
            raise ValueError('Invalid datamart CA file path')
        connection['ca_file'] = str((path.parent / ca_file).resolve())
    # A new endpoint must not inherit any part of the inline endpoint.
    return {**{k: v for k, v in config.items() if k not in DB_CONNECTION_KEYS}, **connection}


def configuration(path):
    cfg = read_json(path)
    ZoneInfo(cfg["timezone"])
    if type(cfg["poll_seconds"]) is not int or not 1 <= cfg["poll_seconds"] <= 60:
        raise ValueError("poll_seconds must be an integer between 1 and 60")
    if type(cfg["catch_up_minutes"]) is not int or not 1 <= cfg["catch_up_minutes"] <= 1440:
        raise ValueError("catch_up_minutes must be an integer between 1 and 1440")
    retry = cfg.setdefault("dependency_retry_seconds", 300)
    if type(retry) is not int or not 1 <= retry <= 3600:
        raise ValueError("dependency_retry_seconds must be an integer between 1 and 3600")
    if cfg["receive"]["mode"] not in ("existing", "datahub", "api"):
        raise ValueError("receive.mode must be existing, datahub or api")
    datasrc = cfg['receive'].get('datasrc')
    if datasrc is not None and (cfg['receive']['mode'] != 'datahub' or
            not isinstance(datasrc, str) or not datasrc.strip()):
        raise ValueError('receive.datasrc requires datahub mode and a mapping file path')
    if cfg["receive"]["mode"] == "datahub" and not (cfg["receive"]["catalog"] or datasrc):
        raise ValueError("datahub mode requires receive.catalog or receive.datasrc")
    enrichment = cfg.setdefault('enrichment_api', {'enabled': False, 'timeout_seconds': 8})
    if not isinstance(enrichment, dict) or type(enrichment.get('enabled')) is not bool:
        raise ValueError('enrichment_api.enabled must be true or false')
    timeout = enrichment.setdefault('timeout_seconds', 8)
    if type(timeout) is not int or not 1 <= timeout <= 60:
        raise ValueError('enrichment_api.timeout_seconds must be between 1 and 60')
    cfg["jobs"].setdefault("elderly_welfare", {"time": None})
    if set(cfg["jobs"]) != set(MODELS):
        raise ValueError("jobs must list the supported models")
    for model, job in cfg["jobs"].items():
        validate_schedule(job)
        if not isinstance(job.get("period", {}), dict):
            raise ValueError("job period must be a JSON object")
        baseline = job.get('tscore_base')
        if baseline is not None and (model != 'commercial' or not isinstance(baseline, str) or not baseline.strip()):
            raise ValueError('jobs.commercial.tscore_base must be a file path or null')
    sync = cfg.setdefault('api_sync', {'time': None, 'sources': []})
    if sync.get('catalog') is not None and (not isinstance(sync['catalog'], str) or not sync['catalog'].strip()):
        raise ValueError('api_sync.catalog must be a path or null')
    namespace = sync.get('collection_namespace')
    if namespace is not None and (not isinstance(namespace, str) or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', namespace)):
        raise ValueError('api_sync.collection_namespace must be a simple folder name or null')
    validate_schedule(sync)
    sources = sync['sources']
    if not isinstance(sources, list) or any(not isinstance(x, str) or not re.fullmatch(r'[0-9]{2}', x) for x in sources) or len(sources) != len(set(sources)):
        raise ValueError('api_sync.sources must be a list of distinct data IDs')
    staged = sync.setdefault('staged_sources', [])
    if (not isinstance(staged, list) or any(not isinstance(x, str) or not re.fullmatch(r'[0-9]{2}(?:_[a-z]+)?', x) for x in staged)
            or len(staged) != len(set(staged)) or set(sources) & set(staged)):
        raise ValueError('api_sync.staged_sources must be distinct from the main collection')
    broker_staged = sync.setdefault('broker_staged_sources', [])
    if (not isinstance(broker_staged, list)
            or any(not isinstance(x, str) or not re.fullmatch(r'[0-9]{2}', x) for x in broker_staged)
            or len(broker_staged) != len(set(broker_staged)) or set(broker_staged) & (set(sources) | set(staged))):
        raise ValueError('api_sync.broker_staged_sources must be distinct from other collection sources')
    if sync.get('time') is not None and (sync.get('day') is None or not sources):
        raise ValueError('The API collection schedule requires a day and source list')
    if cfg['receive']['mode'] == 'api':
        if not sources:
            raise ValueError('API mode requires a source list')
        for job in cfg['jobs'].values():
            if job.get('time') is not None and (job.get('day') is None or
                    (job.get('day'), job['time']) == (sync.get('day'), sync.get('time'))):
                raise ValueError('API analysis must have a monthly schedule distinct from collection')
    db = cfg["database"] = database_connection(cfg["database"], path.parent)
    if type(db["enabled"]) is not bool:
        raise ValueError("database.enabled must be true or false")
    if db.get("password") is not None and not isinstance(db["password"], str):
        raise ValueError("database.password must be a string or null")
    if type(db.setdefault('development_baseline_applied', False)) is not bool:
        raise ValueError('database.development_baseline_applied must be true or false')
    if type(db.setdefault('create_missing_tables', False)) is not bool:
        raise ValueError('database.create_missing_tables must be true or false')
    if db['create_missing_tables'] and (db.get('backend') != 'postgresql'
            or not isinstance(db.get('schema'), str) or not db['schema'].strip()):
        raise ValueError('Automatic table creation requires PostgreSQL and an explicit target schema')
    if db["enabled"] and (db["backend"] not in ("mariadb", "postgresql")
                          or not all(db[k] for k in ("host", "database", "user"))):
        raise ValueError("Set backend, host, database and user before enabling DB writes")
    return cfg


def absolute(parent, value):
    return str((parent / value).resolve())


def model_settings(model, run, receive_cfg, period, *, enrichment=None, tscore_base=None):
    source = APP / "config" / (model + ".json")
    cfg = read_json(source)
    for key in FILE_KEYS:
        if cfg.get(key):
            cfg[key] = absolute(source.parent, cfg[key])
    for key, value in cfg["paths"].items():
        cfg["paths"][key] = absolute(source.parent, value)
    if model == 'commercial' and tscore_base is not None:
        cfg["paths"]["tscore_base"] = absolute(OPS, tscore_base)
    for key in INPUT_PATHS:
        if cfg["input"].get(key):
            cfg["input"][key] = absolute(source.parent, cfg["input"][key])
    if receive_cfg["catalog"]:
        cfg["input"]["catalog"] = absolute(OPS, receive_cfg["catalog"])
    if receive_cfg.get('datasrc') and model != 'elderly_welfare':
        cfg['input']['datasrc'] = absolute(OPS, receive_cfg['datasrc'])
    if enrichment is not None:
        cfg['input'].update(allow_enrichment_api=enrichment['enabled'],
                            enrichment_timeout_seconds=enrichment['timeout_seconds'],
                            enrichment_cache=str(STATE / 'cache' / 'enrichment_api.json'))
    if period.keys() - cfg["period"].keys():
        raise ValueError("Unknown model period field")
    cfg["period"].update(period)
    cfg["paths"]["standardized_directory"] = str(run / "results/base")
    cfg["paths"]["llm_directory"] = str(run / "results/llm")
    cfg["output"].update(llm_directory=str(run / "results/llm"), llm_enabled=model != 'elderly_welfare',
                         database_enabled=False)
    if model == 'elderly_welfare':
        for key, value in cfg['inputs'].items():
            if isinstance(value, str):
                cfg['inputs'][key] = absolute(source.parent, value)
        for key, directory in (('cache_directory', 'cache'), ('mart_directory', 'mart'), ('log_directory', 'logs')):
            cfg['paths'][key] = str(run / directory)
    settings = run / "model.json"
    write_json(settings, cfg)
    return settings


def secrets():
    path = STATE / "secrets.json"
    return read_json(path) if path.exists() else {}


@contextmanager
def operation_lock():
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / '.run.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def api_paths(cfg=None):
    if str(APP) not in sys.path:
        sys.path.insert(0, str(APP))
    sync = (cfg or {}).get('api_sync', {})
    custom, namespace = sync.get('catalog'), sync.get('collection_namespace')
    root = APP / 'data/api_received'
    if namespace:
        root = root / 'namespaces' / namespace
    return (OPS / custom if custom else APP / 'config/api_collection.json'), root, STATE / 'api_sync'


def collection_profile(catalog, datasets, namespace=None):
    from module import hub_sources

    sources = {dataset: (
        catalog['providers'][catalog['datasets'][dataset]['provider']]['url'],
        catalog['providers'][catalog['datasets'][dataset]['provider']].get('context_base'),
        catalog['datasets'][dataset].get('selector'), catalog['datasets'][dataset].get('context'),
    ) for dataset in datasets}
    return hub_sources.signature({'namespace': namespace, 'sources': sources})


def collect_api(cfg, *, slot=None):
    with operation_lock() as acquired:
        if not acquired:
            return 'busy'
        if slot and slot.exists():
            return 'already_attempted'
        catalog_file, root, state = api_paths(cfg)
        from module import api_collection as api, api_analysis_inputs as bridge

        started = {'started_at': timestamp()}
        if slot:
            write_json(slot, started)
        try:
            catalog = api.catalog(catalog_file)
            datasets = cfg['api_sync']['sources']
            if not datasets or set(datasets) - set(bridge.SUPPORTED):
                raise ValueError('API 수집 설정에는 분석 연계가 검증된 데이터만 등록할 수 있습니다.')
            env = dict(os.environ) | {name: val for name, val in secrets().items() if name in
                                     ('CB_SERVICE_BROKER_TOKEN', 'CB_FILE_ETL_API_KEY')}
            work = []
            for dataset in datasets:
                spec = catalog['datasets'][dataset]
                if spec['table'] != bridge.SUPPORTED[dataset] or spec.get('hold'):
                    raise ValueError('설정된 API 자료의 계약이 불일치하거나 검증 대기 상태입니다.')
                command = [sys.executable, '-B', str(APP / 'receive_data.py'), 'api', 'collect',
                           '--config', str(catalog_file), '--store', str(root), '--dataset', dataset]
                for key in ('page_size', 'max_pages'):
                    if key in spec:
                        command += ['--' + key.replace('_', '-'), str(spec[key])]
                call = subprocess.run(command,
                                      env=env, check=True, stdout=subprocess.PIPE, text=True, encoding='utf-8')
                parsed = json.loads(call.stdout)
                if parsed['dataset'] != dataset or parsed['scope'] != 'full' or parsed['status'] != 'complete':
                    raise ValueError('수집 완료 조건을 충족하지 못했습니다.')
                work.append({k: parsed[k] for k in ('dataset', 'scope', 'version', 'outcome', 'periods')})
            complete = {**started, 'ended_at': timestamp(), 'status': 'complete', 'sources': work,
                        'collection_profile': collection_profile(catalog, datasets, cfg['api_sync'].get('collection_namespace'))}
            write_json(state / 'last_attempt.json', complete)
            write_json(state / 'current.json', complete)
            report(operation='collect', **complete)
            return 'complete'
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            status = {**started, 'ended_at': timestamp(), 'status': 'failed', 'error_type': type(error).__name__}
            write_json(state / 'last_attempt.json', status)
            report(operation='collect', **status)
            return 'failed'


def collect_broker_staged(cfg, datasets):
    import broker_stage
    catalog_file, root, state = api_paths(cfg)
    from module import api_collection as api

    if not datasets:
        return 'complete'
    with operation_lock() as acquired:
        if not acquired:
            return 'busy'
        entries = read_json(OPS / 'broker_staged_sources.json')
        endpoint = api.catalog(catalog_file)['providers']['broker']
        token = secrets().get('CB_SERVICE_BROKER_TOKEN')
        outcomes = []
        for dataset in datasets:
            started = timestamp()
            attempt = state / 'broker_staged' / (dataset + '.json')
            completed = state / 'broker_completed' / (dataset + '.json')
            if not completed.is_file() and attempt.is_file():
                saved = read_json(attempt)
                if saved.get('status') == 'complete':
                    write_json(completed, saved)
            try:
                result = broker_stage.collect(api, root / 'broker_pending', endpoint, dataset, entries[dataset], token)
            except (KeyError, TypeError, ValueError, OSError) as error:
                result = {'dataset': dataset, 'status': 'failed', 'error_type': type(error).__name__}
            result.update(started_at=started, ended_at=timestamp())
            if result['status'] == 'complete':
                write_json(completed, result)
            write_json(attempt, result)
            report(operation='broker_staged_collect', **result)
            outcomes.append(result['status'])
        return 'complete' if all(x == 'complete' for x in outcomes) else 'failed'


def collect_cycle(cfg, *, slot=None):
    result = collect_api(cfg, slot=slot)
    if result in ('complete', 'failed'):
        try:
            collect_broker_staged(cfg, cfg['api_sync'].get('broker_staged_sources', []))
        except (KeyError, ValueError, OSError) as error:
            report(operation='broker_staged_setup', status='failed', error_type=type(error).__name__)
    return result


def collect_staged(cfg, dataset, requested_scope):
    if dataset in cfg['api_sync'].get('broker_staged_sources', []):
        if requested_scope is not None:
            raise ValueError('별도 브로커 수집은 등록한 지역 범위를 사용합니다. --scope는 사용하지 않습니다.')
        return collect_broker_staged(cfg, [dataset])
    catalog_file, root, _ = api_paths(cfg)
    from module import api_collection as api

    if dataset not in cfg['api_sync']['staged_sources']:
        raise ValueError('별도 수집 대상으로 등록되지 않은 자료입니다.')
    catalog = api.catalog(catalog_file)
    spec = catalog['datasets'][dataset]
    if spec.get('provider') != 'file_etl' or spec.get('hold'):
        raise ValueError('현재 File ETL 별도 수집 대상이 아닙니다.')
    api.scope_parameters(spec, requested_scope)
    command = [sys.executable, '-B', str(APP / 'receive_data.py'), 'api', 'collect',
               '--config', str(catalog_file), '--store', str(root), '--dataset', dataset,
               '--page-size', str(spec.get('page_size', 1000)), '--max-pages', str(spec.get('max_pages', 200))]
    if requested_scope is not None:
        command += ['--scope', requested_scope]
    env = dict(os.environ) | {name: val for name, val in secrets().items() if name == 'CB_FILE_ETL_API_KEY'}
    # The collector locks each scope and exposes it only after the immutable receipt is complete.
    return 'complete' if subprocess.run(command, env=env).returncode == 0 else 'failed'


def staged_receipts(cfg, catalog, root, *, model=None):
    from module import api_collection as api, api_analysis_inputs as bridge

    for dataset in cfg['api_sync']['staged_sources']:
        spec = catalog['datasets'][dataset]
        if model and (dataset not in bridge.SUPPORTED or model not in spec['models']):
            continue
        for directory in sorted((root / dataset).glob('*/current.json')):
            scope = directory.parent.name
            try:
                _, filters = api.scope_parameters(spec, None if scope == 'full' else scope)
            except ValueError:
                continue
            receipt = api.current(directory.parent)
            if (receipt and receipt.get('dataset') == dataset and receipt.get('scope') == scope
                    and receipt.get('source_fingerprint') == api.source_fingerprint(
                        catalog['providers']['file_etl'], spec, filters)):
                yield {key: receipt[key] for key in ('dataset', 'scope', 'version', 'rows', 'completed_at')}


def api_selection(cfg, model):
    catalog_file, root, state = api_paths(cfg)
    from module import api_collection as api, api_analysis_inputs as bridge

    current = state / 'current.json'
    batch = read_json(current) if current.is_file() else {}
    valid = (batch.get('status') == 'complete'
             and {r['dataset'] for r in batch['sources']} == set(cfg['api_sync']['sources']))
    catalog = api.catalog(catalog_file)
    namespace = cfg['api_sync'].get('collection_namespace')
    if cfg['api_sync'].get('catalog') or namespace:
        valid = valid and batch.get('collection_profile') == collection_profile(catalog, cfg['api_sync']['sources'], namespace)
    datasets = catalog['datasets']
    selected = ([row for row in batch['sources'] if model in datasets[row['dataset']]['models']
                 and row['dataset'] in bridge.SUPPORTED] if valid else [])
    selected.extend(staged_receipts(cfg, catalog, root, model=model))
    selected.extend(broker_inputs.selected(catalog, root, state, read_json(OPS / 'broker_staged_sources.json'),
                    cfg['api_sync']['broker_staged_sources'], model))
    return selected, valid


def selection_version(selected):
    from module import hub_sources as hub

    versions = sorted((r['dataset'], r['scope'], r['version']) for r in selected if r['dataset'] != '39')
    return hub.signature(versions) if versions else None


def applied_path(state, cfg, model, db_enabled):
    if not db_enabled:
        return state / 'applied' / model / 'csv.json'
    from module import hub_sources

    db = cfg['database']
    target = hub_sources.signature([db.get(k) for k in ('backend', 'host', 'port', 'database', 'schema')])[:16]
    return state / 'applied' / model / ('database-' + target + '.json')


def prepare_api_analysis(cfg, model, settings, db_enabled, selection=None, *, force=False):
    _, root, state = api_paths(cfg)
    from module import api_analysis_inputs as bridge, pipeline

    selected, valid = api_selection(cfg, model) if selection is None else selection
    if not selected and not force:
        return ('no_model_updates' if valid else 'no_completed_collection'), None, None, {}
    model_cfg = pipeline.load_config(model, settings, False)
    standard = [r for r in selected if 'file' not in r]
    supplemental = [r for r in selected if 'file' in r]
    version, changes = bridge.prepare(model_cfg, root, standard)
    reference = Path(model_cfg['input'].get('reference_root') or APP / 'preprocessing/reference')
    mapping = next((path for folder in (reference, APP / 'preprocessing/reference')
                    if (path := folder / '행정동코드_법정동코드 매핑.csv').is_file()),
                   reference / '행정동코드_법정동코드 매핑.csv')
    version, updates, _ = broker_inputs.prepare(model_cfg, version, supplemental, mapping, settings.parent)
    changes.update(updates)
    checkpoint = applied_path(state, cfg, model, db_enabled)
    prior = read_json(checkpoint) if checkpoint.is_file() else None
    has_changes = any(count['new'] or count['corrected'] for count in changes.values())
    if not force and ((prior and prior['received_version'] == version) or not has_changes):
        return 'unchanged', version, None, changes
    return 'ready', version, checkpoint, changes


def finish_shared(model, status, selection, artifact):
    write_json(STATE / 'shared' / (model + '.json'),
               {**artifact, 'received_version': status['received_version'], 'selection': selection})


def keep_unchanged_shared(model, settings, version, selection):
    from module import elderly_welfare, hub_sources, pipeline

    marker = STATE / 'shared' / (model + '.json')
    if marker.is_file():
        prior = read_json(marker)
        if prior.get('received_version') != version:
            return
        artifact = {k: prior[k] for k in ('path', 'sha256')}
    else:
        model_cfg = pipeline.load_config(model, settings, False)
        key, name = pipeline.WELFARE_SHARED[model]
        try:
            if hub_sources.manifest(model_cfg).get('received_version') != version:
                return
            hub_sources.bind_paths(model_cfg)
            artifact = pipeline.welfare_shared_cache(model_cfg)
        except FileNotFoundError:
            try:
                path = elderly_welfare.shared_file(model_cfg['paths'][key], name)
            except (OSError, ValueError):
                return
            artifact = {'path': str(path.resolve()), 'sha256': hub_sources.digest(path)}
    finish_shared(model, {'received_version': version}, selection, artifact)


def prepare_welfare(cfg, settings, db_enabled, *, force=False):
    catalog_file, root, state = api_paths(cfg)
    from module import api_collection as api

    settings_cfg = read_json(settings)
    api_mode = cfg['receive']['mode'] == 'api'
    expected = ({model: selection_version(api_selection(cfg, model)[0]) for model in welfare_inputs.SHARED}
                if api_mode else {})
    shared = welfare_inputs.shared_inputs(settings_cfg, STATE, expected)
    receipts = list(staged_receipts(cfg, api.catalog(catalog_file), root, model='elderly_welfare')) if api_mode else []
    years = welfare_inputs.annual_input(settings_cfg, root, receipts, STATE / 'welfare_living')
    version = welfare_inputs.fingerprint(settings_cfg, shared)
    checkpoint = applied_path(state, cfg, 'elderly_welfare', db_enabled)
    prior = read_json(checkpoint) if checkpoint.is_file() else None
    write_json(settings, settings_cfg)
    reason = 'unchanged' if not force and prior and prior['received_version'] == version else 'ready'
    return reason, version, checkpoint, {'shared_inputs': shared, 'living_rebuilt_years': years}


def database_password(db, private):
    return db.get("password") or private.get("MART_DB_PASSWORD")


def receive_environment(env, private):
    return env | {key: value for key, value in private.items()
                  if key.startswith('DATAHUB_') or key == 'DATASRC_DB_PASSWORD'}


def check_datasrc(cfg, model):
    if model == 'elderly_welfare' or not cfg['receive'].get('datasrc'):
        raise ValueError('Choose a catalog-backed model and configure receive.datasrc')
    with tempfile.TemporaryDirectory(prefix='cb_datasrc_check_') as work:
        settings = model_settings(model, Path(work), cfg['receive'], cfg['jobs'][model].get('period', {}))
        return subprocess.run([sys.executable, '-B', str(APP / 'receive_data.py'), '--model', model,
                               '--settings', str(settings), '--check-datasrc'],
                              env=receive_environment(dict(os.environ), secrets())).returncode


def db_options(db):
    options = []
    for key in DB_CONNECTION_KEYS:
        if db.get(key) is not None:
            options += ["--" + key.replace("_", "-"), str(db[key])]
    return options


def db_command(model, settings, run, db):
    return [sys.executable, "-B", str(OPS / "result_db.py"), "load", "--apply", "--app", str(APP),
            "--model", model, "--settings", str(settings), "--results", str(run / "results"),
            "--automatic", *db_options(db), *(('--create-missing-tables',) if db.get('create_missing_tables') else ())]


def check_database(cfg, model, *, output=None):
    db = cfg["database"]
    if db.get("backend") not in ("mariadb", "postgresql") or not all(db.get(k) for k in ("host", "database", "user")):
        raise ValueError("Set database backend, host, database and user before checking")
    command = [sys.executable, "-B", str(OPS / "result_db.py"), "check", "--app", str(APP), *db_options(db)]
    command.extend(("--model", model, '--check-write') if model else ("--connect-only",))
    if model and db.get('create_missing_tables'):
        command.append('--create-missing-tables')
    password = database_password(db, secrets())
    env = dict(os.environ)
    if password:
        env["MART_DB_PASSWORD"] = password
    return subprocess.run(command, env=env, stdout=output, stderr=subprocess.STDOUT if output else None).returncode


def latest_results():
    def records(folder):
        return {p.stem: read_json(p) for p in sorted((STATE / folder).glob('*.json'))}

    legacy = records('latest')
    database = {model: entry for model, entry in legacy.items() if entry.get('database_loaded') is True}
    database.update(records('latest_database'))
    return legacy | records('latest_analysis'), database


def execute(cfg, model, *, slot=None, csv_only=False, force=False):
    with operation_lock() as acquired:
        if not acquired:
            return "busy"
        if slot and slot.exists():
            return "already_attempted"
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:8]
        run = STATE / "runs" / model / run_id
        run.mkdir(parents=True)
        if slot:
            write_json(slot, {"at": timestamp(), "run": run_id})
        status = {"model": model, "run": run_id, "status": "running", "started_at": timestamp(),
                  "trigger": "scheduled" if slot else "manual", "directory": str(run)}
        status_path = run / "status.json"

        def stage(name):
            status["stage"] = name
            write_json(status_path, status)
            report(model=model, run=run_id, stage=name, directory=str(run))

        db_enabled = cfg["database"]["enabled"] and not csv_only
        try:
            stage("receive")
            private = secrets()
            env = dict(os.environ)
            if cfg['enrichment_api']['enabled']:
                env.update({key: private[key] for key in ENRICHMENT_KEYS if private.get(key)})
            password = database_password(cfg["database"], private) if db_enabled else None
            if db_enabled and not (cfg['database']['development_baseline_applied']
                                   or cfg['database']['create_missing_tables']):
                raise ValueError('Confirm the target DB baseline or explicitly allow creating missing demo tables')
            settings = model_settings(model, run, cfg["receive"], cfg["jobs"][model].get("period", {}),
                                      enrichment=cfg['enrichment_api'], tscore_base=cfg['jobs'][model].get('tscore_base'))
            with (run / "run.log").open("wb") as output:
                checkpoint = None
                selection = None
                welfare = model == 'elderly_welfare'
                shared_report = run / 'shared_cache.json' if model in welfare_inputs.SHARED else None
                if welfare or cfg['receive']['mode'] == 'api':
                    if welfare:
                        reason, version, checkpoint, changed = prepare_welfare(cfg, settings, db_enabled, force=force)
                    elif shared_report:
                        selected = api_selection(cfg, model)
                        selection = selection_version(selected[0])
                        reason, version, checkpoint, changed = prepare_api_analysis(cfg, model, settings, db_enabled, selected, force=force)
                    else:
                        reason, version, checkpoint, changed = prepare_api_analysis(cfg, model, settings, db_enabled, force=force)
                    status['changes'] = changed
                    if reason != 'ready':
                        if shared_report and reason == 'unchanged':
                            keep_unchanged_shared(model, settings, version, selection)
                        status.update(status='skipped', reason=reason, ended_at=timestamp(), received_version=version)
                        write_json(status_path, status)
                        report(**status)
                        return 'skipped'
                else:
                    version = receive(APP, model, settings, cfg["receive"]["mode"], output,
                                      receive_environment(env, private))
                if db_enabled:
                    if not password:
                        raise ValueError('Set database.password or register MART_DB_PASSWORD')
                    stage('database_check')
                    if check_database(cfg, model, output=output):
                        raise ValueError('Target database structure or privileges do not satisfy the model contract')
                status["received_version"] = version
                stage("analysis")
                command = [sys.executable, "-B", str(APP / "run_analysis.py"), "--model", model,
                           "--settings", str(settings), "--skip-load"]
                if not welfare:
                    command.extend(("--received-version", version))
                if shared_report:
                    command.extend(("--shared-cache-report", str(shared_report)))
                subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, env=env, check=True)
                if welfare:
                    api_paths()
                    from module import elderly_welfare

                    elderly_welfare.completed_results(elderly_welfare.load_settings(settings))
                elif not (run / "results/llm/llm_manifest.json").is_file():
                    raise ValueError("This run did not generate an LLM result manifest")
                if cfg['receive']['mode'] == 'api' and not any((run / 'results/base').glob('*.csv')):
                    raise ValueError('이번 실행에서 기본 DM CSV가 생성되지 않았습니다.')
                api_paths()
                from module import hub_sources

                write_json(run / 'results_ready.json', {
                    'model': model, 'received_version': version,
                    'settings_sha256': hub_sources.digest(settings),
                })
                status['analysis_completed_at'] = timestamp()
                write_json(STATE / 'latest_analysis' / (model + '.json'),
                           dict(status, status='complete', ended_at=status['analysis_completed_at']))
                if db_enabled:
                    stage("database")
                    subprocess.run(db_command(model, settings, run, cfg["database"]),
                                   stdout=output, stderr=subprocess.STDOUT,
                                   env=env | {"MART_DB_PASSWORD": password}, check=True)
                    status.update(database_loaded=True, database_loaded_at=timestamp())
                    write_json(STATE / 'latest_database' / (model + '.json'),
                               dict(status, status='complete', ended_at=status['database_loaded_at']))
            if shared_report:
                finish_shared(model, status, selection, read_json(shared_report))
            status.setdefault('database_loaded', False)
            status.update(status="complete", ended_at=timestamp())
            write_json(status_path, status)
            if checkpoint is not None:
                write_json(checkpoint, status)
            report(**status)
            return "complete"
        except welfare_inputs.WaitingForSharedCache as error:
            if slot:
                slot.unlink(missing_ok=True)
            status.update(status='waiting', reason='welfare_dependencies_not_ready', dependency=str(error), ended_at=timestamp())
            write_json(status_path, status)
            report(**status)
            return 'waiting'
        except Exception as error:
            status.setdefault('database_loaded', False)
            status.update(status="failed", ended_at=timestamp(), error_type=type(error).__name__)
            with (run / "run.log").open("a", encoding="utf-8") as output:
                print(f"Operations failure in {status['stage']}: {type(error).__name__}", file=output)
                if isinstance(error, (ValueError, FileNotFoundError, ImportError)):
                    print(str(error), file=output)
            write_json(status_path, status)
            report(**status)
            return "failed"


def due(cfg, now):
    for model, job in [('collect', cfg.get('api_sync', {})), *cfg['jobs'].items()]:
        if job.get('time') is None:
            continue
        hour, minute = map(int, job["time"].split(":"))
        today = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        when = today if today <= now else today - timedelta(days=1)
        if job.get('day') is not None and when.day != job['day']:
            continue
        if now < when + timedelta(minutes=cfg["catch_up_minutes"]):
            yield model, STATE / "slots" / (when.date().isoformat() + "_" + model + ".json")


def serve(config_path):
    cfg = configuration(config_path)
    STATE.mkdir(parents=True, exist_ok=True)
    report(operation="scheduler_started", database_enabled=cfg["database"]["enabled"])
    retry_after = {}
    while True:
        try:
            cfg = configuration(config_path)
            now = datetime.now(ZoneInfo(cfg["timezone"]))
            for model, slot in due(cfg, now):
                if time.monotonic() < retry_after.get(model, 0):
                    continue
                if not slot.exists():
                    if model == 'collect':
                        collect_cycle(cfg, slot=slot)
                    else:
                        if execute(cfg, model, slot=slot) == 'waiting':
                            retry_after[model] = time.monotonic() + cfg['dependency_retry_seconds']
                            continue
                        retry_after.pop(model, None)
                    break
        except (OSError, ValueError, KeyError, TypeError) as error:
            report(operation="scheduler_config_error", error=str(error))
        time.sleep(cfg["poll_seconds"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "collect", "run", "status", "secret", "check-db", "check-datasrc"))
    parser.add_argument("--config", type=Path, default=OPS / "operations.json")
    parser.add_argument("--job", choices=MODELS)
    parser.add_argument("--csv-only", action="store_true")
    parser.add_argument('--force', action='store_true', help='Run a model even when its input version is unchanged')
    parser.add_argument('--dataset', help='별도 수집 대상 ID')
    parser.add_argument('--scope', help='별도 File ETL 수집 범위')
    parser.add_argument("--name", default="MART_DB_PASSWORD")
    args = parser.parse_args()
    if args.force and args.action != 'run':
        parser.error('--force is only for a manual run')
    if (args.dataset or args.scope) and (args.action != 'collect' or not args.dataset):
        parser.error('--dataset과 --scope는 별도 collect 작업에만 사용합니다.')
    if args.action == "secret":
        valid = args.name in ENRICHMENT_KEYS or re.fullmatch(
            r"(?:MART_DB_PASSWORD|DATASRC_DB_PASSWORD|DATAHUB_[A-Z0-9_]+|CB_SERVICE_BROKER_TOKEN|CB_FILE_ETL_API_KEY)", args.name)
        if not valid or not sys.stdin.isatty():
            parser.error("Use an interactive terminal and a supported secret name")
        value = getpass(args.name + ": ")
        if not value:
            parser.error("Empty secret")
        write_json(STATE / "secrets.json", secrets() | {args.name: value}, mode=0o600)
        print("Secret saved in the persistent volume")
        return 0
    if args.action == "serve":
        serve(args.config)
    elif args.action == 'collect':
        cfg = configuration(args.config)
        try:
            result = collect_staged(cfg, args.dataset, args.scope) if args.dataset else collect_cycle(cfg)
        except ValueError as error:
            parser.error(str(error))
        return 75 if result == 'busy' else 0 if result == 'complete' else 1
    elif args.action == 'check-db':
        try:
            return check_database(configuration(args.config), args.job)
        except ValueError as error:
            parser.error(str(error))
    elif args.action == 'check-datasrc':
        if not args.job:
            parser.error('check-datasrc requires --job')
        try:
            return check_datasrc(configuration(args.config), args.job)
        except ValueError as error:
            parser.error(str(error))
    elif args.action == "status":
        cfg = configuration(args.config)
        catalog_file, api_root, _ = api_paths(cfg)
        from module import api_collection as api, api_analysis_inputs as bridge

        latest_analysis, latest_database = latest_results()
        state = STATE / 'api_sync'
        attempt, completed = state / 'last_attempt.json', state / 'current.json'
        applied = {p.relative_to(state / 'applied').with_suffix('').as_posix(): read_json(p)['received_version']
                   for p in sorted((state / 'applied').glob('*/*.json'))}
        print(json.dumps({"jobs": cfg["jobs"], "database_enabled": cfg["database"]["enabled"],
                          'latest_analysis': latest_analysis, 'latest_database': latest_database,
                          'latest': latest_analysis,
                          'api_sync': cfg['api_sync'], 'latest_collection': read_json(attempt) if attempt.is_file() else None,
                          'latest_completed_collection': read_json(completed) if completed.is_file() else None,
                          'staged_collections': [dict(receipt, analysis_supported=receipt['dataset'] in bridge.SUPPORTED)
                                                 for receipt in staged_receipts(cfg, api.catalog(catalog_file), api_root)],
                          'broker_staged_collections': [read_json(p) for dataset in cfg['api_sync']['broker_staged_sources']
                                                        if (p := state / 'broker_staged' / (dataset + '.json')).is_file()],
                          'applied_versions': applied},
                         ensure_ascii=False, indent=2))
    else:
        if not args.job:
            parser.error("run requires --job")
        result = execute(configuration(args.config), args.job, csv_only=args.csv_only, force=args.force)
        if result in ('busy', 'waiting'):
            if result == 'busy':
                report(status="busy", message="Another analysis is running")
            return 75
        return 0 if result in ('complete', 'skipped') else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
