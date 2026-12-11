-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  bus_trmnl_nm,
  bus_trmnl_addr,
  lat,
  lot,
  mois_dong_cd,
  ctpv_nm,
  sgg_nm,
  emd_nm
FROM (
  SELECT
    bus_trmnl_nm,
    bus_trmnl_addr,
    lat,
    lon AS lot,
    adstr_dong_cd AS mois_dong_cd,
    stdg_dong_cd AS stdg_cd,
    ctpv_nm,
    sgg_nm,
    emd_nm,
    reg_dt
  FROM tn_bus_trmnl_info_stat
) AS tn_bus_trmnl_info_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  );
