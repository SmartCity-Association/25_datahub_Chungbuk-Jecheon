"""Compact non-null string buffers without changing nullable-column semantics."""
from pathlib import Path


def compact_strings(path, kwargs):
    if set(kwargs) - {'columns', 'engine'}:
        return NotImplemented
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
    schema = pq.ParquetFile(path).schema_arrow
    strings = [field.name for field in schema
               if pa.types.is_string(field.type) or pa.types.is_large_string(field.type)]
    table = pq.read_table(path, columns=kwargs.get('columns'), read_dictionary=strings)
    nullable = [field.name for field in table.schema
                if (pa.types.is_string(field.type) or pa.types.is_large_string(field.type) or pa.types.is_dictionary(field.type))
                and table[field.name].null_count]
    frame = table.to_pandas(types_mapper=lambda kind: pd.ArrowDtype(kind)
                           if pa.types.is_dictionary(kind) else None)
    for name in nullable:
        frame[name] = table[name].cast(pa.string()).to_pandas()
    return frame


def settlement_monthly_totals(path, cfg, kwargs):
    """The settlement consumer only uses monthly district sums, not raw card rows."""
    from . import disk_group
    expected = ['crtr_ym', 'mois_dong_cd', 'utztn_amt']
    if set(kwargs) - {'columns', 'engine'} or set(kwargs.get('columns', expected)) != set(expected):
        return NotImplemented
    with disk_group.connection(Path(cfg['paths']['work_root']) / 'settlement_card_sums') as connection:
        relation = connection.read_parquet(str(path))
        relation.create_view('_input')
        kinds = dict(zip(relation.columns, map(str, relation.types)))
        integer = kinds['utztn_amt'] in ('TINYINT', 'SMALLINT', 'INTEGER', 'BIGINT', 'UTINYINT', 'USMALLINT', 'UINTEGER')
        dtype = 'BIGINT' if integer else 'DOUBLE'
        query = ('SELECT crtr_ym,mois_dong_cd,CAST(COALESCE(SUM(utztn_amt),0) AS ' + dtype +
                 ') AS utztn_amt FROM _input WHERE crtr_ym IS NOT NULL AND mois_dong_cd IS NOT NULL '
                 'GROUP BY crtr_ym,mois_dong_cd ORDER BY crtr_ym,mois_dong_cd')
        return connection.sql(query).fetchdf()[kwargs.get('columns', expected)]
