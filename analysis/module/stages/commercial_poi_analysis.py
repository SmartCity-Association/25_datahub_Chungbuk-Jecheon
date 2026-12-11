from module import model_io as __model_io
from module import runtime as __revision_io

def stage_001():
    global argparse
    import argparse

def stage_002():
    global logging
    import logging

def stage_003():
    global re
    import re

def stage_004():
    global sys
    import sys

def stage_005():
    global contextmanager
    from contextlib import contextmanager

def stage_006():
    global _setup_logger

    def _setup_logger(name: str, directory) -> logging.Logger:
        logger = logging.getLogger(name)
        if logger.handlers:
            return logger
        logger.setLevel(logging.DEBUG)
        fmt = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', '%Y-%m-%d %H:%M:%S')
        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(logging.INFO)
        ch.setFormatter(fmt)
        logger.addHandler(ch)
        directory.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(directory / f'{name}.log', encoding='utf-8')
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
    global os
    import os

def stage_010():
    global warnings
    import warnings

def stage_011():
    global _time
    import time as _time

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
    global sa
    import sqlalchemy as sa

def stage_016():
    global pq
    import pyarrow.parquet as pq

def stage_017():
    global BASE
    BASE = __revision_io.setting('commercial_poi_analysis', 'BASE', lambda: Path('.'), path_type='Path')

def stage_018():
    global CARD_DIR
    CARD_DIR = __revision_io.setting('commercial_poi_analysis', 'CARD_DIR', lambda: BASE / 'cache' / 'jecheon', path_type='str')

def stage_019():
    global POP_DIR
    POP_DIR = __revision_io.setting('commercial_poi_analysis', 'POP_DIR', lambda: BASE / 'cache' / 'jecheon', path_type='str')

def stage_020():
    global OUTPUT_DIR
    OUTPUT_DIR = __revision_io.setting('commercial_poi_analysis', 'OUTPUT_DIR', lambda: BASE / 'output', path_type='Path')

def stage_021():
    global MASTER_DIR
    MASTER_DIR = __revision_io.setting('commercial_poi_analysis', 'MASTER_DIR', lambda: BASE / 'output', path_type='Path')

def stage_022():
    global _year_month

    def _year_month(value):
        if not re.fullmatch('[0-9]{4}(0[1-9]|1[0-2])', value) or value.startswith('0000'):
            raise argparse.ArgumentTypeError('기준월은 YYYYMM 형식이어야 합니다.')
        return value
    __revision_io.preserve_name(_year_month, '_year_month')

def stage_023():
    global parse_args

    def parse_args(argv=None):
        parser = argparse.ArgumentParser(description='제천시 POI 분석 및 표준화 마트 CSV 6종 생성')
        parser.add_argument('--base-dir', type=Path, default=BASE, help='기본 작업 경로. 기본값은 스크립트 위치')
        parser.add_argument('--cache-dir', type=Path, help='제천시 카드 및 생활인구 Parquet 경로', default=__revision_io.setting('commercial_poi_analysis', 'CARD_DIR', lambda: None))
        parser.add_argument('--master-dir', type=Path, help='표준화된 광역 상권활력 CSV 경로', default=__revision_io.setting('commercial_poi_analysis', 'MASTER_DIR', lambda: None))
        parser.add_argument('--output-dir', type=Path, help='결과 CSV 경로', default=__revision_io.setting('commercial_poi_analysis', 'OUTPUT_DIR', lambda: None))
        parser.add_argument('--log-dir', type=Path, help='로그 경로', default=__revision_io.setting('commercial_poi_analysis', 'LOG_DIR', lambda: None))
        parser.add_argument('--target-ym', type=_year_month, help='분석 종료 기준월 YYYYMM. 생략 시 카드 자료 최신 월', default=__revision_io.setting('commercial_poi_analysis', 'TARGET_YM', lambda: os.environ.get('CBSM_TARGET_YM')))
        parser.add_argument('--without-cctv', action='store_true', help='CCTV DB 조회를 명시적으로 생략. CCTV CSV는 헤더만 생성')
        parser.add_argument('--check-inputs', action='store_true', help='Parquet 존재·컬럼·행 수만 확인. DB 접속 및 분석 결과 저장 없음')
        args = parser.parse_args(argv)
        return args
    __revision_io.preserve_name(parse_args, 'parse_args')

def stage_024():
    global configure_paths

    def configure_paths(args):
        global BASE, CARD_DIR, POP_DIR, OUTPUT_DIR, MASTER_DIR, TARGET_YM_ENV
        BASE = args.base_dir.expanduser().resolve()
        CARD_DIR = POP_DIR = (args.cache_dir or BASE / 'cache/jecheon').expanduser().resolve()
        MASTER_DIR = (args.master_dir or BASE / 'standardized').expanduser().resolve()
        OUTPUT_DIR = (args.output_dir or BASE / 'output').expanduser().resolve()
        TARGET_YM_ENV = args.target_ym
    __revision_io.preserve_name(configure_paths, 'configure_paths')

def stage_025():
    global check_inputs

    def check_inputs():
        required = {'card_regional_*.parquet': {'area_name', 'crtr_ym', 'dow_nm', 'gndr', 'age_group', 'cust_sgg_cd', 'utztn_amt', 'utztn_nocs'}, 'native_pop_regional_*.parquet': {'area_name', 'crtr_ym', 'dow_nm', 'tmzon_cd', 'gndr', 'age_group', 'ppltn_cnt'}}
        for pattern, columns in required.items():
            files = sorted(CARD_DIR.glob(pattern))
            if not files:
                raise FileNotFoundError(f'필수 입력 파일이 없습니다: {CARD_DIR / pattern}')
            total = 0
            for file in files:
                parquet = pq.ParquetFile(file)
                missing = columns - set(parquet.schema_arrow.names)
                if missing:
                    raise ValueError(f"{file.name}: 필수 컬럼 누락 {', '.join(sorted(missing))}")
                total += parquet.metadata.num_rows
            if total == 0:
                raise ValueError(f'{pattern}: 입력 데이터가 0행입니다.')
            print(f'{pattern}: {len(files)}개 파일, {total:,}행, 필수 컬럼 확인')
    __revision_io.preserve_name(check_inputs, 'check_inputs')

def stage_026():
    global create_source_engine

    def create_source_engine():
        return __revision_io.create_engine(__revision_io.database_url())
    __revision_io.preserve_name(create_source_engine, 'create_source_engine')
