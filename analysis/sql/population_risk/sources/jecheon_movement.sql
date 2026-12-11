-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    stdr_yr AS crtr_yr,
    ctpv_nm,
    sgg_cd,
    sgg_nm,
    adstr_dong_cd AS mois_dong_cd,
    emd_nm,
    mvin_popltn_cnt AS mvin_ppltn_cnt,
    mvin_hh_cnt,
    mvin_male_indv_cnt AS mvin_ml_indv_cnt,
    mvin_female_indv_cnt AS mvin_fml_indv_cnt,
    mvout_popltn_cnt AS mvout_ppltn_cnt,
    mvout_hh_cnt,
    mvout_male_indv_cnt AS mvout_ml_indv_cnt,
    mvout_female_indv_cnt AS mvout_fml_indv_cnt,
    reg_dt
FROM tn_jecheon_inout_popltn_stat
WHERE CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
