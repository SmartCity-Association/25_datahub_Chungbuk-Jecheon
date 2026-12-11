"""Stream provider OD files using the existing loader's normalization contract."""
import importlib.util
import json
from pathlib import Path
import sys
import zipfile

from .card_parquet import source_stream


def engine_module(root):
    src = str(root / 'src')
    if src not in sys.path:
        sys.path.insert(0, src)
    spec = importlib.util.spec_from_file_location('_bundled_movement_transformer',
        root / 'transformers/tn_living_mvmn_od_stat.py')
    engine = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = engine
    spec.loader.exec_module(engine)
    return engine


def register_maps(connection, engine, maps):
    from dataclasses import asdict
    import pandas as pd
    from .sink import scalar

    def number(value):
        value = engine.parse_decimal(value)
        return None if value is None else scalar(value, 'numeric(18, 2)')

    connection.create_function('_od_number', number, parameters=['VARCHAR'], return_type='VARCHAR',
                               null_handling='special')
    columns = list(engine.RegionInfo.__dataclass_fields__)
    for name, data in (('_od_admin', maps.admin_by_code), ('_od_sgg', maps.sgg_by_code)):
        rows = [{'code': code, **asdict(info)} for code, info in data.items()]
        connection.register(name, pd.DataFrame(rows, columns=['code', *columns]).astype('string'))
    for name, key, data in (('_od_weekday', 'wkday_cd', engine.WEEKDAY_NAMES),
            ('_od_purpose', 'mvmn_prps_cd', engine.PURPOSE_NAMES),
            ('_od_transport', 'trnsport_mns_cd', engine.TRANSPORT_NAMES),
            ('_od_gender', 'gndr_cd', engine.GENDER_NAMES), ('_od_age', 'age_cd', engine.AGE_NAMES)):
        connection.register(name, pd.DataFrame(list(data.items()), columns=[key, key[:-3] + '_nm']).astype('string'))


def project(connection, engine, unit):
    def blank(column):
        return f"CASE WHEN lower(trim({column})) IN ('','nan','none','null') THEN NULL ELSE trim({column}) END"

    def code(column):
        return f"regexp_replace({blank(column)}, '^([0-9]+)\\.0+$', '\\1')"

    def digits(column):
        return f"regexp_replace(coalesce({column},''), '[^0-9]', '', 'g')"

    raw_origin = 'O_ADMI_CD' if unit == 'ADM' else 'O_SGG_CD'
    raw_destination = 'D_ADMI_CD' if unit == 'ADM' else 'D_SGG_CD'
    amount = ("CASE WHEN regexp_full_match(trim(CNT),'[+-]?[0-9]{1,16}(\\.[0-9]{1,2})?') "
              "THEN CAST(trim(CNT) AS DECIMAL(18,2)) ELSE CAST(_od_number(CNT) AS DECIMAL(18,2)) END")
    clean = {'stdr_ym': digits('ETL_YM'), 'wkday_cd': blank('WEEKDAY'),
             '_o_hour': digits('O_TIME_CD'), '_d_hour': digits('D_TIME_CD'),
             '_origin': digits(raw_origin), '_destination': digits(raw_destination),
             'mvmn_prps_cd': code('PURPOSE'), 'trnsport_mns_cd': code('TRANS'),
             'gndr_cd': blank('SEX_CD'), '_age': code('AGE_CD'), 'mvmn_popltn_cnt': amount}
    connection.sql('SELECT ' + ','.join(f'{v} AS {k}' for k, v in clean.items()) +
                   ' FROM _od_raw').create_view('_od_clean')
    region_length = 'IN (8,10)' if unit == 'ADM' else '=5'
    region = lambda col: (f"CASE WHEN length({col})=8 THEN {col}||'00' ELSE {col} END"
                          if unit == 'ADM' else col)
    connection.sql(f"""
        SELECT *, lpad(CAST(CAST(_o_hour AS INTEGER) AS VARCHAR),2,'0') AS o_tmzon_cd,
            lpad(CAST(CAST(_d_hour AS INTEGER) AS VARCHAR),2,'0') AS d_tmzon_cd,
            CASE WHEN regexp_full_match(_age,'0*[0-9]{{1,2}}')
                THEN lpad(CAST(CAST(_age AS BIGINT) AS VARCHAR),2,'0') ELSE _age END AS age_cd,
            {region('_origin')} AS _o_code, {region('_destination')} AS _d_code
        FROM _od_clean WHERE length(stdr_ym)=6 AND try_cast(right(stdr_ym,2) AS INTEGER) BETWEEN 1 AND 12
          AND try_cast(_o_hour AS INTEGER) BETWEEN 0 AND 23 AND try_cast(_d_hour AS INTEGER) BETWEEN 0 AND 23
          AND length(_origin) {region_length} AND length(_destination) {region_length}
          AND mvmn_popltn_cnt IS NOT NULL
    """).create_view('_od_valid')
    output = {name: 'c.' + name for name in engine.INSERT_COLUMNS}
    output.update(spatial_unit_se_cd=f"'{unit}'", spatial_unit_se_nm="'행정동'" if unit == 'ADM' else "'시군구'",
                  wkday_nm='w.wkday_nm', mvmn_prps_nm='p.mvmn_prps_nm',
                  trnsport_mns_nm='t.trnsport_mns_nm', gndr_nm='g.gndr_nm', age_nm='a.age_nm')
    region_table = '_od_admin' if unit == 'ADM' else '_od_sgg'
    for prefix in ('o', 'd'):
        admin = f'c._{prefix}_code'
        output[prefix + '_src_rgn_cd'] = f'left(c._{prefix}_code,8)' if unit == 'ADM' else admin
        for name in ('ctpv_cd', 'ctpv_nm', 'sg_cd', 'sg_nm', 'sgg_cd', 'sgg_nm', 'emd_nm'):
            value = prefix + '.' + name
            if name in ('ctpv_cd', 'sgg_cd'):
                value = f"coalesce({value}, left({admin},{2 if name == 'ctpv_cd' else 5}))"
            output[prefix + '_' + name] = value
        output[prefix + '_src_adstr_dong_cd'] = f'left({admin},8)' if unit == 'ADM' else 'NULL::VARCHAR'
        output[prefix + '_adstr_dong_cd'] = admin if unit == 'ADM' else 'NULL::VARCHAR'
        if unit == 'SGG':
            output[prefix + '_emd_nm'] = 'NULL::VARCHAR'
    return connection.sql('SELECT ' + ','.join(f'{v} AS {k}' for k, v in output.items()) + f"""
        FROM _od_valid c
        JOIN _od_weekday w USING(wkday_cd) JOIN _od_purpose p USING(mvmn_prps_cd)
        JOIN _od_transport t USING(trnsport_mns_cd) JOIN _od_gender g USING(gndr_cd)
        JOIN _od_age a USING(age_cd)
        LEFT JOIN {region_table} o ON c._o_code=o.code LEFT JOIN {region_table} d ON c._d_code=d.code
    """)


