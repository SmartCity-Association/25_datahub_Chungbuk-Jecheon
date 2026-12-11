-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  *
FROM (
  SELECT
    industry_name AS tpbiz_nm,
    industry_keyword AS tpbiz_eng_kywd,
    mng_no,
    opn_atmy_grp_cd,
    bplc_nm,
    bzstat_se_nm,
    sals_stts_cd,
    sals_stts_nm,
    dtl_sals_stts_cd,
    dtl_sals_stts_nm,
    dat_updt_se,
    lctn_zip,
    lotno_addr AS lctn_lotno_addr,
    road_nm_addr AS lctn_road_nm_addr,
    road_nm_zip,
    telno,
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_cd AS sigun_cd,
    sg_nm AS sigun_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    lcpmt_date_raw,
    lcpmt_ymd,
    lcpmt_dt AS trsf_lcpmt_ymd,
    lcpmt_rtrcn_date_raw,
    lcpmt_rtrcn_ymd,
    lcpmt_rtrcn_dt AS trsf_lcpmt_rtrcn_ymd,
    clsbiz_date_raw,
    clsbiz_ymd,
    clsbiz_dt AS trsf_clsbiz_ymd,
    tcbiz_bgng_date_raw,
    tcbiz_bgng_ymd,
    tcbiz_bgng_dt AS trsf_tcbiz_bgng_ymd,
    tcbiz_end_date_raw,
    tcbiz_end_ymd,
    tcbiz_end_dt AS trsf_tcbiz_end_ymd,
    dat_updt_pnt_raw,
    dat_updt_ts,
    last_mdfcn_pnt_raw,
    last_mdfcn_ts AS last_mdfcn_dt,
    crd_info_x AS lot,
    crd_info_y AS lat,
    bdst_bicou,
    bdst_tfa,
    corp_nm,
    cultr_spts_tpbiz_nm,
    insrnc_join_yn_cd,
    lder_cnt,
    mbr_rcrt_total_perne,
    pbp_se_nm AS pbl_privt_se_nm,
    reg_dt
  FROM tn_lcl_gov_martial_arts_dojo_stat
) AS tn_lcl_gov_martial_arts_dojo_stat
WHERE
  (
    sals_stts_nm IS NULL OR sals_stts_nm = '영업/정상'
  ) AND lcpmt_ymd IS NOT NULL;
