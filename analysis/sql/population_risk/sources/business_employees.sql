-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    tbl_id,
    sgg_cd,
    ctpv_nm,
    sgg_nm,
    stdr_yr AS crtr_yr,
    induty_cl_cd AS indst_clsf_cd,
    induty_cl_nm AS indst_clsf_nm,
    size_cl_cd AS scl_clsf_cd,
    size_cl_nm AS scl_clsf_nm,
    biz_cnt AS bzent_cnt,
    ttl_emply_cnt AS whol_prctr_cnt,
    male_emply_cnt AS ml_prctr_cnt,
    female_emply_cnt AS fml_prctr_cnt,
    reg_dt
FROM tn_biz_emply_stat
WHERE induty_cl_nm='전체' AND size_cl_nm='전규모'
  AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
