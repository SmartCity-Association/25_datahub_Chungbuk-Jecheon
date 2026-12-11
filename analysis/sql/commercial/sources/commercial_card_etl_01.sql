-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  tpbiz_sclsf_cd,
  ksic_lclsf_cd,
  ksic_lclsf_nm,
  ksic_mclsf_cd,
  ksic_mclsf_nm,
  ksic_sclsf_cd,
  ksic_sclsf_nm
FROM (
  SELECT
    induty_lclas_cd AS tpbiz_lclsf_cd,
    induty_lclas_nm AS tpbiz_lclsf_nm,
    induty_mlsfc_cd AS tpbiz_mclsf_cd,
    induty_mlsfc_nm AS tpbiz_mclsf_nm,
    induty_sclas_cd AS tpbiz_sclsf_cd,
    induty_sclas_nm AS tpbiz_sclsf_nm,
    ksic_cl_no AS ksic_cycl_no,
    ksic_lclas_cd AS ksic_lclsf_cd,
    ksic_lclas_nm AS ksic_lclsf_nm,
    ksic_mlsfc_cd AS ksic_mclsf_cd,
    ksic_mlsfc_nm AS ksic_mclsf_nm,
    ksic_sclas_cd AS ksic_sclsf_cd,
    ksic_sclas_nm AS ksic_sclsf_nm,
    reg_dt
  FROM tn_induty_ksic_map_stat
) AS tn_induty_ksic_map_stat;
