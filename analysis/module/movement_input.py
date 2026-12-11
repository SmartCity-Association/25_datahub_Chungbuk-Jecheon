"""Materialize only the movement grain consumed by the unchanged commercial model."""
import json
from pathlib import Path
import re
import uuid

KEYS = ('crtr_ym', 'dptre_mois_dong_cd', 'arvl_mois_dong_cd',
        'dptre_ctpv_cd', 'mvmn_prps_nm')
VALUE = 'mvmn_ppltn_cnt'
COLUMNS = (*KEYS, VALUE)
RAW_COLUMNS = (*KEYS, 'dow_nm', VALUE)
_CONCAT_DTYPES = {}


def concat_is_float64(path, cfg=None):
    import pandas as pd
    files = sorted(Path(path).parent.glob('mvmn_*.parquet'))
    period = (cfg or {}).get('period')
    if period:
        files = [file for file in files if (match := re.fullmatch(r'mvmn_(\d{6})\.parquet', file.name))
                 and period['start'] <= match.group(1) <= period['end']]
        if Path(path).resolve() not in {file.resolve() for file in files}:
            raise ValueError('분석 기간 밖의 이동인구 파일입니다: ' + str(path))
    signature = tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files)
    if signature not in _CONCAT_DTYPES:
        # The original reader downcasts each month, then concat promotes mixed types.
        answer = False
        for file in files:
            values = pd.read_parquet(file, columns=[VALUE])[VALUE]
            if str(pd.to_numeric(values, downcast='float').dtype) == 'float64':
                answer = True
                break
        _CONCAT_DTYPES[signature] = answer
    return _CONCAT_DTYPES[signature]


def read_compact_strings(path, kwargs):
    """Keep raw numeric rows, using Arrow buffers only for non-null strings."""
    if set(kwargs) - {'columns', 'engine'}:
        return NotImplemented
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    table = pq.read_table(path, columns=kwargs.get('columns'))
    strings = [field.name for field in table.schema if pa.types.is_string(field.type) or pa.types.is_large_string(field.type)]
    if any(table[name].null_count for name in strings):
        return NotImplemented
    return table.to_pandas(types_mapper=lambda kind: pd.StringDtype(storage='pyarrow')
                          if pa.types.is_string(kind) or pa.types.is_large_string(kind) else None)


def read(path, cfg, kwargs):
    import duckdb
    import numpy as np
    import pandas as pd
    from . import hub_sources as hub
    from . import resources

    enabled = cfg.get('processing', {}).get('movement_read_preaggregate', True)
    if type(enabled) is not bool:
        raise ValueError('movement_read_preaggregate는 true 또는 false여야 합니다.')
    if not enabled:
        return NotImplemented
    columns = kwargs.get('columns')
    if columns is not None and set(columns) not in (set(COLUMNS), set(RAW_COLUMNS)):
        return NotImplemented
    if columns is not None:
        columns = [name for name in columns if name in COLUMNS]
    if set(kwargs) - {'columns', 'engine'}:
        return NotImplemented
    path = Path(path)
    source_hash = hub.digest(path)
    promoted = concat_is_float64(path, cfg)
    key = hub.signature({'source': source_hash, 'keys': KEYS, 'value': VALUE, 'concat_float64': promoted,
                         'implementation': hub.digest(Path(__file__))})
    root = Path(cfg['paths']['work_root']) / 'parquet_reads/commercial_movement'
    root.mkdir(parents=True, exist_ok=True)
    target = root / (key + '.parquet')
    metadata = target.with_suffix('.json')
    if metadata.is_file():
        info = json.loads(metadata.read_text(encoding='utf-8'))
        if info.get('status') == 'raw_passthrough':
            return NotImplemented
        if not target.is_file() or hub.digest(target) != info['sha256']:
            raise ValueError('이동인구 읽기용 집계 파일 누락·손상: ' + str(target))
    else:
        # The original reader downcasts per-row values. Do not alter that choice.
        values = pd.read_parquet(path, columns=[VALUE])[VALUE]
        converted = pd.to_numeric(values, downcast='float')
        original_dtype = str(converted.dtype)
        if not promoted or original_dtype not in ('float32', 'float64') or not np.isfinite(converted).all() or converted.lt(0).any():
            hub.atomic_json(metadata, {'status': 'raw_passthrough', 'source_sha256': source_hash,
                                      'reason': 'preserve_original_numeric_representation'})
            return NotImplemented
        source_rows = len(values)
        del values, converted
        options = resources.settings()
        connection = duckdb.connect(config={'threads': options['thread_count'],
            'memory_limit': str(options['query_memory_mb']) + 'MB',
            'max_temp_directory_size': str(options['query_temp_limit_mb']) + 'MB',
            'temp_directory': str(root / 'temporary' / key)})
        temporary = target.with_name('.' + key + '.' + uuid.uuid4().hex + '.parquet')
        try:
            connection.read_parquet(str(path)).create_view('_movement')
            expression = ('CAST(CAST("' + VALUE + '" AS FLOAT) AS DOUBLE)'
                          if original_dtype == 'float32' else 'CAST("' + VALUE + '" AS DOUBLE)')
            keys = ','.join('"' + column + '"' for column in KEYS)
            present = ' AND '.join('"' + column + '" IS NOT NULL' for column in KEYS)
            if connection.sql('SELECT 1 FROM _movement WHERE NOT (' + present + ') LIMIT 1').fetchall():
                hub.atomic_json(metadata, {'status': 'raw_passthrough', 'source_sha256': source_hash,
                                          'reason': 'preserve_original_null_key_handling'})
                return NotImplemented
            connection.sql('SELECT ' + keys + ', FSUM(' + expression + ') AS "' + VALUE +
                '" FROM _movement WHERE ' + present + ' GROUP BY ' + keys + ' ORDER BY ' + keys
            ).write_parquet(str(temporary), compression='zstd')
            import pyarrow.parquet as pq
            rows = pq.ParquetFile(temporary).metadata.num_rows
            total = connection.sql('SELECT FSUM(' + expression + ') FROM _movement').fetchall()[0][0]
            reduced_total = connection.read_parquet(str(temporary)).aggregate('FSUM("' + VALUE + '")').fetchall()[0][0]
            if round(total, 2) != round(reduced_total, 2):
                raise ValueError('이동인구 읽기 집계 전후 총량이 CSV 정밀도에서 다릅니다.')
            temporary.replace(target)
            hub.atomic_json(metadata, {'status': 'ready', 'source_sha256': source_hash,
                'source_rows': source_rows, 'rows': rows, 'keys': list(KEYS),
                'value': VALUE, 'value_dtype': 'float64', 'original_month_dtype': original_dtype,
                'concat_dtype': 'float64', 'total_before': total, 'total_after': reduced_total,
                'total_equal_at_csv_precision': True, 'sha256': hub.digest(target)})
            print(json.dumps({'phase': 'movement_analysis_read', 'file': path.name,
                              'source_rows': source_rows, 'analysis_rows': rows}, ensure_ascii=False), flush=True)
        finally:
            connection.close()
            temporary.unlink(missing_ok=True)
    frame = read_compact_strings(target, {'columns': columns} if columns is not None else {})
    if frame is NotImplemented:
        frame = pd.read_parquet(target, columns=columns)
    frame.attrs['_movement_preserve_float64'] = True
    return frame
