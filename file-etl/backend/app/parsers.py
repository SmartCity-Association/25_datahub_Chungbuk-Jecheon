"""Bounded file profiling and streaming source readers.

Readers preserve source field values. Mapping, coercion and database transactions
belong to the ETL service. Geometry is emitted under ``__geometry__`` in WGS84.
"""
from __future__ import annotations

import codecs
import csv
import io
import math
import os
import re
import stat
import zipfile
from contextlib import ExitStack, contextmanager
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from itertools import islice
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterator

SAMPLE_SIZE = 100
SUPPORTED_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".geojson", ".shp", ".zip"}
MEMBER_EXTENSIONS = SUPPORTED_EXTENSIONS - {".zip"}
MAX_COLUMNS = 4096
MAX_EXCEL_BYTES = 256 * 1024 * 1024
ALIASES = {
    "행정구역": "region_name", "행정동코드": "administrative_code", "법정동코드": "legal_code",
    "시도명": "province_name", "시군구명": "city_name", "읍면동명": "district_name",
    "동리명": "locality_name", "생성일자": "created_date", "말소일자": "abolished_date",
    "위도": "latitude", "경도": "longitude", "시설명": "facility_name", "소재지": "address",
    "날짜/시간": "observed_date", "시군": "city_name", "구분": "category", "설치일": "installation_date",
}


class HeaderError(ValueError):
    """A file is readable but the selected tabular layout needs correction."""


