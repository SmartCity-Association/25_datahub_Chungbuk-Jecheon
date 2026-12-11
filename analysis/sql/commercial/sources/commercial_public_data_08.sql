-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  schl_nm,
  ctpv_nm,
  sgg_nm,
  emd_nm,
  mois_dong_cd
FROM (
  SELECT
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    instt_cd AS pvsn_inst_cd,
    instt_nm AS pvsn_inst_nm,
    schl_nm,
    schl_eng_nm,
    mainbranch_nm,
    univ_se_nm,
    schl_se_nm,
    fndn_frm_se_nm AS fndn_shp_se_nm,
    src_ctpv_cd AS sou_ctpv_cd,
    src_ctpv_nm AS sou_ctpv_nm,
    road_nm_addr AS lctn_road_nm_addr,
    lotno_addr AS lctn_lotno_addr,
    road_nm_zip,
    lctn_zip,
    hmpg_url,
    rprs_telno,
    rprs_fxno,
    fndn_date_raw,
    fndn_ymd,
    fndn_dt AS trsf_fndn_ymd,
    stdr_yr AS crtr_yr,
    data_ref_date_raw AS data_crtr_date_raw,
    data_ref_ymd AS data_crtr_ymd,
    data_ref_dt AS trsf_data_crtr_ymd,
    reg_dt
  FROM tn_univ_lctn_stat
) AS tn_univ_lctn_stat
WHERE
  (
    ctpv_nm LIKE '%충청북도%' OR ctpv_nm LIKE '%충북%'
  );
