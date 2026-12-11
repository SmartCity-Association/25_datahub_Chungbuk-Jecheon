-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  *
FROM (
  SELECT
    adstr_dong_cd,
    ctpv_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    dong_ri_nm,
    crt_ymd,
    crt_dt AS trsf_crt_ymd,
    del_ymd AS ersr_ymd,
    del_dt AS trsf_ersr_ymd,
    use_yn,
    reg_dt
  FROM tn_adstr_stdg_dong_map
) AS tn_adstr_stdg_dong_map;