def _scalar(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _scalar(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scalar(v) for v in value]
    return value


def _check_header(header_row: int) -> None:
    if isinstance(header_row, bool) or not isinstance(header_row, int) or not 1 <= header_row <= 10000:
        raise ValueError("헤더 행은 1~10000 사이의 정수여야 합니다.")


def _headers(values: list[Any]) -> list[str]:
    if len(values) > MAX_COLUMNS:
        raise ValueError(f"열 수가 지원 한도({MAX_COLUMNS})를 초과했습니다.")
    if not values or not any(v is not None and str(v).strip() for v in values):
        raise HeaderError("선택한 헤더 행이 비어 있습니다. 시트와 헤더 행을 변경해 주세요.")
    used: set[str] = set()
    result = []
    for index, value in enumerate(values, 1):
        base = re.sub(r"\s+", " ", str("" if value is None else value)).strip() or f"column_{index}"
        if base == "__geometry__":
            base = "source_geometry"
        name = base
        suffix = 2
        while name in used:
            name = f"{base}_{suffix}"
            suffix += 1
        used.add(name)
        result.append(name)
    return result


def _tabular(rows: Iterator[list[Any]], header_row: int) -> Iterator[dict[str, Any]]:
    _check_header(header_row)
    header = next(islice(rows, header_row - 1, header_row), None)
    if header is None:
        raise HeaderError("지정한 헤더 행이 파일에 없습니다.")
    names = _headers(list(header))
    for line_number, values in enumerate(rows, header_row + 1):
        if not any(v is not None and str(v).strip() for v in values):
            continue
        if len(values) > len(names) and any(v is not None and str(v).strip() for v in values[len(names):]):
            raise HeaderError(f"{line_number}행의 값 수가 헤더 열 수보다 많습니다. 구분자와 헤더 행을 확인하세요.")
        yield {name: _scalar(values[i]) if i < len(values) else None for i, name in enumerate(names)}


def _encoding(stream: BinaryIO) -> str:
    sample = stream.read(65536)
    stream.seek(0)
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    for encoding in ("utf-8", "cp949"):
        try:
            codecs.getincrementaldecoder(encoding)(errors="strict").decode(sample, final=False)
            return encoding
        except UnicodeDecodeError:
            continue
    raise ValueError("파일 인코딩을 읽을 수 없습니다. UTF-8 또는 CP949 파일로 저장해 주세요.")


def _delimiter(stream: BinaryIO, encoding: str, extension: str) -> str:
    sample = codecs.getincrementaldecoder(encoding)(errors="strict").decode(stream.read(65536), final=False)
    stream.seek(0)
    if extension == ".tsv":
        return "\t"
    try:
        return csv.Sniffer().sniff(sample, delimiters=",\t|;").delimiter
    except csv.Error:
        first = sample.splitlines()[0] if sample else ""
        return max((",", "\t", "|", ";"), key=lambda d: first.count(d))


def _csv_rows(stream: BinaryIO, extension: str, header_row: int) -> Iterator[dict]:
    encoding = _encoding(stream)
    delimiter = _delimiter(stream, encoding, extension)
    wrapper = io.TextIOWrapper(stream, encoding=encoding, newline="", errors="strict")
    try:
        yield from _tabular(iter(csv.reader(wrapper, delimiter=delimiter)), header_row)
    finally:
        wrapper.detach()


def _zip_members(archive: zipfile.ZipFile) -> list[str]:
    entries = archive.infolist()
    if len(entries) > 10000:
        raise ValueError("ZIP에 파일이 너무 많습니다(최대 10,000개).")
    limit = int(os.environ.get("MAX_ARCHIVE_BYTES", str(64 * 1024**3)))
    total = 0
    seen: set[str] = set()
    members = []
    for entry in entries:
        normalized = entry.filename.replace("\\", "/")
        path = PurePosixPath(normalized)
        if path.is_absolute() or ".." in path.parts or ":" in normalized or "\x00" in normalized:
            raise ValueError("ZIP 내부에 안전하지 않은 파일 경로가 있습니다.")
        if stat.S_ISLNK(entry.external_attr >> 16):
            raise ValueError("심볼릭 링크를 포함한 ZIP은 지원하지 않습니다.")
        if entry.flag_bits & 1:
            raise ValueError("암호화된 ZIP은 지원하지 않습니다.")
        if entry.filename in seen:
            raise ValueError("ZIP에 같은 이름의 파일이 중복되어 있습니다.")
        seen.add(entry.filename)
        total += entry.file_size
        if total > limit:
            raise ValueError(f"ZIP 비압축 용량이 서버 한도({limit / 1024**3:g} GiB)를 초과합니다.")
        if entry.file_size > 100 * 1024**2 and entry.file_size / max(1, entry.compress_size) > 1000:
            raise ValueError("ZIP 압축률이 비정상적으로 높습니다.")
        if not entry.is_dir() and path.suffix.lower() in MEMBER_EXTENSIONS and not normalized.startswith("__MACOSX/"):
            members.append(entry.filename)
    if not members:
        raise ValueError("ZIP 안에 지원하는 데이터 파일이 없습니다.")
    return members


@contextmanager
def _source(path: Path, filename: str, member: str | None = None):
    """Keep source handles alive; ZIP members remain streamed and are never extracted."""
    with ExitStack() as stack:
        extension = Path(filename).suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"지원하지 않는 파일 형식입니다: {extension or '(없음)'}")
        archive = None
        members = []
        if extension == ".zip":
            archive = stack.enter_context(zipfile.ZipFile(path))
            members = _zip_members(archive)
            chosen = member if member is not None else members[0]
            if chosen not in members:
                raise ValueError("선택한 ZIP 내부 파일이 없거나 지원하지 않는 형식입니다.")
            size = archive.getinfo(chosen).file_size
            stream = stack.enter_context(archive.open(chosen))
            extension = PurePosixPath(chosen.replace("\\", "/")).suffix.lower()
        else:
            if member:
                raise ValueError("ZIP이 아닌 파일에서는 내부 파일을 선택할 수 없습니다.")
            chosen = None
            size = path.stat().st_size
            stream = stack.enter_context(path.open("rb"))
        yield {"stream": stream, "extension": extension, "archive": archive, "members": members,
               "member": chosen, "path": path, "size": size, "stack": stack}


