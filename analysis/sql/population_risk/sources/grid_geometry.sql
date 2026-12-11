-- 임시 원천 스키마. 협력사 명세 수령 후 FROM/원천 컬럼을 수정하고 AS 별칭은 유지합니다.
SELECT adstr_dong_cd AS mois_dong_cd, adstr_dong_nm AS dong_nm, grid_id, utm_k_x AS utmk_xcrd, utm_k_y AS utmk_ycrd, ST_AsBinary(geom) AS geom FROM tn_adstr_dong_grid_stat;
