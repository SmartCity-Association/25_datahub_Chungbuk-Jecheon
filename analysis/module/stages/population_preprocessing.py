from module import population_io as __population_io
from module import runtime as __revision_io

def stage_001():
    global os
    import os

def stage_002():
    global getpass
    import getpass

def stage_003():
    global re
    import re

def stage_004():
    global pd
    import pandas as pd

def stage_005():
    global create_engine
    from sqlalchemy import create_engine

def stage_006():
    global gc
    import gc

def stage_007():
    global reduce
    from functools import reduce

def stage_008():
    global np
    import numpy as np

def stage_009():
    global DB_HOST
    DB_HOST = __population_io.db_setting('host')

def stage_010():
    global DB_PORT
    DB_PORT = __population_io.db_setting('port')

def stage_011():
    global DB_USER
    DB_USER = __population_io.db_setting('user')

def stage_012():
    global DB_PASS
    DB_PASS = __population_io.db_setting('password')

def stage_013():
    global DB_NAME
    DB_NAME = __population_io.db_setting('database')

def stage_014():
    global pd
    import pandas as pd

def stage_015():
    global glob
    import glob

def stage_016():
    global os
    import os

def stage_017():
    global COLS_BRTH_RT
    COLS_BRTH_RT = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'crtr_yr', 'crd_brth_rt']

def stage_018():
    global kr_sgg_brth_rt
    kr_sgg_brth_rt = __population_io.read_source('birth_rate', engine)

def stage_019():
    global COLS_BRTH_CNT
    COLS_BRTH_CNT = ['sigun_cd', 'mois_dong_cd', 'ctpv_nm', 'sigun_nm', 'emd_nm', 'crtr_yr', 'crtr_mm', 'brth_reg_cnt']

def stage_020():
    global kr_emd_brth_cnt
    kr_emd_brth_cnt = __population_io.read_source('birth_count', engine)

def stage_021():
    global COLS_DTH_CNT
    COLS_DTH_CNT = ['sigun_cd', 'mois_dong_cd', 'ctpv_nm', 'sigun_nm', 'emd_nm', 'crtr_yr', 'crtr_mm', 'dth_ersr_cnt']

def stage_022():
    global kr_emd_dth_cnt
    kr_emd_dth_cnt = __population_io.read_source('death_count', engine)

def stage_023():
    global COLS_YOUTH_MVMN_RT
    COLS_YOUTH_MVMN_RT = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'crtr_yr', 'youth_nt_mvmn_cnt', 'youth_midyr_ppltn', 'youth_nt_mvmn_rt']

def stage_024():
    global kr_sgg_youth_mvmn_rt
    kr_sgg_youth_mvmn_rt = __population_io.read_source('youth_movement', engine)

def stage_025():
    global COLS_AREA
    COLS_AREA = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'crtr_yr', 'ldcg_clsf_nm', 'ldcgar']

def stage_026():
    global kr_sgg_area
    kr_sgg_area = __population_io.read_source('cadastral_area', engine)

def stage_027():
    global COLS_FIR
    COLS_FIR = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'crtr_yr', 'artcl_nm', 'fsc_indep_rt']

def stage_028():
    global kr_sgg_fir
    kr_sgg_fir = __population_io.read_source('national_fiscal_independence', engine)

def stage_029():
    global COLS_CB_FIR
    COLS_CB_FIR = ['sgg_cd', 'ctpv_nm', 'sgg_nm', 'crtr_yr', 'artcl_nm', 'fsc_indep_rt']

def stage_030():
    global cb_sgg_fir
    cb_sgg_fir = __population_io.read_source('chungbuk_fiscal_independence', engine)

def stage_031():
    global cb_sgg_move_inout_pop
    cb_sgg_move_inout_pop = __population_io.read_source('chungbuk_movement', engine)

def stage_032():
    global jc_emd_move_inout_pop
    jc_emd_move_inout_pop = __population_io.read_source('jecheon_movement', engine)

def stage_033():
    global cb_hh_group_cnt
    cb_hh_group_cnt = __population_io.read_source('households', engine)

def stage_034():
    global cb_rgst_frgnr_rgn_cnt
    cb_rgst_frgnr_rgn_cnt = __population_io.read_source('registered_foreigners', engine)

def stage_035():
    global cb_biz_emply_cnt
    cb_biz_emply_cnt = __population_io.read_source('business_employees', engine)

def stage_036():
    global cb_apt_actl_deal
    cb_apt_actl_deal = __population_io.read_source('apartment_transactions', engine)

def stage_037():
    global cb_trnsport_od
    cb_trnsport_od = __population_io.read_source('transport_od', engine)

def stage_038():
    global np
    import numpy as np

def stage_039():
    global pd
    import pandas as pd

def stage_040():
    global gpd
    import geopandas as gpd

def stage_041():
    global Transformer
    from pyproj import Transformer

def stage_042():
    global os
    import os

def stage_043():
    global gpd
    import geopandas as gpd

def stage_044():
    global GRID_CACHE_PATH
    GRID_CACHE_PATH = __population_io.path('grid_cache')

def stage_045():
    global cb_dong_name_map
    cb_dong_name_map = __population_io.read_source('dong_names', engine)

def stage_046():
    __population_io.write_dataset(kr_pdi_weight_dataset, 'kr_pdi_weight_dataset')

def stage_047():
    __population_io.write_dataset(cb_year_emd_pdi_data_nafill, 'cb_year_emd_pdi_data_nafill')

def stage_048():
    __population_io.write_dataset(cb_year_sg_pdi_data_nafill, 'cb_year_sg_pdi_data_nafill')

def stage_049():
    __population_io.write_dataset(cb_year_emd_extinction_risk_key_drivers_data_nafill, 'cb_year_emd_extinction_risk_key_drivers_data_nafill')

def stage_050():
    __population_io.write_dataset(cb_year_sg_extinction_risk_key_drivers_data_nafill, 'cb_year_sg_extinction_risk_key_drivers_data_nafill')

def stage_051():
    __population_io.write_dataset(cb_year_total_extinction_risk_key_drivers_data_nafill, 'cb_year_total_extinction_risk_key_drivers_data_nafill')
