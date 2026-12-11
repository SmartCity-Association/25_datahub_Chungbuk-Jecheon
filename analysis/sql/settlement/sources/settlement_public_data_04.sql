-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  sgg_cd,
  indst_clsf_cd,
  scl_clsf_cd,
  bzent_cnt,
  whol_prctr_cnt
FROM (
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
) AS tn_biz_emply_stat
WHERE
  crtr_yr = (
    SELECT
      MAX(crtr_yr)
    FROM (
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
    ) AS tn_biz_emply_stat
  );
