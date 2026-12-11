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
        from pathlib import Path as _PL
        _PL('./logs').mkdir(exist_ok=True)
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
    global gc
    import gc

def stage_008():
    global warnings
    import warnings

def stage_009():
    global os
    import os

def stage_010():
    global re
    import re

def stage_011():
    global Path
    from pathlib import Path

def stage_012():
    global gpd
    import geopandas as gpd

def stage_013():
    global np
    import numpy as np

def stage_014():
    global pd
    import pandas as pd

def stage_015():
    global create_engine
    from sqlalchemy import create_engine

def stage_016():
    global sa
    import sqlalchemy as sa

def stage_017():
    global CACHE_DIR
    CACHE_DIR = __revision_io.setting('commercial_public_data', 'CACHE_DIR', lambda: './cache', path_type='str')

def stage_018():
    global CHUNKSIZE
    CHUNKSIZE = __model_io.config()['processing']['chunk_size']

def stage_019():
    global DB_HOST
    DB_HOST = __revision_io.db_setting('host')

def stage_020():
    global DB_PORT
    DB_PORT = __revision_io.db_setting('port')

def stage_021():
    global DB_USER
    DB_USER = __revision_io.db_setting('user')

def stage_022():
    global DB_PASS
    DB_PASS = __revision_io.db_setting('password')

def stage_023():
    global DB_NAME
    DB_NAME = __revision_io.db_setting('database')

def stage_024():
    global WEEKDAY_MAP
    WEEKDAY_MAP = {0: '월', 1: '화', 2: '수', 3: '목', 4: '금', 5: '토', 6: '일'}

def stage_025():
    global sql_in_clause

    def sql_in_clause(values) -> str:
        return '(' + ', '.join((f"'{v}'" for v in values)) + ')'
    __revision_io.preserve_name(sql_in_clause, 'sql_in_clause')

def stage_026():
    global clean_code_id

    def clean_code_id(series: pd.Series) -> pd.Series:
        return series.astype(str).str.replace(' ', '', regex=False).str.replace('.0', '', regex=False).str.strip()
    __revision_io.preserve_name(clean_code_id, 'clean_code_id')

def stage_027():
    global transform_to_target_crs

    def transform_to_target_crs(df, x_col, y_col, source_crs, swap_xy=False):
        df_clean = df.dropna(subset=[x_col, y_col]).copy()
        df_clean[x_col] = pd.to_numeric(df_clean[x_col], errors='coerce')
        df_clean[y_col] = pd.to_numeric(df_clean[y_col], errors='coerce')
        df_clean = df_clean.dropna(subset=[x_col, y_col])
        xs, ys = (df_clean[y_col], df_clean[x_col]) if swap_xy else (df_clean[x_col], df_clean[y_col])
        gdf = gpd.GeoDataFrame(df_clean, geometry=gpd.points_from_xy(xs, ys), crs=source_crs)
        return gdf.to_crs(TARGET_CRS)
    __revision_io.preserve_name(transform_to_target_crs, 'transform_to_target_crs')
