-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    stdr_yr AS crtr_yr,
    dptr_sg_cd AS dptre_sigun_cd,
    dptr_ctpv_nm AS dptre_ctpv_nm,
    dptr_sg_nm AS dptre_sigun_nm,
    arvl_sg_cd AS arvl_sigun_cd,
    arvl_ctpv_nm AS arvl_ctpv_nm,
    arvl_sg_nm AS arvl_sigun_nm,
    trvl_qty AS trfvlm,
    dptr_adstr_dong_cd AS dptre_mois_dong_cd,
    dptr_adstr_dong_nm AS dptre_dong_nm,
    arvl_adstr_dong_cd AS arvl_mois_dong_cd,
    arvl_adstr_dong_nm AS arvl_dong_nm
FROM tn_prps_od_cb_dtl_stat
WHERE CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
