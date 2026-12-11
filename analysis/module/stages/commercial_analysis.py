from module import model_io as __model_io
from module import runtime as __revision_io

def stage_001():
    global logging
    import logging

def stage_002():
    global re
    import re

def stage_003():
    global sys
    import sys

def stage_004():
    global _time
    import time as _time

def stage_005():
    global contextmanager
    from contextlib import contextmanager

def stage_006():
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

def stage_007():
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

def stage_008():
    global gc
    import gc

def stage_009():
    global glob
    import glob

def stage_010():
    global os
    import os

def stage_011():
    global warnings
    import warnings

def stage_012():
    global Path
    from pathlib import Path

def stage_013():
    global np
    import numpy as np

def stage_014():
    global pd
    import pandas as pd

def stage_015():
    global gpd
    import geopandas as gpd

def stage_016():
    global KDTree
    from scipy.spatial import KDTree

def stage_017():
    global KMeans
    from sklearn.cluster import KMeans

def stage_018():
    global silhouette_score
    from sklearn.metrics import silhouette_score

def stage_019():
    global StandardScaler
    from sklearn.preprocessing import StandardScaler

def stage_020():
    global CACHE_DIR
    CACHE_DIR = __revision_io.setting('commercial_analysis', 'CACHE_DIR', lambda: './cache', path_type='str')

def stage_021():
    global OUTPUT_DIR
    OUTPUT_DIR = __revision_io.setting('commercial_analysis', 'OUTPUT_DIR', lambda: './output', path_type='str')

def stage_022():
    global TSCORE_BASE_PATH
    TSCORE_BASE_PATH = __revision_io.setting('commercial_analysis', 'TSCORE_BASE_PATH', lambda: './data/reference/tscore_base.json', path_type='str')

def stage_023():
    global write_ddl

    def write_ddl(path: str) -> None:
        lines = [f'-- SFR-004 상권활력 DM DDL (자동 생성: _03_analysis.py {MODEL_VERSION}) — PostgreSQL', '']
        for name, spec in DM_SPEC.items():
            lines.append(f'CREATE TABLE IF NOT EXISTS {name} (')
            body = [f'    {col} {typ}' for col, typ, *_ in spec]
            pk = [col for col, _, is_pk, _ in spec if is_pk]
            lines.append(',\n'.join(body + [f"    PRIMARY KEY ({', '.join(pk)})"]))
            lines.append(');')
            for col, _, _, cm in spec:
                lines.append(f"COMMENT ON COLUMN {name}.{col} IS '{cm}';")
            lines.append('')
        lines += ['-- 조회 성능용 인덱스 (범위 필터: 기준월 + 시군 + 분포유형)', 'CREATE INDEX IF NOT EXISTS ix_cbsm_summary_sgg ON tb_cbsm_dong_summary (stdr_ym, sgg_cd);', 'CREATE INDEX IF NOT EXISTS ix_cbsm_dist_type ON tb_cbsm_dong_dist (stdr_ym, dist_type, sgg_cd);', 'CREATE INDEX IF NOT EXISTS ix_cbsm_demand_sgg ON tb_cbsm_demand_industry (stdr_ym, sgg_cd, ksic_s_cd);', 'CREATE INDEX IF NOT EXISTS ix_cbsm_fac_type ON tb_cbsm_facility (stdr_ym, fac_type_cd, sgg_cd);', 'CREATE INDEX IF NOT EXISTS ix_cbsm_indstore ON tb_cbsm_industry_store (stdr_ym, ksic_s_cd, sgg_cd, stat_type);', '']
        lines.append('-- dist_type 코드표')
        for k, (where, meaning) in DIST_TYPES.items():
            lines.append(f'--   {k:<17} {where} / {meaning}')
        Path(path).write_text('\n'.join(lines), encoding='utf-8')
    __revision_io.preserve_name(write_ddl, 'write_ddl')

def stage_024():
    global save_marts

    def save_marts(marts: dict) -> None:
        for name, df in marts.items():
            __revision_io.write_frame(df, 'to_csv', f'{OUTPUT_DIR}/{name}.csv', index=False, encoding='utf-8-sig')
        write_ddl(f'{OUTPUT_DIR}/tb_cbsm_ddl.sql')
        log.info(f'  DM {len(marts)}종 + DDL 저장 → {OUTPUT_DIR}')
    __revision_io.preserve_name(save_marts, 'save_marts')

def stage_025():
    global DEF_PATH
    DEF_PATH = __revision_io.setting('commercial_analysis', 'DEF_PATH', lambda: f'{OUTPUT_DIR}/00_정의서.xlsx', path_type='str')

def stage_026():
    global parse_args

    def parse_args(argv=None):
        import argparse
        ap = argparse.ArgumentParser(description='SFR-004 상권활력 분석·DM 생성·품질 검증')
        ap.add_argument('--ym', default='', help='기준월 YYYYMM (기본: 카드 데이터 최신월)')
        ap.add_argument('--validate-only', action='store_true', help='분석 없이 저장된 DM만 검증')
        ap.add_argument('--no-validate', action='store_true', help='품질 검증 생략')
        ap.add_argument('--no-fail', action='store_true', help='FAIL이 있어도 종료코드 0')
        ap.add_argument('--debug', action='store_true', help='중간 산출물(_work) 저장')
        ap.add_argument('--n-dong', type=int, default=N_DONG)
        ap.add_argument('--mc', type=int, default=QA_MC)
        ap.add_argument('--prev', default=None, help='이전 버전 tb_cbsm_dong_summary.csv (순위 변동 비교)')
        ap.add_argument('--krihs', default=None, help='국토연구원 지역활력지수 CSV/XLSX')
        ap.add_argument('--krihs-code', default=None)
        ap.add_argument('--krihs-cols', default=None)
        return ap.parse_args(argv)
    __revision_io.preserve_name(parse_args, 'parse_args')
