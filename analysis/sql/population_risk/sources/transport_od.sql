-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    stdr_yr AS crtr_yr,
    rgn_nm AS sarea_nm,
    dptr_ctpv_cd AS dptre_ctpv_cd,
    dptr_ctpv_nm AS dptre_ctpv_nm,
    dptr_sg_cd AS dptre_sigun_cd,
    dptr_sg_nm AS dptre_sigun_nm,
    dptr_sgg_cd AS dptre_sgg_cd,
    dptr_sgg_nm AS dptre_sgg_nm,
    dptr_adstr_dong_cd AS dptre_mois_dong_cd,
    dptr_adstr_dong_nm AS dptre_dong_nm,
    arvl_ctpv_cd,
    arvl_ctpv_nm,
    arvl_sg_cd AS arvl_sigun_cd,
    arvl_sg_nm AS arvl_sigun_nm,
    arvl_sgg_cd,
    arvl_sgg_nm,
    arvl_adstr_dong_cd AS arvl_mois_dong_cd,
    arvl_adstr_dong_nm AS arvl_dong_nm,
    trnsport_mns_nm AS trfc_mns_nm,
    trvl_qty AS trfvlm,
    src_file_fmt AS sou_file_frm,
    reg_dt
FROM tn_trnsport_mns_od_stat
WHERE dptr_ctpv_nm='충청북도'
  AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
