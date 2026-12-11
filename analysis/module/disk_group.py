"""Disk-backed group aggregation and streamed Parquet composition."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import tempfile

from . import resources


def ident(name):
    return '"' + name.replace('"', '""') + '"'


@contextmanager
def connection(root):
    import duckdb
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    options = resources.settings()
    with tempfile.TemporaryDirectory(prefix='.private_spill_', dir=root) as temporary:
        temporary = Path(temporary).resolve()
        if not temporary.is_relative_to(root):
            raise ValueError('임시 집계 경로가 작업 폴더 밖입니다.')
        db = duckdb.connect(str(temporary / 'work.duckdb'), config={
            'threads': options['thread_count'], 'memory_limit': str(options['query_memory_mb']) + 'MB',
            'temp_directory': str(temporary / 'spill'),
            'max_temp_directory_size': str(options['query_temp_limit_mb']) + 'MB'})
        try:
            yield db
        finally:
            db.close()


def write_grouped(frames, keys, values, target, work):
    import pandas as pd
    rows = 0
    types = {}
    with connection(work) as db:
        for frame in frames:
            if frame.empty:
                continue
            if shutil.disk_usage(work).free < 2 * 1024 ** 3:
                raise OSError('민간데이터 집계 임시 디스크의 여유 공간이 2GiB 미만입니다.')
            for name in values:
                kind = 'BIGINT' if pd.api.types.is_integer_dtype(frame[name].dtype) else 'DOUBLE'
                if types.get(name) == 'BIGINT' and kind == 'DOUBLE':
                    db.execute('ALTER TABLE _rows ALTER COLUMN ' + ident(name) + ' TYPE DOUBLE')
                types[name] = 'DOUBLE' if types.get(name) == 'DOUBLE' else kind
            db.register('_part', frame[[*keys, *values]])
            try:
                if rows == 0:
                    columns = ','.join([*map(ident, keys),
                        *('CAST(' + ident(name) + ' AS ' + types[name] + ') AS ' + ident(name) for name in values)])
                    db.execute('CREATE TABLE _rows AS SELECT ' + columns + ' FROM _part')
                else:
                    db.execute('INSERT INTO _rows SELECT * FROM _part')
            finally:
                db.unregister('_part')
            rows += len(frame)
        if not rows:
            raise ValueError('집계할 민간데이터가 비었습니다.')
        columns = ','.join(map(ident, keys))
        sums = ','.join('CAST(SUM(' + ident(name) + ') AS ' + types[name] + ') AS ' + ident(name) for name in values)
        db.execute('SET threads=1')
        db.sql('SELECT ' + columns + ',' + sums + ' FROM _rows GROUP BY ' + columns + ' ORDER BY ' + columns
               ).write_parquet(str(target), compression='zstd', row_group_size=resources.settings()['parquet_batch_rows'])


def concatenate(files, target, work):
    """The source list is month ordered; no annual dataframe is constructed."""
    with connection(work) as db:
        db.execute('SET threads=1')
        db.read_parquet([str(file) for file in files]).write_parquet(str(target), compression='zstd',
            row_group_size=resources.settings()['parquet_batch_rows'])
