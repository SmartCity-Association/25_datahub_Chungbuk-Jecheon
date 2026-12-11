\set ON_ERROR_STOP on

-- Run as the FILE ETL role (default: etl_writer).
-- Supply the ready FILE ETL dataset ID with psql -v dataset_id=...
BEGIN;

SELECT set_config('cb_file_etl.dataset_id', :'dataset_id', true) AS dataset_id
\gset

DO $$
DECLARE
    target_id text := current_setting('cb_file_etl.dataset_id');
    missing_key text;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM datasrc.datasets WHERE id = target_id AND status = 'ready') THEN
        RAISE EXCEPTION 'Dataset % does not exist or is not ready', target_id;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM datasrc.records WHERE dataset_id = target_id) THEN
        RAISE EXCEPTION 'Dataset % has no records', target_id;
    END IF;
    SELECT required.key INTO missing_key
    FROM datasrc.records AS r
    CROSS JOIN unnest(ARRAY[
        'adstr_dong_cd', 'sg_cd', 'sg_nm', 'sgg_cd', 'sgg_nm', 'ctpv_nm', 'emd_nm',
        'stdr_yr', 'stdr_mm', 'gndr', 'age_no', 'popltn_cnt'
    ]) AS required(key)
    WHERE r.dataset_id = target_id
      AND nullif(btrim(r.properties ->> required.key), '') IS NULL
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Dataset % has a record with a missing or blank field: %', target_id, missing_key;
    END IF;
END
$$;

-- An existing view is not overwritten.
CREATE VIEW datasrc.v_analysis_resident_age AS
SELECT btrim(r.properties ->> 'adstr_dong_cd') AS adstr_dong_cd,
       btrim(r.properties ->> 'sg_cd') AS sg_cd,
       btrim(r.properties ->> 'sg_nm') AS sg_nm,
       btrim(r.properties ->> 'sgg_cd') AS sgg_cd,
       btrim(r.properties ->> 'sgg_nm') AS sgg_nm,
       btrim(r.properties ->> 'ctpv_nm') AS ctpv_nm,
       btrim(r.properties ->> 'emd_nm') AS emd_nm,
       btrim(r.properties ->> 'stdr_yr') AS stdr_yr,
       btrim(r.properties ->> 'stdr_mm') AS stdr_mm,
       btrim(r.properties ->> 'gndr') AS gndr,
       (r.properties ->> 'age_no')::smallint AS age_no,
       (r.properties ->> 'popltn_cnt')::bigint AS popltn_cnt,
       nullif(btrim(r.properties ->> 'reg_dt'), '')::timestamp AS reg_dt
FROM datasrc.records AS r
JOIN datasrc.datasets AS d ON d.id = r.dataset_id
WHERE r.dataset_id = :'dataset_id' AND d.status = 'ready';

-- Check casts on all selected rows before committing the view.
SELECT count(to_jsonb(v)) AS checked_rows
FROM datasrc.v_analysis_resident_age AS v;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM datasrc.v_analysis_resident_age
        GROUP BY adstr_dong_cd, stdr_yr, stdr_mm, gndr, age_no
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate resident input key (dong, year, month, gender, age)';
    END IF;
END
$$;

COMMIT;
