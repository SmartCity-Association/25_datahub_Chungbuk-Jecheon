from module import model_io as __model_io
from module import runtime as __revision_io

def stage_001():
    global os
    import os

def stage_002():
    global gc
    import gc

def stage_003():
    global getpass
    import getpass

def stage_004():
    global re
    import re

def stage_005():
    global np
    import numpy as np

def stage_006():
    global pd
    import pandas as pd

def stage_007():
    global gpd
    import geopandas as gpd

def stage_008():
    global Path
    from pathlib import Path

def stage_009():
    global glob
    import glob

def stage_010():
    global create_engine
    from sqlalchemy import create_engine

def stage_011():
    global DB_HOST
    DB_HOST = __revision_io.db_setting('host')

def stage_012():
    global DB_PORT
    DB_PORT = __revision_io.db_setting('port')

def stage_013():
    global DB_USER
    DB_USER = __revision_io.db_setting('user')

def stage_014():
    global DB_PASS
    DB_PASS = __revision_io.db_setting('password')

def stage_015():
    global DB_NAME
    DB_NAME = __revision_io.db_setting('database')

def stage_016():
    global RESULT_DIR
    RESULT_DIR = __revision_io.setting('settlement_public_data', 'RESULT_DIR', lambda: __revision_io.input_path('settlement_public_data.path_01'), path_type='str')

def stage_017():
    global DASHBOARD_CODE_DIR
    DASHBOARD_CODE_DIR = __revision_io.setting('settlement_public_data', 'DASHBOARD_CODE_DIR', lambda: __revision_io.input_path('settlement_public_data.path_02'), path_type='str')

def stage_018():
    global CACHE_DIR
    CACHE_DIR = __revision_io.setting('settlement_public_data', 'CACHE_DIR', lambda: os.path.join(DASHBOARD_CODE_DIR, '개발전달', 'cache'), path_type='str')

def stage_019():
    global CHUNKSIZE
    CHUNKSIZE = __model_io.config()['processing']['chunk_size']

def stage_020():
    global PREPROC_DIR
    PREPROC_DIR = __revision_io.setting('settlement_public_data', 'PREPROC_DIR', lambda: CACHE_DIR, path_type='str')

def stage_021():
    global GRID_CACHE_PATH
    GRID_CACHE_PATH = __revision_io.setting('settlement_public_data', 'GRID_CACHE_PATH', lambda: f'{CACHE_DIR}/gdf_grid.parquet', path_type='str')

def stage_022():
    global TBL_POPLTN
    TBL_POPLTN = 'tn_adstr_age_popltn_stat'

def stage_023():
    global TBL_POP_NATIVE
    TBL_POP_NATIVE = 'tn_native_50m_popltn_stat'

def stage_024():
    global TBL_BIZ_EMPLY
    TBL_BIZ_EMPLY = 'tn_biz_emply_stat'

def stage_025():
    global TBL_CARD_SPEND
    TBL_CARD_SPEND = 'tn_card_cnsm_grid_stat'

def stage_026():
    global TBL_HS_PRMS
    TBL_HS_PRMS = 'tn_hs_prms_stat'

def stage_027():
    global TBL_LAND_INFO
    TBL_LAND_INFO = 'tn_lnd_chrctr_stat'

def stage_028():
    global TBL_VHCL_REG
    TBL_VHCL_REG = 'tn_vhcl_reg_stat'

def stage_029():
    global TBL_PARKING
    TBL_PARKING = 'tn_parking_lctn_stat'

def stage_030():
    global TBL_BUS_STOP
    TBL_BUS_STOP = 'tn_bus_sttn_info_stat'

def stage_031():
    global TBL_BUS_TERM
    TBL_BUS_TERM = 'tn_bus_trmnl_info_stat'

def stage_032():
    global TBL_RAILWAY
    TBL_RAILWAY = 'tn_rlroad_sttn_info_stat'

def stage_033():
    global TBL_EMHSCH
    TBL_EMHSCH = 'tn_emhsch_lctn_stat'

def stage_034():
    global TBL_CHILDCARE
    TBL_CHILDCARE = 'tn_childcare_bsc_info_stat'

def stage_035():
    global TBL_KNDRGTN
    TBL_KNDRGTN = 'tn_kndrgtn_bsc_info_stat'

def stage_036():
    global TBL_HOSPITAL
    TBL_HOSPITAL = 'tn_lcl_gov_hospitals_stat'

def stage_037():
    global TBL_CLINIC
    TBL_CLINIC = 'tn_lcl_gov_clinics_stat'

def stage_038():
    global TBL_SENIOR_WLF
    TBL_SENIOR_WLF = 'tn_senior_welfare_fclt_stat'

def stage_039():
    global TBL_CITY_PARK
    TBL_CITY_PARK = 'tn_city_park_stat'

