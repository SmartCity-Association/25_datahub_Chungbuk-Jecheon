from __future__ import annotations

import csv
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, localcontext
import json
from pathlib import Path
import re
import sqlite3


class OutputLimitReached(Exception):
    """An explicitly requested sample is complete."""


def scalar(value, sql_type: str = ''):
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    numeric = re.fullmatch(r'numeric\((\d+),\s*(\d+)\)', sql_type)
    if numeric:
        number = Decimal(str(value))
        if number.is_finite():
            with localcontext() as ctx:
                ctx.prec = max(60, len(number.as_tuple().digits) + int(numeric[2]) + 5)
                number = number.quantize(Decimal(1).scaleb(-int(numeric[2])), rounding=ROUND_HALF_UP)
            integer_digits = max(0, number.adjusted() + 1) if number else 0
            if integer_digits > int(numeric[1]) - int(numeric[2]):
                raise ValueError(f'Numeric overflow for {sql_type}')
        return str(number)
    if isinstance(value, bool):
        return 'true' if value else 'false'
    return str(value)


def geometry_fields(row: dict, source_srid: int | None, target_srid: int = 4326):
    if 'geom_5186_wkb' not in row and 'geom_wkb' not in row:
        return row
    from pyproj import Transformer
    from shapely import from_wkb, make_valid, to_wkt
    from shapely.geometry import MultiPolygon
    from shapely.ops import transform

    def polygons(geom):
        if geom.geom_type == 'Polygon':
            return [geom]
        if hasattr(geom, 'geoms'):
            return [p for g in geom.geoms for p in polygons(g)]
        return []

    result = dict(row)
    if 'geom_5186_wkb' in row:
        local = MultiPolygon(polygons(make_valid(from_wkb(bytes.fromhex(row['geom_5186_wkb'])))))
        project = Transformer.from_crs(5186, 4326, always_xy=True).transform
        global_geom = MultiPolygon(polygons(make_valid(transform(project, local))))
        point = global_geom.representative_point()
        result.update(geom_5186='SRID=5186;' + to_wkt(local, rounding_precision=-1), geom_4326='SRID=4326;' + to_wkt(global_geom, rounding_precision=-1), lon=None if point.is_empty else point.x, lat=None if point.is_empty else point.y)
    else:
        geom = from_wkb(bytes.fromhex(row['geom_wkb']))
        srid = source_srid or 5179
        if srid != target_srid:
            geom = transform(Transformer.from_crs(srid, target_srid, always_xy=True).transform, geom)
        result['geom'] = f'SRID={target_srid};' + to_wkt(geom, rounding_precision=-1)
    return result


class OutputTable:
    def __init__(self, name, columns, directory: Path, schema: dict, null_token: str, baseline=None):
        self.name, self.columns, self.schema = name, list(columns), schema
        self.null_token = null_token
        self.baseline = baseline
        self.path = directory / (name + '.csv')
        self.rows = 0
        self.source_records = 0
        self.duplicates = 0
        self.updates = 0
        self.keys = schema.get('conflict_key') or schema.get('primary_key') or []
        self.keys = self.keys if all(k in columns for k in self.keys) else []
        self.action = schema.get('conflict_action', 'error')
        self.db = None
        self.stream = None
        self.writer = None
        if self.keys:
            # This is a temporary on-disk duplicate index, not an operational DB.
            self.db = sqlite3.connect(directory / (name + '.dedup.sqlite3'))
            self.db.execute('PRAGMA journal_mode=OFF')
            self.db.execute('PRAGMA cache_size=-65536')
            # Cluster by original input order so final export never sorts all JSON payloads.
            self.db.execute('CREATE TABLE entries (k TEXT NOT NULL UNIQUE, payload TEXT NOT NULL, seq INTEGER PRIMARY KEY)')
        else:
            self._open_csv()

    def _open_csv(self):
        self.stream = self.path.open('w', encoding='utf-8-sig', newline='')
        self.writer = csv.writer(self.stream, lineterminator='\n')
        self.writer.writerow(self.columns)

    def _write(self, values):
        self.writer.writerow([self.null_token if v is None else v for v in values])
        self.rows += 1

    def add(self, row, source_srid=None):
        if not isinstance(row, dict):
            row = dict(zip(self.columns, row, strict=True))
        if self.baseline:
            row = self.baseline.facility(self.name,row)
        geometry_type=self.schema.get('columns',{}).get('geom','')
        srid_match=re.search(r',\s*(\d+)\s*\)',geometry_type)
        target_srid=int(srid_match[1]) if srid_match else 4326
        row = geometry_fields(row, source_srid,target_srid)
        missing = set(self.columns) - row.keys()
        if missing:
            raise ValueError(f'{self.name}: output fields missing: {sorted(missing)}')
        values = [scalar(row[c], self.schema.get('columns', {}).get(c, '')) for c in self.columns]
        self.source_records += 1
        if self.db is None:
            self._write(values)
            return
        key_values = [values[self.columns.index(c)] for c in self.keys]
        if any(v is None for v in key_values):
            if self.keys == self.schema.get('primary_key'):
                raise ValueError(f'{self.name}: NULL in primary key {self.keys}')
            key = json.dumps(['NULL-UNIQUE', self.source_records])
        else:
            key = json.dumps(key_values, ensure_ascii=False, separators=(',', ':'))
        found = self.db.execute('SELECT payload, seq FROM entries WHERE k=?', (key,)).fetchone()
        if found is None:
            self.db.execute('INSERT INTO entries VALUES (?,?,?)', (key, json.dumps(values, ensure_ascii=False), self.source_records))
        elif self.action == 'nothing':
            self.duplicates += 1
        elif self.action == 'update':
            previous = json.loads(found[0])
            for c in self.schema.get('update_columns', []):
                if c in self.columns:
                    i = self.columns.index(c)
                    previous[i] = values[i]
            self.db.execute('UPDATE entries SET payload=? WHERE k=?', (json.dumps(previous, ensure_ascii=False), key))
            self.updates += 1
        else:
            raise ValueError(f'{self.name}: duplicate output key {dict(zip(self.keys, key_values))}')

    def finish(self):
        if self.db is not None:
            self.db.commit()
            self._open_csv()
            for (payload,) in self.db.execute('SELECT payload FROM entries ORDER BY seq'):
                self._write(json.loads(payload))
            self.db.close()
            self.db = None
        if self.stream is not None:
            self.stream.close()
            self.stream = None

    def close(self):
        if self.db is not None:
            self.db.close()
        if self.stream is not None:
            self.stream.close()


