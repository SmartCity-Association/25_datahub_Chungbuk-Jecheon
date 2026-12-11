-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  mois_dong_cd,
  ctpv_nm,
  sgg_nm,
  emd_nm,
  crtr_yr,
  crtr_mm,
  whol_hh_cnt,
  one_psn_hh_cnt
FROM (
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
) AS tn_hh_mbr_cnt_hh_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  )
  AND emd_nm IS NOT NULL
  AND NOT TRIM(emd_nm) IN ('', 'none', 'nan', 'None', 'NaN')
  AND (crtr_yr, crtr_mm) = (
    SELECT
      crtr_yr,
      crtr_mm
    FROM (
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
    ) AS tn_hh_mbr_cnt_hh_stat
    WHERE
      (
        ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
      )
      AND CAST(crtr_yr AS SIGNED) * 100 + CAST(crtr_mm AS SIGNED) <= :target_ym
    ORDER BY
      CASE WHEN crtr_yr IS NULL THEN 1 ELSE 0 END DESC, crtr_yr DESC,
      CASE WHEN crtr_mm IS NULL THEN 1 ELSE 0 END DESC, crtr_mm DESC
    LIMIT 1
  );
