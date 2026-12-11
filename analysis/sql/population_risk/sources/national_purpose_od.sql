-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
-- OD의 충북 외 지역 코드 결측은 같은 연도 주민등록인구의 지역명·코드로 연결합니다.
WITH regions AS (
    SELECT DISTINCT stdr_yr, sg_cd, sg_nm, ctpv_nm,
        REPLACE(REPLACE(REPLACE(ctpv_nm,'강원특별자치도','강원도'),'전북특별자치도','전라북도'),'제주특별자치도','제주도') AS province_name
    FROM tn_adstr_age_popltn_stat
    WHERE CAST(stdr_mm AS INTEGER)=12 AND gndr='T' AND sg_cd IS NOT NULL
      AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year
)
SELECT
    o.stdr_yr AS crtr_yr,
    COALESCE(o.dptr_sg_cd, d.sg_cd, o.dptr_sgg_cd) AS dptre_sigun_cd,
    COALESCE(d.ctpv_nm,o.dptr_ctpv_nm) AS dptre_ctpv_nm,
    COALESCE(o.dptr_sg_nm, o.dptr_sgg_nm) AS dptre_sigun_nm,
    COALESCE(o.arvl_sg_cd, a.sg_cd, o.arvl_sgg_cd) AS arvl_sigun_cd,
    COALESCE(a.ctpv_nm,o.arvl_ctpv_nm) AS arvl_ctpv_nm,
    COALESCE(o.arvl_sg_nm, o.arvl_sgg_nm) AS arvl_sigun_nm,
    o.trvl_qty AS trfvlm
FROM tn_prps_od_sgg_stat o
LEFT JOIN regions d ON o.stdr_yr=d.stdr_yr
    AND REPLACE(REPLACE(REPLACE(o.dptr_ctpv_nm,'강원특별자치도','강원도'),'전북특별자치도','전라북도'),'제주특별자치도','제주도')=d.province_name
    AND COALESCE(o.dptr_sg_nm,o.dptr_sgg_nm)=d.sg_nm
LEFT JOIN regions a ON o.stdr_yr=a.stdr_yr
    AND REPLACE(REPLACE(REPLACE(o.arvl_ctpv_nm,'강원특별자치도','강원도'),'전북특별자치도','전라북도'),'제주특별자치도','제주도')=a.province_name
    AND COALESCE(o.arvl_sg_nm,o.arvl_sgg_nm)=a.sg_nm
-- The analysis consumes only the latest available OD year in the requested period.
WHERE CAST(o.stdr_yr AS INTEGER) = (
    SELECT MAX(CAST(stdr_yr AS INTEGER))
    FROM tn_prps_od_sgg_stat
    WHERE CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year
);
