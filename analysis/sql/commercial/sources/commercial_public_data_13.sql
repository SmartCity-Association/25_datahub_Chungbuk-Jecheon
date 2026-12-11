-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  mois_dong_cd,
  dong_nm,
  grid_id,
  utmk_xcrd,
  utmk_ycrd,
  ST_ASBINARY(geom) AS geom
FROM (
  SELECT
    src_adstr_dong_cd AS sou_dong_cd,
    adstr_dong_cd AS mois_dong_cd,
    adstr_dong_nm AS dong_nm,
    grid_id,
    utm_k_x AS utmk_xcrd,
    utm_k_y AS utmk_ycrd,
    lon AS lot,
    lat,
    geom,
    reg_dt
  FROM tn_adstr_dong_grid_stat
) AS tn_adstr_dong_grid_stat;
