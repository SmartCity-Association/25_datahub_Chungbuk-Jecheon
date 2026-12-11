from module import model_io as __model_io
from module import runtime as __revision_io

def stage_001():
    global os
    import os

def stage_002():
    global np
    import numpy as np

def stage_003():
    global pd
    import pandas as pd

def stage_004():
    global DASHBOARD_CODE_DIR
    DASHBOARD_CODE_DIR = __revision_io.setting('settlement_analysis', 'DASHBOARD_CODE_DIR', lambda: __revision_io.input_path('settlement_analysis.path_01'), path_type='str')

def stage_005():
    global CACHE_DIR
    CACHE_DIR = __revision_io.setting('settlement_analysis', 'CACHE_DIR', lambda: os.path.join(DASHBOARD_CODE_DIR, '개발전달', 'cache'), path_type='str')

def stage_006():
    global PREPROC_DIR
    PREPROC_DIR = __revision_io.setting('settlement_analysis', 'PREPROC_DIR', lambda: CACHE_DIR, path_type='str')

def stage_007():
    global df_krihs_input
    df_krihs_input = __revision_io.read_frame('read_parquet', os.path.join(PREPROC_DIR, 'df_krihs_input.parquet'))

def stage_008():
    global df_infra_points
    df_infra_points = __revision_io.read_frame('read_parquet', os.path.join(PREPROC_DIR, 'df_infra_points.parquet'))

def stage_009():
    global np
    import numpy as np

def stage_010():
    global pd
    import pandas as pd

def stage_011():
    global os
    import os

def stage_012():
    global np
    import numpy as np

def stage_013():
    global pd
    import pandas as pd

def stage_014():
    __revision_io.write_frame(df_score_chungbuk, 'to_parquet', OUTPUT_CB_MASTER)

def stage_015():
    __revision_io.write_frame(df_score_sigungu_final, 'to_parquet', OUTPUT_SGG_MASTER)

def stage_016():
    global np
    import numpy as np

def stage_017():
    global np
    import numpy as np

def stage_018():
    global pd
    import pandas as pd

def stage_019():
    __revision_io.write_frame(df_chungbuk_top3_final, 'to_parquet', f'{CACHE_DIR}/dashboard_mart_chungbuk_top3.parquet')

def stage_020():
    __revision_io.write_frame(df_sigungu_top3_final, 'to_parquet', f'{CACHE_DIR}/dashboard_mart_sigungu_top3.parquet')

def stage_021():
    __revision_io.write_frame(df_score_sigungu_compare, 'to_parquet', OUTPUT_SGG_COMPARE)

def stage_022():
    global datetime, os, subprocess, sys
    import os, datetime, subprocess, sys

def stage_023():
    global np
    import numpy as np

def stage_024():
    global pd
    import pandas as pd

def stage_025():
    global Alignment, Font, PatternFill
    from openpyxl.styles import Font, PatternFill, Alignment

def stage_026():
    global get_column_letter
    from openpyxl.utils import get_column_letter

def stage_027():
    global datetime, os
    import os, datetime

def stage_028():
    global np
    import numpy as np

def stage_029():
    global pd
    import pandas as pd

def stage_030():
    global DEV_MART_DIR
    DEV_MART_DIR = __revision_io.setting('settlement_analysis', 'DEV_MART_DIR', lambda: os.path.join(DASHBOARD_CODE_DIR, '개발전달', 'mart') if 'DASHBOARD_CODE_DIR' in globals() else os.path.join('개발전달', 'mart'), path_type='str')