def transform(files, root, mapping, work, *, spatial_units=('ADM', 'SGG'), block_size=16 * 1024 * 1024):
    import duckdb
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.csv as arrow_csv
    import pyarrow.parquet as pq
    from .sources import canonical, encoding_of
    engine = engine_module(root)
    maps = engine.load_region_maps(mapping)
    connection = duckdb.connect(config={'threads': 2, 'memory_limit': '2GB',
                                        'temp_directory': str(work / 'duckdb')})
    register_maps(connection, engine, maps)
    target = work / 'movement_input.parquet'
    writer = None
    source_rows = output_rows = 0
    months = set()
    sources = []
    try:
        for file in files:
            if file.suffix.lower() == '.zip':
                with zipfile.ZipFile(file) as archive:
                    members = sorted(n for n in archive.namelist() if n.lower().endswith('.csv'))
            elif file.suffix.lower() == '.csv':
                members = [None]
            else:
                continue
            for member in members:
                name = Path(member or file.name)
                kind = engine.infer_file_kind(name)
                if kind is None or kind[0] not in spatial_units:
                    continue
                unit, month = kind
                with source_stream(file, member) as stream:
                    encoding = encoding_of(stream)
                    header = stream.readline().decode(encoding).rstrip('\r\n')
                    stream.seek(0)
                    delimiter = '|' if header.count('|') > header.count(',') else ','
                    names = header.split(delimiter)
                    required = engine.ADM_SOURCE_COLUMNS if unit == 'ADM' else engine.SGG_SOURCE_COLUMNS
                    aliases = {canonical(n): n for n in required}
                    normalized = [aliases.get(canonical(n), n) for n in names]
                    engine.validate_header(normalized, name, unit)
                    reader = arrow_csv.open_csv(stream,
                        read_options=arrow_csv.ReadOptions(block_size=block_size, encoding=encoding),
                        parse_options=arrow_csv.ParseOptions(delimiter=delimiter),
                        convert_options=arrow_csv.ConvertOptions(column_types={n: pa.string() for n in names},
                            strings_can_be_null=True, null_values=['']))
                    for batch in reader:
                        source_rows += batch.num_rows
                        connection.register('_od_raw', pa.Table.from_batches([batch]).rename_columns(normalized))
                        table = project(connection, engine, unit).to_arrow_table()
                        if table.num_rows:
                            if writer is None:
                                writer = pq.ParquetWriter(target, table.schema, compression='zstd')
                            writer.write_table(table)
                            output_rows += table.num_rows
                            months.update(pc.unique(table['stdr_ym']).to_pylist())
                sources.append(file.name + (':' + member if member else ''))
                print(json.dumps({'phase': 'movement_raw_preprocessing', 'month': month, 'unit': unit,
                    'source_rows': source_rows, 'output_rows': output_rows}, ensure_ascii=False), flush=True)
        if not output_rows:
            raise ValueError('생활이동 원본 전처리 결과가 없습니다.')
        (work / 'preprocess.log').write_text(json.dumps({'source_rows': source_rows,
            'output_rows': output_rows, 'skipped_rows': source_rows - output_rows,
            'months': sorted(months), 'spatial_units': list(spatial_units), 'input': sources},
            ensure_ascii=False, indent=2), encoding='utf-8')
        return target
    finally:
        if writer is not None:
            writer.close()
        connection.close()
