from module import population_io as __population_io
from module import runtime as __revision_io

def stage_001():
    global os
    import os

def stage_002():
    global warnings
    import warnings

def stage_003():
    global datetime
    from datetime import datetime

def stage_004():
    global Path
    from pathlib import Path

def stage_005():
    global BASE_DIR
    BASE_DIR = __population_io.path('work_root')

def stage_006():
    global CACHE_DIR
    CACHE_DIR = __population_io.path('intermediate_directory')

def stage_007():
    global MART_DIR
    MART_DIR = __population_io.path('mart_directory')

def stage_008():
    global display

    def display(*args, **kwargs):
        """노트북의 display() 대체 (스크립트에서는 화면 표시 생략)"""
        pass
    __revision_io.preserve_name(display, 'display')

def stage_009():
    global pd
    import pandas as pd

def stage_010():
    global np
    import numpy as np

def stage_011():
    global PCA
    from sklearn.decomposition import PCA

def stage_012():
    global StandardScaler
    from sklearn.preprocessing import StandardScaler

def stage_013():
    global RandomForestRegressor
    from sklearn.ensemble import RandomForestRegressor

def stage_014():
    global Ridge
    from sklearn.linear_model import Ridge

def stage_015():
    global mean_absolute_error, mean_squared_error, r2_score
    from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error

def stage_016():
    global VarianceThreshold
    from sklearn.feature_selection import VarianceThreshold

def stage_017():
    global KMeans
    from sklearn.cluster import KMeans

def stage_018():
    global silhouette_score
    from sklearn.metrics import silhouette_score

def stage_019():
    global shap
    import shap

def stage_020():
    global Pipeline, make_pipeline
    from sklearn.pipeline import make_pipeline, Pipeline

def stage_021():
    global kr_pdi_weight_dataset
    kr_pdi_weight_dataset = __population_io.read_dataset('kr_pdi_weight_dataset')

def stage_022():
    global cb_year_emd_pdi_data_nafill
    cb_year_emd_pdi_data_nafill = __population_io.read_dataset('cb_year_emd_pdi_data_nafill')

def stage_023():
    global cb_year_sg_pdi_data_nafill
    cb_year_sg_pdi_data_nafill = __population_io.read_dataset('cb_year_sg_pdi_data_nafill')

def stage_024():
    global cb_year_emd_extinction_risk_key_drivers_data_nafill
    cb_year_emd_extinction_risk_key_drivers_data_nafill = __population_io.read_dataset('cb_year_emd_extinction_risk_key_drivers_data_nafill')

def stage_025():
    global GroupKFold, cross_val_predict
    from sklearn.model_selection import GroupKFold, cross_val_predict

def stage_026():
    global clone
    from sklearn.base import clone

def stage_027():
    global cb_year_sg_extinction_risk_key_drivers_data_nafill
    cb_year_sg_extinction_risk_key_drivers_data_nafill = __population_io.read_dataset('cb_year_sg_extinction_risk_key_drivers_data_nafill')

def stage_028():
    global GroupKFold, cross_val_predict
    from sklearn.model_selection import GroupKFold, cross_val_predict

def stage_029():
    global clone
    from sklearn.base import clone

def stage_030():
    global pd
    import pandas as pd

def stage_031():
    global _re
    import re as _re