@contextmanager
def _excel(source: dict, sheet: str | None):
    stream = source["stream"]
    if source["size"] > MAX_EXCEL_BYTES:
        raise ValueError("Excel 파일은 256 MiB 이하로 업로드하세요. 대용량 자료는 CSV를 사용하세요.")
    if source["extension"] == ".xlsx":
        import openpyxl
        # XLSX is itself a ZIP; check declared decompressed size before parsing XML.
        with zipfile.ZipFile(stream) as check:
            if sum(i.file_size for i in check.infolist()) > 2 * 1024**3:
                raise ValueError("Excel 내부 데이터가 너무 큽니다. CSV로 변환해 주세요.")
        stream.seek(0)
        workbook = openpyxl.load_workbook(stream, read_only=True, data_only=True)
        try:
            sheets = workbook.sheetnames
            chosen = sheet or sheets[0]
            if chosen not in sheets:
                raise ValueError("선택한 Excel 시트가 없습니다.")
            ws = workbook[chosen]
            yield sheets, chosen, (list(row) for row in ws.iter_rows(values_only=True))
        finally:
            workbook.close()
    else:
        import xlrd
        # xlrd's BIFF reader needs a bounded workbook buffer; CSV/SHP are streamed.
        workbook = xlrd.open_workbook(file_contents=stream.read(MAX_EXCEL_BYTES + 1), on_demand=True)
        try:
            sheets = workbook.sheet_names()
            chosen = sheet or sheets[0]
            if chosen not in sheets:
                raise ValueError("선택한 Excel 시트가 없습니다.")
            ws = workbook.sheet_by_name(chosen)

            def rows():
                for row in range(ws.nrows):
                    values = []
                    for cell in ws.row(row):
                        if cell.ctype == xlrd.XL_CELL_DATE:
                            values.append(xlrd.xldate_as_datetime(cell.value, workbook.datemode).isoformat())
                        elif cell.ctype == xlrd.XL_CELL_ERROR:
                            values.append(xlrd.error_text_from_code.get(cell.value, "#ERROR"))
                        else:
                            values.append(cell.value)
                    yield values

            yield sheets, chosen, rows()
        finally:
            workbook.release_resources()


@lru_cache(maxsize=64)
def _geometry_transformer(source_crs: str):
    from pyproj import CRS, Transformer
    try:
        crs = CRS.from_user_input(source_crs)
        return None if crs == CRS.from_epsg(4326) else Transformer.from_crs(crs, 4326, always_xy=True)
    except Exception as error:
        raise ValueError("좌표계를 해석할 수 없습니다. EPSG 코드 또는 PRJ를 확인하세요.") from error


def _transform_geometry(geometry: Any, source_crs: str | None = None) -> dict | None:
    if geometry is None:
        return None
    if not isinstance(geometry, dict) or "type" not in geometry:
        raise ValueError("올바른 GeoJSON geometry가 아닙니다.")
    transformer = _geometry_transformer(source_crs or "EPSG:4326")

    def coordinates(value):
        if not isinstance(value, (list, tuple)) or not value:
            raise ValueError("GeoJSON 좌표가 비어 있거나 올바르지 않습니다.")
        if isinstance(value[0], (int, float, Decimal)):
            if len(value) < 2:
                raise ValueError("GeoJSON 좌표에는 X, Y가 모두 필요합니다.")
            x, y = float(value[0]), float(value[1])
            if transformer:
                x, y = transformer.transform(x, y, errcheck=True)
            if not math.isfinite(x) or not math.isfinite(y) or not -180 <= x <= 180 or not -90 <= y <= 90:
                raise ValueError("EPSG:4326 좌표 범위를 벗어납니다. 원본 좌표계를 지정하세요.")
            return [x, y] + [_scalar(v) for v in value[2:]]
        return [coordinates(v) for v in value]

    kind = geometry["type"]
    if kind == "GeometryCollection":
        return {"type": kind, "geometries": [_transform_geometry(g, source_crs) for g in geometry.get("geometries", [])]}
    if kind not in {"Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"}:
        raise ValueError(f"지원하지 않는 GeoJSON 도형입니다: {kind}")
    return {"type": kind, "coordinates": coordinates(geometry.get("coordinates"))}


