-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  *
FROM (
  SELECT
    city_park_stat_sn AS cty_park_prst_sn,
    mng_no,
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_cd AS sigun_cd,
    sg_nm AS sigun_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    park_nm,
    park_se_nm,
    road_nm_addr,
    lotno_addr,
    lat,
    lon AS lot,
    park_ar AS prkar,
    mvm_fclty_nm AS sports_fclt_nm,
    amsmt_fclty_nm,
    cnvnnc_fclty_nm,
    cltr_fclty_nm,
    etc_fclty_nm AS etc_fclt_nm,
    appn_ntfc_date_raw,
    appn_ntfc_ymd,
    appn_ntfc_dt AS trsf_appn_ntfc_ymd,
    mng_inst_nm,
    telno,
    ref_date_raw AS crtr_date_raw,
    ref_ymd AS crtr_ymd,
    ref_dt AS trsf_crtr_ymd,
    instt_cd AS inst_cd,
    instt_nm AS inst_nm,
    reg_dt
  FROM tn_city_park_stat
) AS tn_city_park_stat
WHERE
  appn_ntfc_ymd IS NOT NULL AND mois_dong_cd LIKE '43%';
