-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT sg_cd AS sigun_cd, ctpv_nm, sg_nm AS sigun_nm,
       CAST(stdr_yr AS INTEGER) AS crtr_yr, 12 AS crtr_mm, 'T' AS gndr,
       age_no, SUM(popltn_cnt) AS ppltn_cnt
FROM tn_adstr_age_popltn_stat
WHERE CAST(stdr_mm AS INTEGER)=12 AND gndr='T'
  AND CAST(stdr_yr AS INTEGER) BETWEEN :source_start_year AND :analysis_end_year
GROUP BY sg_cd, ctpv_nm, sg_nm, stdr_yr, age_no;
