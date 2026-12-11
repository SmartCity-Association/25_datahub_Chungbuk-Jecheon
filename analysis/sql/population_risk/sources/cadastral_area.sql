-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    stdr_yr AS crtr_yr,
    ctpv_cd,
    ctpv_nm,
    sgg_cd,
    sgg_nm,
    land_ctg_cd AS ldcg_clsf_cd,
    land_ctg_nm AS ldcg_clsf_nm,
    land_area AS ldcgar,
    lot_cnt,
    reg_dt
FROM tn_cadastral_stat
WHERE land_ctg_nm='계'
  AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
