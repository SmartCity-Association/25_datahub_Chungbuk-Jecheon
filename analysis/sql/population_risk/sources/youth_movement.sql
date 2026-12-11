-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    sgg_cd,
    ctpv_nm,
    sgg_nm,
    stdr_yr AS crtr_yr,
    youth_nt_mvmn_rt,
    youth_nt_mvmn_cnt,
    youth_midyr_popltn AS youth_midyr_ppltn,
    reg_dt
FROM tn_youth_mvmn_rt_stat
WHERE CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
