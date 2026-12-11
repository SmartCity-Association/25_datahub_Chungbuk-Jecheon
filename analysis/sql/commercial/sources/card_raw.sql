-- 협력사 원천 명세 확인 후 물리 테이블·컬럼명을 확정. AS 이후 이름은 분석 입력 계약.
SELECT CAST(stdr_ymd AS CHAR) AS std_ymd,
    CAST(src_adstr_dong_cd AS CHAR) AS hcode, CAST(grid_id AS CHAR) AS id,
    CAST(cln_dv_cd AS CHAR) AS cln_dv_cd, CAST(cln_ctpv_cd AS CHAR) AS cln_cty_cd,
    CAST(cln_sgg_cd AS CHAR) AS cln_ssg_cd,
    CAST(induty_lclas_cd AS CHAR) AS ry_l_cd, CAST(induty_mlsfc_cd AS CHAR) AS ry_m_cd,
    CAST(induty_sclas_cd AS CHAR) AS ry_s_cd, CAST(gndr_cd AS CHAR) AS gender,
    CAST(age_cd AS CHAR) AS ages, CAST(nat_cd AS CHAR) AS nat_cd,
    use_amt AS amt, use_cnt AS cnt
FROM tn_card_cnsm_grid_stat
WHERE stdr_ymd >= :start_ymd AND stdr_ymd <= :end_ymd
  AND stdr_ymd >= :partition_start AND stdr_ymd <= :partition_end;
