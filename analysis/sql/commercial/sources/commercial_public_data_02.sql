-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  mois_dong_cd,
  ctpv_nm,
  sigun_nm,
  sgg_nm,
  emd_nm,
  crtr_yr,
  crtr_mm,
  gndr,
  age_no,
  ppltn_cnt
FROM (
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
) AS tn_adstr_age_popltn_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  )
  AND (crtr_yr, crtr_mm) = (
    SELECT
      crtr_yr,
      crtr_mm
    FROM (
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
    ) AS tn_adstr_age_popltn_stat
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
