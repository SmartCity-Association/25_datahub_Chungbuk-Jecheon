-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  mng_no,
  bplc_nm,
  ctgry_nm,
  tpbiz_nm,
  sals_stts_nm,
  lcpmt_ymd,
  clsbiz_ymd,
  road_nm_addr,
  lotno_addr,
  sou_xcrd,
  sou_ycrd
FROM (
  SELECT
    ctgry_nm,
    induty_nm AS tpbiz_nm,
    opn_atmy_grp_cd,
    mng_no,
    lcpmt_date_raw,
    lcpmt_ymd,
    lcpmt_dt AS trsf_lcpmt_ymd,
    clsbiz_date_raw,
    clsbiz_ymd,
    clsbiz_dt AS trsf_clsbiz_ymd,
    sals_stts_nm,
    bplc_nm,
    dat_updt_se,
    dat_updt_pnt_raw,
    dat_updt_ts,
    road_nm_addr,
    dtl_sals_stts_nm,
    dtl_sals_stts_cd,
    sals_stts_cd,
    src_crd_x AS sou_xcrd,
    src_crd_y AS sou_ycrd,
    lotno_addr,
    last_mdfcn_pnt_raw,
    last_mdfcn_ts,
    reg_dt
  FROM tn_store_zone_stat
) AS tn_store_zone_stat
WHERE
  (
    road_nm_addr LIKE '%충청북도%'
    OR road_nm_addr LIKE '%충북%'
    OR lotno_addr LIKE '%충청북도%'
    OR lotno_addr LIKE '%충북%'
  )
  AND (
    sals_stts_nm IS NULL OR sals_stts_nm = '영업/정상'
  ) /* [정주환경과 통일] 상태가 결측이면 운영 중으로 보고, 영업/정상 외 상태는 제외 */
  AND lcpmt_ymd IS NOT NULL /* [정주환경과 통일] 개업(인허가)일이 있는 시설만 사용 */
  AND tpbiz_nm IN ('병원', '약국', '요양병원(일반요양병원)', '의원', '정신병원', '종합병원', '치과병원', '치과의원', '한방병원', '한의원');
