-- 협력사 원천 명세 확인 후 물리 테이블·컬럼명을 확정. AS 이후 이름은 분석 입력 계약.
SELECT poi_nm AS area_name, ST_AsBinary(geom) AS geom FROM tn_poi_area_info;