def stage_040():
    global TBL_SPTS_FCLT
    TBL_SPTS_FCLT = 'tn_lcl_gov_cprs_spts_fclt_stat'

def stage_041():
    global TBL_FITNESS
    TBL_FITNESS = 'tn_lcl_gov_fitness_centers_stat'

def stage_042():
    global TBL_MARTIAL
    TBL_MARTIAL = 'tn_lcl_gov_martial_arts_dojo_stat'

def stage_043():
    global TBL_SWIMMING
    TBL_SWIMMING = 'tn_lcl_gov_swimming_pools_stat'

def stage_044():
    global COLS_POPLTN
    COLS_POPLTN = ['mois_dong_cd', 'ctpv_nm', 'emd_nm', 'crtr_yr', 'sigun_nm', 'crtr_mm', 'gndr', 'ppltn_cnt']

def stage_045():
    global COLS_POP_NATIVE
    COLS_POP_NATIVE = ['crtr_ym', 'sou_dong_cd', 'gndr', 'ppltn_cnt']

def stage_046():
    global COLS_BIZ_EMPLY
    COLS_BIZ_EMPLY = ['sgg_cd', 'indst_clsf_cd', 'scl_clsf_cd', 'bzent_cnt', 'whol_prctr_cnt']

def stage_047():
    global COLS_CARD_SPEND
    COLS_CARD_SPEND = ['STD_YMD', 'HCODE', 'AMT']

def stage_048():
    global COLS_HS_PRMS
    COLS_HS_PRMS = ['mois_dong_cd', 'trsf_use_insp_ymd', 'tnohsh']

def stage_049():
    global COLS_LAND_INFO
    COLS_LAND_INFO = ['stdg_cd', 'ldar', 'usg_rgn_nm_1', 'land_utztn_sttn_nm']

def stage_050():
    global df_popltn
    df_popltn = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_03'), engine)

def stage_051():
    global df_biz_emply
    df_biz_emply = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_04'), engine)

def stage_052():
    global CARD_DIR
    CARD_DIR = __revision_io.setting('settlement_public_data', 'CARD_DIR', lambda: f'{CACHE_DIR}/card', path_type='str')

def stage_053():
    global df_hs_prms
    df_hs_prms = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_05'), engine)

def stage_054():
    global df_land_info
    df_land_info = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_06'), engine)

def stage_055():
    global df_parking
    df_parking = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_07'), engine)

def stage_056():
    global df_bus_stop
    df_bus_stop = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_08'), engine)

def stage_057():
    global df_bus_term
    df_bus_term = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_09'), engine)

def stage_058():
    global df_railway
    df_railway = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_10'), engine)

def stage_059():
    global df_emhsch
    df_emhsch = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_11'), engine)

def stage_060():
    global df_childcare
    df_childcare = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_12'), engine)

def stage_061():
    global df_kndrgtn
    df_kndrgtn = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_13'), engine)

def stage_062():
    global df_hospital
    df_hospital = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_14'), engine)

def stage_063():
    global df_clinic
    df_clinic = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_15'), engine)

def stage_064():
    global df_senior_wlf
    df_senior_wlf = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_16'), engine)

def stage_065():
    global df_city_park
    df_city_park = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_17'), engine)

def stage_066():
    global df_spts_fclt
    df_spts_fclt = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_18'), engine)

def stage_067():
    global df_fitness
    df_fitness = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_19'), engine)

def stage_068():
    global df_martial
    df_martial = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_20'), engine)

def stage_069():
    global df_swimming
    df_swimming = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_21'), engine)

def stage_070():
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

def stage_071():
    global np
    import numpy as np

def stage_072():
    global pd
    import pandas as pd

def stage_073():
    global gpd
    import geopandas as gpd

def stage_074():
    global Transformer
    from pyproj import Transformer

def stage_075():
    global np
    import numpy as np

def stage_076():
    global TBL_STDG_MAP
    TBL_STDG_MAP = 'tn_adstr_stdg_dong_map'

def stage_077():
    global _m
    _m = __revision_io.read_frame('read_sql', __model_io.query('settlement_public_data_22'), engine)

def stage_078():
    global os
    import os

def stage_079():
    global np
    import numpy as np

def stage_080():
    global pd
    import pandas as pd

def stage_081():
    global df_age_raw
    df_age_raw = __revision_io.read_frame('read_sql', _age_sql, engine)

def stage_082():
    global np, pd
    import numpy as np, pandas as pd

def stage_083():
    global Transformer
    from pyproj import Transformer

def stage_084():
    __revision_io.write_frame(df_infra_points, 'to_parquet', os.path.join(PREPROC_DIR, 'df_infra_points.parquet'), index=False)

def stage_085():
    __revision_io.write_frame(df_krihs_input, 'to_parquet', os.path.join(PREPROC_DIR, 'df_krihs_input.parquet'), index=False)
