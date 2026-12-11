from module import model_io as __model_io
from module import runtime as __revision_io

def stage_001():
    global logging
    import logging

def stage_002():
    global sys
    import sys

def stage_003():
    global _time
    import time as _time

def stage_004():
    global contextmanager
    from contextlib import contextmanager

def stage_005():
    global _setup_logger

    def _setup_logger(name: str) -> logging.Logger:
        logger = logging.getLogger(name)
        if logger.handlers:
            return logger
        logger.setLevel(logging.DEBUG)
        fmt = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', '%Y-%m-%d %H:%M:%S')
        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(logging.INFO)
        ch.setFormatter(fmt)
        logger.addHandler(ch)
        fh = logging.FileHandler(f'./logs/{name}.log', encoding='utf-8')
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(fmt)
        logger.addHandler(fh)
        return logger
    __revision_io.preserve_name(_setup_logger, '_setup_logger')

def stage_006():
    global _step

    @contextmanager
    def _step(logger, label):
        logger.info(f'▶  {label}')
        t0 = _time.perf_counter()
        try:
            yield
            logger.info(f'✓  {label} 완료  ({_time.perf_counter() - t0:.1f}초)')
        except Exception as e:
            logger.error(f'✗  {label} 실패  ({_time.perf_counter() - t0:.1f}초) — {e}')
            raise
    __revision_io.preserve_name(_step, '_step')

def stage_007():
    global _PL
    from pathlib import Path as _PL

def stage_008():
    global csv
    import csv

def stage_009():
    global gc
    import gc

def stage_010():
    global glob
    import glob

def stage_011():
    global os
    import os

def stage_012():
    global Path
    from pathlib import Path

def stage_013():
    global gpd
    import geopandas as gpd

def stage_014():
    global pd
    import pandas as pd

def stage_015():
    global sa
    import sqlalchemy as sa

def stage_016():
    global BASE
    BASE = __revision_io.setting('commercial_grid_mapping', 'BASE', lambda: Path(__revision_io.input_path('commercial_grid_mapping.path_01')), path_type='Path')

def stage_017():
    global DIR_CARD
    DIR_CARD = __revision_io.setting('commercial_grid_mapping', 'DIR_CARD', lambda: Path(__revision_io.input_path('commercial_grid_mapping.path_02')), path_type='Path')

def stage_018():
    global DIR_NATIVE_POP
    DIR_NATIVE_POP = __revision_io.setting('commercial_grid_mapping', 'DIR_NATIVE_POP', lambda: Path(__revision_io.input_path('commercial_grid_mapping.path_03')), path_type='Path')

def stage_019():
    global SHP_DIR
    SHP_DIR = __revision_io.setting('commercial_grid_mapping', 'SHP_DIR', lambda: BASE / 'shp', path_type='Path')

def stage_020():
    global OUTPUT_DIR
    OUTPUT_DIR = __revision_io.setting('commercial_grid_mapping', 'OUTPUT_DIR', lambda: BASE / 'cache' / 'jecheon', path_type='Path')

def stage_021():
    global DB_HOST
    DB_HOST = __revision_io.db_setting('host')

def stage_022():
    global DB_PORT
    DB_PORT = __revision_io.db_setting('port')

def stage_023():
    global DB_USER
    DB_USER = __revision_io.db_setting('user')

def stage_024():
    global DB_PASS
    DB_PASS = __revision_io.db_setting('password')

def stage_025():
    global DB_NAME
    DB_NAME = __revision_io.db_setting('database')

def stage_026():
    global CHUNKSIZE
    CHUNKSIZE = __model_io.config()['processing']['chunk_size']

def stage_027():
    global FLUSH_EVERY
    FLUSH_EVERY = __model_io.config()['processing']['flush_every']

def stage_028():
    global GNDR_CD_MAP
    GNDR_CD_MAP = {'m': 'M', 'f': 'F', 'M': 'M', 'F': 'F', 'W': 'F', '1': 'M', '2': 'F', 'x': 'ETC', 'X': 'ETC'}

def stage_029():
    global WEEKDAY_MAP
    WEEKDAY_MAP = {0: '월', 1: '화', 2: '수', 3: '목', 4: '금', 5: '토', 6: '일'}

def stage_030():
    global AGES_TO_GROUP
    AGES_TO_GROUP = {'01': '10대', '02': '20대', '03': '30대', '04': '40대', '05': '50대', '06': '60대', '07': '70세 이상'}

def stage_031():
    global AGE_COL_TO_GROUP
    AGE_COL_TO_GROUP = {'00': '10대 미만', '05': '10대 미만', '10': '10대', '15': '10대', '20': '20대', '25': '20대', '30': '30대', '35': '30대', '40': '40대', '45': '40대', '50': '50대', '55': '50대', '60': '60대', '65': '60대', '70': '70세 이상'}

def stage_032():
    global clean_code_id

    def clean_code_id(series: pd.Series) -> pd.Series:
        return series.astype(str).str.replace(' ', '', regex=False).str.replace('.0', '', regex=False).str.strip()
    __revision_io.preserve_name(clean_code_id, 'clean_code_id')

def stage_033():
    global flush

    def flush(buffer: list, group_keys: list, sum_cols: list) -> list:
        return [pd.concat(buffer, ignore_index=True).groupby(group_keys, as_index=False)[sum_cols].sum()]
    __revision_io.preserve_name(flush, 'flush')
