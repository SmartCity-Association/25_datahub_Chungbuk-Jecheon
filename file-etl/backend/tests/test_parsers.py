"""Regression checks for source quirks and upload/parser boundaries."""
from __future__ import annotations

import codecs
import json
import zipfile
from itertools import islice

import openpyxl
import pytest
import shapefile
from pyproj import CRS

from app.parsers import analyze_file, iter_records


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp949", "utf-16"])
def test_korean_encodings_preserve_codes_and_quoted_newlines(tmp_path, encoding):
    path = tmp_path / "source.csv"
    path.write_bytes('행정동코드,시설명,값,빈열\n00123,"한글 시설\n두 번째 줄","1,230",\n'.encode(encoding))
    analysis = analyze_file(path, path.name)
    assert analysis["encoding"] == encoding
    assert analysis["columns"][0]["data_type"] == "string"
    assert analysis["preview"][0] == {"행정동코드": "00123", "시설명": "한글 시설\n두 번째 줄", "값": "1,230", "빈열": ""}
    assert analysis["columns"][-1]["nullable"] is True


def test_extension_does_not_override_pipe_delimiter(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text("PNU|AMT|AGES\n1111010100100040014|105472|06\n", encoding="utf-8")
    result = analyze_file(path, path.name)
    assert len(result["columns"]) == 3
    assert result["columns"][0]["data_type"] == "string"
    assert result["columns"][2]["data_type"] == "string"
    assert result["preview"][0]["AGES"] == "06"


def test_invalid_header_and_extra_values_fail_instead_of_discarding_data(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text("a,b\n1,2,3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="헤더 열 수"):
        list(iter_records(path, path.name))
    analysis = analyze_file(path, path.name)
    assert analysis["columns"] == []
    assert "헤더 열 수" in analysis["analysis_error"]
    for row in [0, -1, 10001, True, 1.5]:
        with pytest.raises(ValueError, match="헤더 행"):
            analyze_file(path, path.name, header_row=row)
    assert "헤더 행이 파일" in analyze_file(path, path.name, header_row=5)["analysis_error"]


def test_empty_headers_and_duplicates_are_stable(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text("id,id,,column_3\n001,002,3,4\n", encoding="utf-8")
    analysis = analyze_file(path, path.name)
    assert [c["name"] for c in analysis["columns"]] == ["id", "id_2", "column_3", "column_3_2"]
    assert analysis["columns"][0]["suggested_name"] == "source_id"
    assert len({c["suggested_name"] for c in analysis["columns"]}) == 4


def test_excel_sheet_and_header_selection(tmp_path):
    path = tmp_path / "source.xlsx"
    book = openpyxl.Workbook()
    book.active.title = "설명"
    sheet = book.create_sheet("자료")
    sheet.append(["통계 제목"])
    sheet.append([None])
    sheet.append(["코드", "인원"])
    sheet.append(["001", 12])
    book.save(path)
    book.close()
    result = analyze_file(path, path.name, sheet="자료", header_row=3)
    assert result["sheets"] == ["설명", "자료"]
    assert result["preview"] == [{"코드": "001", "인원": 12}]
    with pytest.raises(ValueError, match="시트가 없습니다"):
        analyze_file(path, path.name, sheet="missing")
    result = analyze_file(path, path.name, sheet="자료", header_row=2)
    assert "헤더 행이 비어" in result["analysis_error"]
    assert result["sheets"] == ["설명", "자료"]


@pytest.mark.parametrize("member", ["../evil.csv", "/evil.csv", "C:/evil.csv", "folder/../../evil.csv", "..\\evil.csv"])
def test_zip_rejects_unsafe_member_paths(tmp_path, member):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member, "id\n001\n")
    with pytest.raises(ValueError, match="안전하지 않은"):
        analyze_file(path, path.name)


def test_zip_size_and_member_selection(tmp_path, monkeypatch):
    path = tmp_path / "source.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("first.csv", "id,value\n001,7\n")
        archive.writestr("second.txt", "id|value\n002|8\n")
    result = analyze_file(path, path.name, member="second.txt")
    assert result["members"] == ["first.csv", "second.txt"]
    assert result["preview"][0] == {"id": "002", "value": "8"}
    with pytest.raises(ValueError, match="내부 파일"):
        analyze_file(path, path.name, member="missing.csv")
    monkeypatch.setenv("MAX_ARCHIVE_BYTES", "10")
    with pytest.raises(ValueError, match="비압축 용량"):
        analyze_file(path, path.name)


def test_analysis_stops_at_sample_without_reading_later_bad_rows(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text("id,value\n" + "001,7\n" * 150 + "broken,row,extra\n", encoding="utf-8")
    assert analyze_file(path, path.name)["sample_size"] == 100
    assert len(list(islice(iter_records(path, path.name), 150))) == 150
    with pytest.raises(ValueError, match="헤더 열 수"):
        list(iter_records(path, path.name))


@pytest.mark.parametrize("wrapper", ["array", "records", "data"])
def test_json_rows_and_utf8_bom(tmp_path, wrapper):
    path = tmp_path / "source.json"
    rows = [{"code": "001", "count": 4}, {"code": "002", "count": 5}]
    payload = rows if wrapper == "array" else {wrapper: rows}
    path.write_bytes(codecs.BOM_UTF8 + json.dumps(payload).encode())
    assert list(iter_records(path, path.name)) == rows


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e9999"])
def test_nonfinite_json_is_rejected(tmp_path, literal):
    path = tmp_path / "source.json"
    path.write_text('[{"value":' + literal + "}]", encoding="utf-8")
    with pytest.raises(ValueError):
        list(iter_records(path, path.name))


def test_geojson_and_projected_shapefile_coordinates(tmp_path):
    geojson = tmp_path / "source.geojson"
    geojson.write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"code": "001"}, "geometry": {"type": "Point", "coordinates": [127.5, 36.5]}}
    ]}), encoding="utf-8")
    assert analyze_file(geojson, geojson.name)["has_geometry"] is True
    assert next(iter_records(geojson, geojson.name))["__geometry__"]["coordinates"] == [127.5, 36.5]

    shape_path = tmp_path / "points.shp"
    with shapefile.Writer(str(shape_path)) as writer:
        writer.field("CODE", "C", 8)
        writer.point(1000000, 1800000)
        writer.record("001")
    shape_path.with_suffix(".prj").write_text(CRS.from_epsg(5179).to_wkt(), encoding="utf-8")
    shape_path.with_suffix(".cpg").write_text("UTF-8", encoding="ascii")
    zipped = tmp_path / "points.zip"
    with zipfile.ZipFile(zipped, "w", zipfile.ZIP_DEFLATED) as archive:
        for extension in [".shp", ".shx", ".dbf", ".prj", ".cpg"]:
            p = shape_path.with_suffix(extension)
            archive.write(p, "nested/" + p.name)
    analysis = analyze_file(zipped, zipped.name)
    assert analysis["source_crs"] == "EPSG:5179"
    row = next(iter_records(zipped, zipped.name))
    x, y = row["__geometry__"]["coordinates"]
    assert x == pytest.approx(127.5)
    assert 35 < y < 37
    assert row["CODE"] == "001"


def test_invalid_geojson_coordinates_fail(tmp_path):
    path = tmp_path / "bad.geojson"
    path.write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": {"type": "Point", "coordinates": [1000000, 1800000]}}), encoding="utf-8")
    with pytest.raises(ValueError, match="좌표 범위"):
        list(iter_records(path, path.name))


@pytest.mark.parametrize("value", ["4315010100100020003", 4315010100100020003, 1000000000000000, 1e16])
def test_long_integer_values_under_generic_names_stay_strings(tmp_path, value):
    from app.etl import normalize_row

    path = tmp_path / "source.json"
    path.write_text(json.dumps([{"A1": value}]), encoding="utf-8")
    analysis = analyze_file(path, path.name)
    column = analysis["columns"][0]
    assert column["data_type"] == "string"
    properties, _, _ = normalize_row(next(iter_records(path, path.name)), [
        {"source": "A1", "target": "pnu", "data_type": column["data_type"]}
    ], {})
    assert isinstance(properties["pnu"], str)
    assert properties["pnu"] == str(value)
    assert json.loads(json.dumps(properties))["pnu"] == str(value)