def _json_records(stream: BinaryIO, source_crs: str | None, size: int = 0) -> Iterator[dict]:
    import ijson
    beginning = stream.read(4096)
    has_bom = beginning.startswith(codecs.BOM_UTF8)
    beginning = (beginning[3:] if has_bom else beginning).lstrip()
    stream.seek(3 if has_bom else 0)
    start = stream.tell()
    if beginning.startswith(b"["):
        prefix = "item"
    elif beginning.startswith(b"{"):
        prefix = ""
        candidate = None
        for path, event, value in ijson.parse(stream):
            if path == "" and event == "map_key":
                candidate = value if value in {"features", "records", "data"} else None
            elif candidate is not None and path == candidate:
                if event == "start_array":
                    prefix = f"{candidate}.item"
                    break
                candidate = None
        stream.seek(start)
    else:
        raise ValueError("JSON은 객체, 객체 배열 또는 GeoJSON FeatureCollection이어야 합니다.")
    if prefix == "" and size > 16 * 1024**2:
        raise ValueError("단일 JSON 객체는 16 MiB 이하여야 합니다. 대용량 자료는 객체 배열로 저장하세요.")
    for value in ijson.items(stream, prefix, use_float=True):
        if not isinstance(value, dict):
            raise ValueError("JSON 배열의 각 항목은 객체여야 합니다.")
        if value.get("type") == "Feature":
            props = value.get("properties") or {}
            if not isinstance(props, dict):
                raise ValueError("GeoJSON properties는 객체여야 합니다.")
            row = {str(k): _scalar(v) for k, v in props.items()}
            if "id" in value and "feature_id" not in row:
                row["feature_id"] = _scalar(value["id"])
            row["__geometry__"] = _transform_geometry(value.get("geometry"), source_crs)
        else:
            row = {str(k): _scalar(v) for k, v in value.items() if k != "__geometry__"}
        if len(row) > MAX_COLUMNS:
            raise ValueError(f"JSON 속성 수가 지원 한도({MAX_COLUMNS})를 초과했습니다.")
        yield row


@contextmanager
def _shape_reader(source: dict, source_crs: str | None = None):
    import shapefile
    from pyproj import CRS
    stack = source["stack"]
    archive = source["archive"]
    if archive:
        stem = str(PurePosixPath(source["member"]).with_suffix("")).lower()
        lookup = {name.lower(): name for name in archive.namelist()}

        def companion(extension, required=False):
            name = lookup.get(stem + extension)
            if name:
                return stack.enter_context(archive.open(name))
            if required:
                raise ValueError(f"SHP ZIP에 같은 이름의 {extension} 동반파일이 필요합니다.")
            return None
    else:
        path = source["path"]

        def companion(extension, required=False):
            target = path.with_suffix(extension)
            if target.is_file():
                return stack.enter_context(target.open("rb"))
            if required:
                raise ValueError(f"SHP는 {extension} 등 동반파일을 함께 ZIP으로 묶어 업로드하세요.")
            return None

    dbf = companion(".dbf", True)
    projection = companion(".prj")
    cpg = companion(".cpg")
    encoding = cpg.read(128).decode("ascii").strip() if cpg else "cp949"
    encoding = {"65001": "utf-8", "949": "cp949", "ANSI 949": "cp949"}.get(encoding.upper(), encoding)
    crs = source_crs or (projection.read(16384).decode("utf-8-sig").strip() if projection else None)
    if not crs:
        raise ValueError("SHP 좌표계가 없습니다. 파일 분석을 위해 같은 이름의 PRJ를 ZIP에 포함하세요.")
    try:
        parsed = CRS.from_user_input(crs)
        epsg = parsed.to_epsg()
        crs_name = f"EPSG:{epsg}" if epsg else parsed.to_string()
        reader = shapefile.Reader(shp=source["stream"], dbf=dbf, encoding=encoding, encodingErrors="strict")
    except Exception as error:
        raise ValueError(f"SHP 동반파일 또는 좌표계를 읽지 못했습니다: {error}") from error
    try:
        yield reader, crs_name, encoding
    finally:
        reader.close()


