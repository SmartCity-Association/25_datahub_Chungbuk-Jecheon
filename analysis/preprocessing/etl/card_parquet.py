"""Batch the existing card import contract directly into analysis-input Parquet."""
import importlib.util
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import zipfile


def engine_module(root):
    src = str(root / 'src')
    if src not in sys.path:
        sys.path.insert(0, src)
    name = '_bundled_card_transformer'
    spec = importlib.util.spec_from_file_location(name, root / 'transformers/tn_card_cnsm_grid_stat.py')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def project(connection, engine, maps, *, initialize=True):
    import pandas as pd
    from .sink import scalar

    def number(value):
        value = engine.parse_decimal(value)
        return None if value is None else scalar(value, 'numeric(20, 0)')

    if initialize:
        connection.create_function('_card_number', number, parameters=['VARCHAR'], return_type='VARCHAR',
                                   null_handling='special')
    definitions = {
        '_merchant': ([{'src_adstr_dong_cd': k, **v} for k, v in maps.merchant_admin.items()],
                      ['src_adstr_dong_cd', 'adstr_dong_nm', 'ctpv_cd', 'ctpv_nm', 'sgg_cd', 'sgg_nm']),
        '_industry': ([dict(zip(['induty_lclas_cd', 'induty_mlsfc_cd', 'induty_sclas_cd'], k), **v)
                       for k, v in maps.industry.items()],
                      ['induty_lclas_cd', 'induty_mlsfc_cd', 'induty_sclas_cd', 'induty_lclas_nm',
                       'induty_mlsfc_nm', 'induty_sclas_nm']),
        '_nation': ([{'nat_cd': k, 'nat_nm': v} for k, v in maps.nation.items()], ['nat_cd', 'nat_nm']),
        '_region': ([{'cln_ctpv_cd': k[0], 'cln_sgg_cd': k[1], **v} for k, v in maps.client_region.items()],
                    ['cln_ctpv_cd', 'cln_sgg_cd', 'cln_ctpv_nm', 'cln_sgg_nm']),
        '_province': ([{'cln_ctpv_cd': k, 'cln_ctpv_nm': v} for k, v in maps.client_ctpv.items()],
                      ['cln_ctpv_cd', 'cln_ctpv_nm']),
        '_client': ([{'cln_dv_cd': k, 'cln_dv_nm': v} for k, v in engine.CLIENT_TYPE_NAMES.items()],
                    ['cln_dv_cd', 'cln_dv_nm']),
        '_gender': ([{'gndr_cd': k, 'gndr_nm': v} for k, v in engine.GENDER_NAMES.items()], ['gndr_cd', 'gndr_nm']),
        '_age': ([{'age_cd': k, 'age_nm': v} for k, v in engine.AGE_NAMES.items()], ['age_cd', 'age_nm'])}
    if initialize:
        for name, (rows, columns) in definitions.items():
            connection.register(name, pd.DataFrame(rows, columns=columns).astype('string'))

    def blank(column):
        return f"CASE WHEN lower(trim({column})) IN ('', 'nan', 'none', 'null') THEN NULL ELSE trim({column}) END"

    def code(column):
        return f"regexp_replace({blank(column)}, '^([0-9]+)\\.0+$', '\\1')"

    def numeric(column):
        # Provider integers need no Python callback; exceptional forms retain the exact old parser.
        return (f"CASE WHEN regexp_full_match(trim({column}), '[+-]?[0-9]{{1,20}}') "
                f"THEN CAST(trim({column}) AS DECIMAL(20,0)) "
                f"ELSE CAST(_card_number({column}) AS DECIMAL(20,0)) END")

    columns = {
        '_day': "regexp_replace(coalesce(STD_YMD,''), '[^0-9]', '', 'g')",
        '_hcode': "regexp_replace(coalesce(HCODE,''), '[^0-9]', '', 'g')",
        'grid_id': blank('ID'), 'cln_dv_cd': code('CLN_DV_CD'), 'cln_ctpv_cd': code('CLN_CTY_CD'),
        '_cln_sgg_cd': code('CLN_SSG_CD'), 'induty_lclas_cd': blank('RY_L_CD'),
        'induty_mlsfc_cd': blank('RY_M_CD'), 'induty_sclas_cd': blank('RY_S_CD'),
        'gndr_cd': code('GENDER'), 'age_cd': code('AGES'), 'nat_cd': blank('NAT_CD'),
        'use_amt': numeric('AMT'), 'use_cnt': numeric('CNT')}
    connection.sql('SELECT ' + ','.join(f'{value} AS {key}' for key, value in columns.items()) +
                   ' FROM _card_raw').create_view('_card_clean')
    required = ['grid_id', 'cln_dv_cd', 'cln_ctpv_cd', '_cln_sgg_cd', 'induty_lclas_cd',
                'induty_mlsfc_cd', 'induty_sclas_cd', 'gndr_cd', 'age_cd', 'use_amt', 'use_cnt']
    connection.sql("""
        SELECT *, _day AS stdr_ymd, CAST(try_strptime(_day,'%Y%m%d') AS DATE) AS stdr_dt,
            left(_day,4) AS stdr_yr, substring(_day,5,2) AS stdr_mm,
            left(_hcode,8) AS src_adstr_dong_cd,
            CASE WHEN length(_hcode)=8 THEN _hcode || '00' ELSE _hcode END AS adstr_dong_cd,
            nullif(_cln_sgg_cd,'x') AS cln_sgg_cd
        FROM _card_clean WHERE length(_day)=8 AND try_strptime(_day,'%Y%m%d') IS NOT NULL
            AND length(_hcode) IN (8,10) AND """ + ' AND '.join(c + ' IS NOT NULL' for c in required)
    ).create_view('_card_valid')
    output = {name: 'c.' + name for name in engine.INSERT_COLUMNS}
    for name in ['adstr_dong_nm', 'ctpv_cd', 'ctpv_nm', 'sgg_cd', 'sgg_nm']:
        output[name] = 'm.' + name
    for name in ['induty_lclas_nm', 'induty_mlsfc_nm', 'induty_sclas_nm']:
        output[name] = 'i.' + name
    output.update(cln_dv_nm='v.cln_dv_nm', gndr_nm='g.gndr_nm', age_nm='a.age_nm', nat_nm='n.nat_nm',
                  cln_ctpv_nm='coalesce(r.cln_ctpv_nm,p.cln_ctpv_nm)', cln_sgg_nm='r.cln_sgg_nm')
    sql = 'SELECT ' + ','.join(f'{value} AS {name}' for name, value in output.items()) + """
        FROM _card_valid c
        LEFT JOIN _merchant m USING(src_adstr_dong_cd)
        LEFT JOIN _industry i USING(induty_lclas_cd,induty_mlsfc_cd,induty_sclas_cd)
        LEFT JOIN _nation n USING(nat_cd)
        LEFT JOIN _region r ON c.cln_ctpv_cd=r.cln_ctpv_cd AND c.cln_sgg_cd=r.cln_sgg_cd
            AND c.cln_ctpv_cd <> 'x' AND c._cln_sgg_cd <> 'x'
        LEFT JOIN _province p ON c.cln_ctpv_cd=p.cln_ctpv_cd
        LEFT JOIN _client v USING(cln_dv_cd)
        LEFT JOIN _gender g USING(gndr_cd)
        LEFT JOIN _age a USING(age_cd)
    """
    return connection.sql(sql)


