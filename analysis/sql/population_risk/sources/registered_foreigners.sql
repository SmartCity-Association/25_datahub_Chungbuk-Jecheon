-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    stdr_yr AS crtr_yr,
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_nm AS sigun_nm,
    sgg_nm,
    emd_nm,
    gndr_se_cd,
    gndr_se_nm,
    rgst_frgnr_cnt AS reg_frgnr_cnt,
    reg_dt
FROM tn_rgst_frgnr_rgn_age_stat
WHERE CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
