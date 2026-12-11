-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    adstr_dong_cd AS mois_dong_cd,
    ctpv_cd,
    ctpv_nm,
    sg_cd AS sigun_cd,
    sg_nm AS sigun_nm,
    sgg_cd,
    sgg_nm,
    emd_nm,
    src_emd_nm AS sou_emd_nm,
    stdr_yr AS crtr_yr,
    stdr_mm AS crtr_mm,
    male_dth_del_cnt AS ml_dth_ersr_cnt,
    female_dth_del_cnt AS fml_dth_ersr_cnt,
    dth_del_cnt AS dth_ersr_cnt,
    reg_dt
FROM tn_adstr_dth_del_stat
WHERE CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
