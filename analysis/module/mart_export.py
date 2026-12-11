"""Serialize model outputs using the previously delivered mart contracts."""

import csv
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


def to_db_scale(number, db_type):
    """DB 자료형의 소수 자릿수로 반올림(0.5 올림). DB에 저장되는 값과 같게 맞춘다.

    자료형 표준화로 일부 컬럼의 소수 자릿수가 줄어(예: NUMERIC(15,0)) 원값을 그대로 쓰면
    CSV 검사에서 정밀도 초과가 된다. 정수형(INTEGER 등)은 소수가 있으면 반올림한다.
    """
    import re
    from decimal import ROUND_HALF_UP
    if number is None or not isinstance(number, Decimal):
        return number
    match = re.fullmatch(r'(?:NUMERIC|DECIMAL)\(\d+,\s*(\d+)\)', db_type.upper())
    scale = int(match[1]) if match else (0 if db_type.upper() in ('INTEGER', 'BIGINT', 'SMALLINT') else None)
    if scale is None:
        return number
    return number.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)


def read_excel_records(path):
    from openpyxl import load_workbook
    namespace={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    workbook=load_workbook(path,read_only=True,data_only=False)
    try:
        with ZipFile(path) as archive:
            sheet=ElementTree.fromstring(archive.read('xl/worksheets/sheet1.xml'))
            numeric={}
            for cell in sheet.findall('.//m:sheetData/m:row/m:c',namespace):
                if cell.find('m:f',namespace) is not None:
                    raise ValueError('A result mart contains an Excel formula')
                value=cell.find('m:v',namespace)
                if cell.get('t','n')=='n' and value is not None and value.text:
                    numeric[cell.get('r')]=Decimal(value.text)
            rows=[]
            for row in workbook.active.iter_rows():
                if any(c.value is not None for c in row):
                    rows.append([numeric.get(getattr(c,'coordinate',''),c.value) for c in row])
        return [dict(zip(rows[0],r)) for r in rows[1:]]
    finally:
        workbook.close()


def blank(value):
    if value is None or (isinstance(value, str) and value == ''):
        return True
    try:
        import pandas as pd
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def flag(value):
    if blank(value):
        return None
    text = str(value).strip()
    if text.upper() in ('Y', 'TRUE') or text in ('1', '1.0'):
        return 'Y'
    if text.upper() in ('N', 'FALSE') or text in ('0', '0.0'):
        return 'N'
    raise ValueError('Invalid boolean flag; no automatic value correction is applied')


def transform_records(records, table):
    result = []
    for ordinal, row in enumerate(records, 1):
        output = {}
        for column in table['columns']:
            kind = column.get('transform', 'identity')
            source = column.get('source')
            if source and source not in row:
                raise ValueError(f'Missing mart column: {table["source"]}.{source}')
            value = row.get(source) if source else None
            target = column['target']
            if kind == 'row_number':
                value = ordinal
            elif kind == 'derived_region':
                value = str(row[column['region_code_source']])[:5]
            elif kind == 'region_name':
                city = row.get('sgg_nm')
                value = city if blank(value) else str(value)
                if not blank(city) and not blank(value) and not str(value).startswith(str(city)):
                    value = str(city) + ' ' + str(value)
            elif kind in ('bool_yn', 'flag_yn'):
                value = flag(value)
            elif kind == 'date8':
                value = None if blank(value) else str(value).replace('-', '').replace('/', '')[:8]
            elif kind not in ('identity', 'integral'):
                raise ValueError('Unsupported mart transform: '+kind)
            if blank(value):
                output[target] = None
            elif column['db_type'].startswith(('NUMERIC', 'DECIMAL', 'BIGINT', 'INTEGER', 'SMALLINT')):
                number = Decimal(str(value))
                if not number.is_finite():
                    raise ValueError('Non-finite mart number')
                if kind == 'integral' and number != number.to_integral_value():
                    raise ValueError('A store count is not an integer')
                output[target] = to_db_scale(number, column['db_type'])
            elif column['db_type'].startswith('CHAR(') and str(value).endswith('.0'):
                output[target] = str(value)[:-2]
            else:
                output[target] = str(value)
        result.append(output)
    keys = table['pk']
    identities = [tuple(r[k] for k in keys) for r in result]
    if len(set(identities)) != len(identities):
        raise ValueError('Duplicate standardized mart keys: '+table['target'])
    return result


class MartExporter:
    def __init__(self, contract_path, model, output_dir):
        data = json.loads(Path(contract_path).read_text(encoding='utf-8'))
        self.tables = {t['source']: t for t in data['models'][model]}
        self.output_dir = Path(output_dir)

    def export(self, frame, original_path):
        if not isinstance(original_path, (str, Path)):
            return None
        table = self.tables.get(Path(original_path).stem)
        if table is None:
            return None
        # Match the prior handover: preserve Excel's stored numeric text, not a float reread.
        records=read_excel_records(original_path) if Path(original_path).suffix.lower()=='.xlsx' and Path(original_path).is_file() else frame.to_dict(orient='records')
        if table['source'] == 'tb_infra_status':
            # 정주환경 시군·충북평균 행 값 채움(분석 담당 회신 2026-11-23). 출력 단계라 지수·순위에는 영향 없음
            import pandas as pd
            from .pipeline import load_core
            fill_infra_summary = load_core('settlement_fill').fill_infra_summary
            records = fill_infra_summary(pd.DataFrame(records)).to_dict(orient='records')
        rows = transform_records(records, table)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        path = self.output_dir / (table['target']+'.csv')
        with path.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=[c['target'] for c in table['columns']])
            writer.writeheader()
            writer.writerows(rows)
        return path
