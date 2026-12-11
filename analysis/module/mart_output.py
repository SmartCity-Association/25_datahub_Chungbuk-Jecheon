"""CSV-first integration of existing base marts and physical LLM marts.

The analysis runner owns base-DM creation. This module validates those files;
it does not rerun analysis, silently fill missing marts, or execute view SQL.
"""
import csv
from copy import deepcopy
from decimal import Decimal
import json
import math
from pathlib import Path
import tempfile

from . import llm_mart
from .llm_mart_load import load_snapshots
from .mart_export import transform_records


def export_industry_store(cfg, source):
    """Losslessly export an *already computed* industry-store intermediate.

    source is the delivered tb_cbsm_industry_store CSV, or a dataframe/records
    with its exact raw fields. The current core computes industry_store from
    store_joined; this helper only exports an explicitly supplied intermediate.
    This function must be called explicitly, never as a build-time fallback.
    """
    cfg = llm_mart.resolved_config(cfg)
    if cfg['model'] != 'commercial':
        raise ValueError('industry_store is only a commercial mart')
    contract_file = Path(__file__).resolve().parents[1] / 'config/mart_contracts.json'
    mappings = json.loads(contract_file.read_text(encoding='utf-8'))['models']['commercial']
    mapping = deepcopy(next(t for t in mappings if t['target'] == 'tn_dong_ksic_stor_stats'))
    for column in mapping['columns']:
        column['source'] = column.get('raw_source', column['source'])
    if isinstance(source, (str, Path)):
        with Path(source).open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            raw = list(reader)
    else:
        raw = source.to_dict(orient='records') if hasattr(source, 'to_dict') else list(source)
    if not raw:
        raise ValueError('Empty industry_store intermediate')
    required = {c['source'] for c in mapping['columns']}
    if any(not required <= row.keys() for row in raw):
        raise ValueError('industry_store requires the delivered raw columns: ' + ', '.join(sorted(required)))
    for row in raw:
        for key in ('sort_no', 'val'):
            value = row[key]
            if isinstance(value, float) and (not math.isfinite(value) or abs(value) > 2 ** 53):
                raise ValueError('Unsafe float in industry_store; supply exact CSV/Decimal values: ' + key)
    rows = transform_records(raw, mapping)
    for row in rows:
        if row['stats_type_cd'] not in ('ind_stat', 'ind_open_year', 'ind_close_year', 'ind_oper_bin'):
            raise ValueError('Unknown delivered store statistic type')
        if row['stor_cnt'] is None or row['stor_cnt'] < Decimal(0) or row['indct_seq'] is None or row['indct_seq'] <= 0:
            raise ValueError('Store counts must be nonnegative and display order positive')
    plan, _ = llm_mart.contract(cfg)
    table = next(t for t in plan['base_tables'] if t['name'] == mapping['target'])
    output = Path(cfg['paths']['standardized_directory'])
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.store-export-', dir=output) as temporary:
        path = Path(temporary) / (table['name'] + '.csv')
        llm_mart.write_csv(path, table, rows)
        llm_mart.read_records(cfg, table, path)
        path.replace(output / path.name)
    return {'table': table['name'], 'rows': len(rows), 'path': str(output / (table['name'] + '.csv'))}


def export(cfg, engine=None, *, include_llm=None, load_base=False):
    """Validate base CSVs, build LLM output, optionally load both atomically.

    include_llm defaults to output.llm_enabled (True when omitted).
    Supplying no engine never accesses a database, even if database_enabled is
    True. The runner supplies an engine only after explicit --load-db opt-in.
    With engine, LLM loading is
    enabled; base loading additionally requires load_base=True. All destination
    tables must already exist with matching schemas. load.mode is shared across
    the integrated transaction; use the separate loaders for different modes.
    """
    cfg = llm_mart.resolved_config(cfg)
    if include_llm is None:
        include_llm = cfg['output'].get('llm_enabled', True)
    if not isinstance(include_llm, bool):
        raise ValueError('output.llm_enabled must be a boolean')
    plan, _ = llm_mart.contract(cfg)
    base, _ = llm_mart.source_records(cfg, plan)
    result = {'model': cfg['model'], 'base': [{'table': t['name'], 'rows': len(base[t['name']])}
                                            for t in plan['base_tables']]}
    if include_llm:
        result['llm'] = llm_mart.build(cfg)
    if engine is not None:
        snapshots = [(t, base[t['name']]) for t in plan['base_tables']] if load_base else []
        if include_llm:
            snapshots.extend(llm_mart.prepared_snapshot(cfg))
        if snapshots:
            result['loaded'] = load_snapshots(cfg, engine, snapshots)
    return result
