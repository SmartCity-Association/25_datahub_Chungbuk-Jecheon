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
    stdr_yr AS crtr_yr,
    stdr_mm AS crtr_mm,
    tot_hh_cnt AS whol_hh_cnt,
    one_psn_hh_cnt,
    two_psn_hh_cnt,
    three_psn_hh_cnt,
    four_psn_hh_cnt,
    five_psn_hh_cnt,
    six_psn_hh_cnt,
    seven_psn_hh_cnt,
    eight_psn_hh_cnt,
    nine_psn_hh_cnt,
    ten_ovr_psn_hh_cnt,
    reg_dt
FROM tn_hh_mbr_cnt_hh_stat
WHERE ctpv_nm='충청북도'
  AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year;
