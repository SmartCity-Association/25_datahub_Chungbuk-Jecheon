-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  *
FROM (
  SELECT
    schl_id,
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_nm AS sigun_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    schl_nm,
    schl_grd_se_nm,
    fndn_date_raw,
    fndn_ymd,
    fndn_dt AS trsf_fndn_ymd,
    fndn_frm_nm AS fndn_shp_nm,
    bnhh_se_nm,
    oper_stts_nm,
    lotno_addr AS lctn_lotno_addr,
    road_nm_addr AS lctn_road_nm_addr,
    ctpv_ofed_cd,
    ctpv_ofed_nm,
    edu_sppt_ofed_cd,
    edu_sppt_ofed_nm,
    crt_date_raw,
    crt_ymd,
    crt_dt AS trsf_crt_ymd,
    chg_date_raw,
    chg_ymd,
    chg_dt AS trsf_chg_ymd,
    lat,
    lon AS lot,
    data_ref_date_raw AS data_crtr_date_raw,
    data_ref_ymd AS data_crtr_ymd,
    data_ref_dt AS trsf_data_crtr_ymd,
    instt_cd AS pvsn_inst_cd,
    instt_nm AS pvsn_inst_nm,
    reg_dt
  FROM tn_emhsch_lctn_stat
) AS tn_emhsch_lctn_stat
WHERE
  (
    oper_stts_nm IS NULL OR oper_stts_nm = '운영'
  )
  AND fndn_ymd IS NOT NULL
  AND mois_dong_cd LIKE '43%';