class FileOutput:
    def __init__(self, directory: Path, schemas: dict, *, allowed_tables=None, null_token='\\N', max_output_rows=None, medical_files=(), baseline=None):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.schemas, self.allowed_tables = schemas, allowed_tables
        self.null_token, self.max_output_rows = null_token, max_output_rows
        self.tables = {}
        self.emitted_records = 0
        self.closed = False
        self.medical_files = medical_files
        self.baseline = baseline

    def channel(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def close(self):
        # Original batch loops close their channel; the runner owns finalization.
        pass

    def write_rows(self, name, columns, batch, source_srid=None):
        name = name.rsplit('.', 1)[-1]
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name):
            raise ValueError('Invalid output name')
        if self.allowed_tables is not None and name not in self.allowed_tables:
            return len(batch)
        if name not in self.tables:
            self.tables[name] = OutputTable(name, columns, self.directory, self.schemas.get(name, {}), self.null_token,self.baseline)
        table = self.tables[name]
        if list(columns) != table.columns:
            raise ValueError(f'{name}: column order changed within a run')
        for row in batch:
            if self.max_output_rows is not None and self.emitted_records >= self.max_output_rows:
                raise OutputLimitReached()
            table.add(row, source_srid)
            self.emitted_records += 1
        return len(batch)

    def medical_industry_names(self, _files):
        from .sources import read_csv
        if len(self.medical_files) != 2:
            raise ValueError('Hospital and clinic source CSVs are required for medical-industry correction')
        names = {}
        for path in self.medical_files:
            for row in read_csv(path):
                normalized = {re.sub(r'[^a-z0-9가-힣]', '', k.lower()): v for k, v in row.items() if k}
                key = (normalized.get('mngno') or normalized.get('관리번호') or '').strip()
                value = (normalized.get('bzstatsenm') or normalized.get('업태구분명') or '').strip()
                if key and value:
                    names.setdefault(key, set()).add(value)
        conflicts = {k for k, v in names.items() if len(v) > 1}
        if conflicts:
            for path in _files:
                for row in read_csv(path):
                    if (row.get('관리번호') or '').strip() in conflicts:
                        raise ValueError('Conflicting medical-industry names in source files')
        return {k: next(iter(v)) for k, v in names.items() if len(v) == 1}

    def finish(self):
        for table in self.tables.values():
            table.finish()
        return [{'name': name, 'columns': table.columns, 'rows': table.rows, 'source_records': table.source_records, 'duplicates_ignored': table.duplicates, 'updates': table.updates, 'file': str(table.path)} for name, table in self.tables.items()]

    def abort(self):
        for table in self.tables.values():
            table.close()
