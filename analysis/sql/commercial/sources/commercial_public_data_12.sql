-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  sgg_nm,
  ctpv_nm,
  emd_nm,
  bus_sttn_id,
  bus_sttn_nm,
  lat,
  lot
FROM (
  SELECT
    city_cd AS cty_cd,
    city_nm AS cty_nm,
    bus_sttn_id,
    bus_sttn_nm,
    bus_sttn_no,
    lat,
    lon AS lot,
    ctpv_nm,
    sgg_nm,
    emd_nm,
    bnd_adm_cd,
    reg_dt
  FROM tn_bus_sttn_info_stat
) AS tn_bus_sttn_info_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  );
