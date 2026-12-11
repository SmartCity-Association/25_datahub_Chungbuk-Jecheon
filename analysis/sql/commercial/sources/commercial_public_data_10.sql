-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  rail_sttn_nm,
  lat,
  lot,
  ctpv_nm,
  sgg_nm,
  emd_nm
FROM (
  SELECT
    rgn_hdqrtr_nm AS rgn_hq_nm,
    rail_sttn_nm,
    lat,
    lon AS lot,
    entr_cnt,
    ctpv_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    stdg_dong_nm AS stdg_nm,
    adstr_dong_cd AS mois_dong_cd,
    adstr_dong_nm AS dong_nm,
    reg_dt
  FROM tn_rlroad_sttn_info_stat
) AS tn_rlroad_sttn_info_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  );
