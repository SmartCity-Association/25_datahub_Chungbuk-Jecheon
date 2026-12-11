-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT DISTINCT
    adstr_dong_cd AS mois_dong_cd,
    ctpv_nm,
    sg_nm AS sigun_nm,
    emd_nm
FROM tn_adstr_age_popltn_stat
WHERE adstr_dong_cd LIKE '43%';
