-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  mrkt_nm,
  ctpv_nm,
  sgg_nm,
  emd_nm,
  mois_dong_cd,
  lctn_road_nm_addr,
  lctn_lotno_addr,
  lot,
  lat
FROM (
  SELECT
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    mrkt_nm,
    mrkt_type_nm,
    road_nm_addr AS lctn_road_nm_addr,
    lotno_addr AS lctn_lotno_addr,
    stor_cnt,
    prkplce_hold_yn AS pklt_hld_yn,
    telno,
    ref_date_raw AS crtr_date_raw,
    ref_ymd AS crtr_ymd,
    ref_dt AS trsf_crtr_ymd,
    instt_cd AS pvsn_inst_cd,
    instt_nm AS pvsn_inst_nm,
    lat,
    lon AS lot,
    mrkt_estbl_cycle_cn,
    trtmnt_prdlst_cn AS hndl_item_cn,
    use_gcct_cn AS use_psblty_gfct_cn,
    homepage_url,
    pblic_toilet_hold_yn AS pblic_toilet_hld_yn,
    estbl_yr,
    reg_dt
  FROM tn_trdit_market_stat
) AS tn_trdit_market_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  );
