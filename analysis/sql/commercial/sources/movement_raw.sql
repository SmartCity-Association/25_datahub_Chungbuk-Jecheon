-- 협력사 원천 명세 확인 후 물리 테이블·컬럼명을 확정. AS 이후 이름은 분석 입력 계약.
SELECT CAST(stdr_ym AS CHAR) AS etl_ym, wkday_cd AS weekday,
    CAST(o_tmzon_cd AS CHAR) AS o_time_cd, CAST(d_tmzon_cd AS CHAR) AS d_time_cd,
    CAST(o_src_adstr_dong_cd AS CHAR) AS o_admi_cd, CAST(d_src_adstr_dong_cd AS CHAR) AS d_admi_cd,
    CAST(mvmn_prps_cd AS CHAR) AS purpose, CAST(trnsport_mns_cd AS CHAR) AS trans,
    CAST(gndr_cd AS CHAR) AS sex_cd, CAST(age_cd AS CHAR) AS age_cd,
    mvmn_popltn_cnt AS cnt
FROM tn_living_mvmn_od_stat
WHERE spatial_unit_se_cd = 'ADM'
  AND stdr_ym >= :start_ym AND stdr_ym <= :end_ym
  AND stdr_ym >= :partition_start AND stdr_ym <= :partition_end;