def _shape_rows(reader, source_crs: str) -> Iterator[dict]:
    names = _headers([field[0] for field in reader.fields[1:]])
    for item in reader.iterShapeRecords():
        row = {name: _scalar(value) for name, value in zip(names, item.record)}
        geometry = item.shape.__geo_interface__ if item.shape.shapeType else None
        row["__geometry__"] = _transform_geometry(geometry, source_crs)
        yield row


def iter_records(path: Path, filename: str, *, sheet: str | None = None, member: str | None = None,
                 header_row: int = 1, source_crs: str | None = None) -> Iterator[dict]:
    """Yield source rows without loading entire CSV, JSON arrays, ZIPs or SHPs."""
    _check_header(header_row)
    try:
        with _source(Path(path), filename, member) as source:
            extension = source["extension"]
            if extension in {".csv", ".tsv", ".txt"}:
                yield from _csv_rows(source["stream"], extension, header_row)
            elif extension in {".xlsx", ".xls"}:
                with _excel(source, sheet) as (_, _, rows):
                    yield from _tabular(rows, header_row)
            elif extension in {".json", ".geojson"}:
                yield from _json_records(source["stream"], source_crs, source["size"])
            elif extension == ".shp":
                with _shape_reader(source, source_crs) as (reader, crs, _):
                    yield from _shape_rows(reader, crs)
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"원천파일을 읽는 중 오류가 발생했습니다: {error}") from error


def _data_type(name: str, values: list[Any]) -> str:
    if re.search(r"(^id$|_id$|Id$|code|_cd$|Cd$|코드|번호|우편|전화|^pnu$|^C[123]$)", name, re.I):
        return "string"
    values = [v for v in values if v is not None and str(v).strip()]
    if not values:
        return "string"
    texts = [str(v).strip() for v in values]
    if re.search(r"(_ymd$|date|일자|날짜|설치일)", name, re.I) and all(re.fullmatch(r"\d{8}", t) for t in texts):
        try:
            for text in texts:
                datetime.strptime(text, "%Y%m%d")
            return "date"
        except ValueError:
            pass
    if re.search(r"(_ym$|년월|기준월)", name, re.I):
        return "string"
    if all(isinstance(v, bool) or t.lower() in {"true", "false"} for v, t in zip(values, texts)):
        return "boolean"
    # JSON consumers commonly use IEEE-754 doubles. PNU and other long codes
    # occur under generic source labels such as A1, so names alone are unsafe.
    # Keep 16+ digit integer-like values as strings unless explicitly remapped.
    for value, text in zip(values, texts):
        digits = text.replace(",", "").lstrip("+-")
        if (digits.isdigit() and len(digits) >= 16) or (
            isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)
            and math.isfinite(value) and abs(value) >= 10**15 and value == int(value)
        ):
            return "string"
    if any(re.fullmatch(r"0\d+", text) for text in texts):
        return "string"
    if all(re.fullmatch(r"[+-]?\d+(?:,\d{3})*", text) for text in texts):
        return "integer"
    try:
        if all(math.isfinite(float(text.replace(",", ""))) for text in texts):
            return "number"
    except (ValueError, TypeError):
        pass
    if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) for text in texts):
        try:
            for text in texts:
                date.fromisoformat(text)
            return "date"
        except ValueError:
            pass
    if all(re.match(r"\d{4}-\d{2}-\d{2}[ T]", text) for text in texts):
        try:
            for text in texts:
                datetime.fromisoformat(text)
            return "datetime"
        except ValueError:
            pass
    return "string"