@contextmanager
def source_stream(file, member):
    if member is None:
        with file.open('rb') as source:
            yield source
    else:
        with zipfile.ZipFile(file) as archive, archive.open(member) as source:
            yield source


def transform(files, root, codebook, work, *, block_size=16 * 1024 * 1024):
    import duckdb
    import pyarrow.compute as pc
    import pyarrow.csv as arrow_csv
    import pyarrow as pa
    import pyarrow.parquet as pq
    from .sources import canonical, encoding_of
    engine = engine_module(root)
    maps = engine.load_code_maps(codebook)
    paths = []
    for file in files:
        if file.suffix.lower() == '.zip':
            with zipfile.ZipFile(file) as archive:
                members = sorted(m.filename for m in archive.infolist() if m.filename.lower().endswith(('.txt', '.csv')))
                if not members:
                    raise ValueError('카드소비 ZIP에 TXT/CSV가 없습니다: ' + file.name)
                paths.extend((file, member) for member in members)
        else:
            paths.append((file, None))
    connection = duckdb.connect(config={'threads': 2, 'memory_limit': '2GB',
                                        'temp_directory': str(work / 'duckdb')})
    writer = None
    source_rows = output_rows = 0
    months = set()
    target = work / 'card_input.parquet'
    initialize = True
    try:
        for path, member in paths:
            with source_stream(path, member) as source:
                encoding = encoding_of(source)
                header = source.readline().decode(encoding)
                source.seek(0)
                delimiter = '|' if header.count('|') > header.count(',') else '\t' if header.count('\t') > header.count(',') else ','
                names = header.rstrip('\r\n').split(delimiter)
                aliases = {canonical(name): name for name in engine.SOURCE_COLUMNS}
                normalized = [aliases.get(canonical(name), name) for name in names]
                engine.validate_header(normalized, Path(member or path.name))
                if len(set(normalized)) != len(normalized):
                    raise ValueError('카드소비 원본 헤더가 중복됩니다.')
                reader = arrow_csv.open_csv(source,
                    read_options=arrow_csv.ReadOptions(block_size=block_size, encoding=encoding),
                    parse_options=arrow_csv.ParseOptions(delimiter=delimiter),
                    convert_options=arrow_csv.ConvertOptions(column_types={name: pa.string() for name in names},
                                                            strings_can_be_null=True, null_values=['']))
                for batch in reader:
                    source_rows += batch.num_rows
                    connection.register('_card_raw', pa.Table.from_batches([batch]).rename_columns(normalized))
                    table = project(connection, engine, maps, initialize=initialize).to_arrow_table()
                    initialize = False
                    if table.num_rows:
                        if writer is None:
                            writer = pq.ParquetWriter(target, table.schema, compression='zstd')
                        writer.write_table(table)
                        output_rows += table.num_rows
                        months.update(pc.unique(pc.utf8_slice_codeunits(table['stdr_ymd'], 0, 6)).to_pylist())
                    print(json.dumps({'phase': 'card_raw_preprocessing', 'source_rows': source_rows,
                                      'output_rows': output_rows}, ensure_ascii=False), flush=True)
        if not output_rows:
            raise ValueError('카드소비 전처리 결과가 비어 있습니다.')
        (work / 'preprocess.log').write_text(json.dumps({'source_rows': source_rows, 'output_rows': output_rows,
            'skipped_rows': source_rows - output_rows, 'months': sorted(months),
            'input': [path.name + (':' + member if member else '') for path, member in paths]},
            ensure_ascii=False, indent=2), encoding='utf-8')
        return target
    finally:
        if writer is not None:
            writer.close()
        connection.close()
