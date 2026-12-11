-- 원천 테이블·컬럼은 현행 개발 DB 참고 임시안. 협력사 명세 수령 후 이 파일에서 확정.
SELECT
  *
FROM (
  SELECT
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_nm AS sigun_nm,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    office_edu_nm AS ofed_nm,
    suboffice_edu_nm,
    kndrgtn_nm,
    estab_type_nm AS fndn_type_nm,
    rprs_nm AS rprsv_nm,
    head_nm,
    estab_date_raw AS fndn_date_raw,
    estab_ymd AS fndn_ymd,
    estab_dt AS trsf_fndn_ymd,
    open_date_raw AS instopen_date_raw,
    open_ymd AS instopen_ymd,
    open_dt AS trsf_instopen_ymd,
    addr,
    telno,
    faxno AS fxno,
    homepage_url,
    oper_time_cn AS oper_hr_scp_cn,
    class_cnt_3 AS clas_cnt_3,
    class_cnt_4 AS clas_cnt_4,
    class_cnt_5 AS clas_cnt_5,
    mix_class_cnt AS mix_clas_cnt,
    spcl_class_cnt AS spcl_clas_cnt,
    auth_tot_cnt AS sncn_tcpc_cnt,
    capa_3_cnt AS pscp_3_cnt,
    capa_4_cnt AS pscp_4_cnt,
    capa_5_cnt AS pscp_5_cnt,
    mix_capa_cnt AS mix_pscp_cnt,
    spcl_class_capa_cnt AS spcl_clas_pscp_cnt,
    child_cnt_3,
    child_cnt_4,
    child_cnt_5,
    mix_child_cnt,
    spcl_child_cnt,
    pbnttmng AS pblnt_cycl,
    rpst_yn AS duty_sbt_yn,
    lat,
    lon AS lot,
    reg_dt
  FROM tn_kndrgtn_bsc_info_stat
) AS tn_kndrgtn_bsc_info_stat
WHERE
  instopen_ymd IS NOT NULL;