def _suggested_name(name: str, index: int, used: set[str]) -> str:
    suggested = ALIASES.get(name)
    if not suggested:
        name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
        suggested = re.sub(r"[^a-zA-Z0-9_]+", "_", name).strip("_").lower()
        if not suggested or not suggested[0].isalpha():
            suggested = f"field_{index}"
    if suggested in {"id", "type", "location", "dataset_id", "__geometry__"}:
        suggested = "source_" + suggested
    base = suggested
    suffix = 2
    while suggested in used:
        suggested = f"{base}_{suffix}"
        suffix += 1
    used.add(suggested)
    return suggested


def analyze_file(path: Path, filename: str, *, sheet: str | None = None, member: str | None = None,
                 header_row: int = 1) -> dict:
    """Profile at most 100 data rows; counts and types are explicitly sample-based."""
    _check_header(header_row)
    result = {"format": Path(filename).suffix.lstrip(".").lower(), "encoding": None,
              "sheets": [], "members": [], "sheet": None, "member": None, "header_row": header_row,
              "columns": [], "preview": [], "sample_size": 0, "warnings": [], "source_crs": None,
              "has_geometry": False}
    try:
        with _source(Path(path), filename, member) as source:
            result["members"] = source["members"]
            result["member"] = source["member"]
            extension = source["extension"]
            if source["members"]:
                result["warnings"].append("ZIP은 선택한 내부 파일 한 개를 분석·적재합니다. 다른 파일은 별도 데이터셋으로 등록하세요.")
            if extension in {".csv", ".tsv", ".txt"}:
                result["encoding"] = _encoding(source["stream"])
                records = _csv_rows(source["stream"], extension, header_row)
                try:
                    sample = list(islice(records, SAMPLE_SIZE))
                finally:
                    records.close()
            elif extension in {".xlsx", ".xls"}:
                with _excel(source, sheet) as (sheets, chosen, rows):
                    result["sheets"], result["sheet"] = sheets, chosen
                    sample = list(islice(_tabular(rows, header_row), SAMPLE_SIZE))
                result["warnings"].append("Excel 제목·다단 헤더·합계행은 자동으로 의미를 판단하지 않습니다. 시트와 헤더 행, 미리보기를 확인하세요.")
            elif extension == ".shp":
                with _shape_reader(source) as (reader, crs, encoding):
                    result["source_crs"], result["encoding"] = crs, encoding
                    result["has_geometry"] = True
                    sample = list(islice(_shape_rows(reader, crs), SAMPLE_SIZE))
            else:
                sample = list(islice(_json_records(source["stream"], None, source["size"]), SAMPLE_SIZE))
                if extension == ".geojson":
                    result["source_crs"] = "EPSG:4326"
            result["sample_size"] = len(sample)
            if not sample:
                raise HeaderError("헤더 이후에 적재할 데이터 행이 없습니다.")
            result["has_geometry"] = result["has_geometry"] or any(r.get("__geometry__") is not None for r in sample)
            names = list(dict.fromkeys(name for row in sample for name in row if name != "__geometry__"))
            used: set[str] = set()
            for index, name in enumerate(names, 1):
                values = [row.get(name) for row in sample]
                examples = []
                for value in values:
                    if value is not None and value not in examples:
                        examples.append(value)
                    if len(examples) >= 3:
                        break
                result["columns"].append({"name": name, "suggested_name": _suggested_name(name, index, used),
                                          "data_type": _data_type(name, values),
                                          "nullable": any(v is None or v == "" for v in values), "sample": examples})
            result["preview"] = [{k: v for k, v in row.items() if k != "__geometry__"} for row in sample[:10]]
            result["warnings"].append(f"자료형과 결측 여부는 최대 {SAMPLE_SIZE}행 표본 기준입니다. 전체 적재 중 발견되는 오류는 작업 이력에 기록됩니다.")
            if any(name.startswith("column_") for name in names):
                result["warnings"].append("빈 헤더에 column_N 이름을 부여했습니다. 헤더 행을 다시 확인하세요.")
    except HeaderError as error:
        result["analysis_error"] = str(error)
        result["warnings"].append(str(error))
    except ValueError:
        raise
    except Exception as error:
        raise ValueError(f"파일 분석에 실패했습니다: {error}") from error
    return result
