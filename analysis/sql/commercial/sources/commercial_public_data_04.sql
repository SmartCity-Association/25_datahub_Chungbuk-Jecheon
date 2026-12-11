-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  crtr_yr,
  mois_dong_cd,
  ctpv_nm,
  sigun_nm,
  sgg_nm,
  emd_nm,
  gndr_se_cd,
  gndr_se_nm,
  reg_frgnr_cnt
FROM (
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
) AS tn_rgst_frgnr_rgn_age_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  )
  AND crtr_yr = (
    SELECT
      MAX(crtr_yr)
    FROM (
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
    ) AS tn_rgst_frgnr_rgn_age_stat
    WHERE
      (
        ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
      )
      AND CAST(crtr_yr AS SIGNED) <= :target_year
  );
