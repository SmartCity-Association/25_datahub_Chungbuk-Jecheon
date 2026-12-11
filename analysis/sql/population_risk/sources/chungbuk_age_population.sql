-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    sg_cd AS sigun_cd,
    sgg_cd,
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_nm AS sigun_nm,
    sgg_nm,
    emd_nm,
    stdr_yr AS crtr_yr,
    stdr_mm AS crtr_mm,
    gndr,
    age_no,
    popltn_cnt AS ppltn_cnt,
    reg_dt
FROM tn_adstr_age_popltn_stat
WHERE ctpv_nm='충청북도'
  AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year
  -- Existing consumers use all ages of total population, plus December females aged 20-39.
  AND (gndr='T' OR (gndr='F' AND CAST(age_no AS DOUBLE) BETWEEN 20 AND 39
                    AND CAST(stdr_mm AS DOUBLE)=12));
