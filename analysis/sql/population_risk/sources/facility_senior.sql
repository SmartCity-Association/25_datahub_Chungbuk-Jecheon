-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT
    adstr_dong_cd AS mois_dong_cd,
    ctpv_cd,
    ctpv_nm,
    sg_cd AS sigun_cd,
    sg_nm AS sigun_nm,
    sgg_cd,
    sgg_nm,
    emd_nm,
    stdg_dong_cd AS stdg_cd,
    fclt_se_nm,
    fclt_nm,
    lctn_daddr,
    telno,
    instl_date_raw,
    instl_ymd,
    instl_dt AS trsf_instl_ymd,
    lat,
    lon AS lot,
    reg_dt
FROM tn_senior_welfare_fclt_stat;
