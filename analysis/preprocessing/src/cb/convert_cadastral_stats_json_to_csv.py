from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Iterable


DEFAULT_COLUMN_JSON = Path("output/지적통계/지적통계_컬럼.json")
DEFAULT_DATA_JSON_GLOB = "output/지적통계/지적통계_데이터*.json"
DEFAULT_OUTPUT_CSV = Path("output/지적통계/지적통계.csv")


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve_data_json_paths(patterns: list[str]) -> list[Path]:
    matched_paths: list[Path] = []
    seen: set[Path] = set()
    for pattern in patterns:
        hits = sorted(Path().glob(pattern))
        if hits:
            for path in hits:
                resolved = path.resolve()
                if resolved not in seen:
                    matched_paths.append(path)
                    seen.add(resolved)
            continue

        path = Path(pattern)
        if path.exists():
            resolved = path.resolve()
            if resolved not in seen:
                matched_paths.append(path)
                seen.add(resolved)

    if not matched_paths:
        raise FileNotFoundError(f"데이터 JSON 파일을 찾지 못했습니다: {patterns}")
    return matched_paths


def extract_rows(payload: object) -> list[dict[str, object]]:
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list):
            return [row for row in data if isinstance(row, dict)]
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    raise ValueError("JSON payload에서 행 목록을 찾지 못했습니다.")


def infer_column_map(payload: object) -> dict[str, str]:
    if isinstance(payload, dict):
        data = payload.get("data")
        if isinstance(data, list) and data and all(isinstance(row, dict) for row in data):
            hierarchical_map = infer_hierarchical_column_map(data)
            if hierarchical_map:
                return hierarchical_map

    rows = extract_rows(payload)
    if not rows:
        return {}

    mappings: dict[str, str] = {}
    candidate_key_names = ("key", "colKey", "columnKey", "idx", "index", "no", "seq")
    candidate_label_names = (
        "name",
        "label",
        "title",
        "columnName",
        "colNm",
        "colName",
        "header",
    )

    for row in rows:
        key_value = None
        label_value = None

        for key_name in candidate_key_names:
            if key_name in row and row[key_name] not in (None, ""):
                key_value = str(row[key_name]).strip()
                break

        for label_name in candidate_label_names:
            if label_name in row and row[label_name] not in (None, ""):
                label_value = str(row[label_name]).strip()
                break

        if key_value and label_value:
            mappings[key_value] = label_value

    return mappings


def infer_hierarchical_column_map(rows: list[dict[str, object]]) -> dict[str, str]:
    id_to_name: dict[int, str] = {}
    mappings: dict[str, str] = {}

    for row in rows:
        try:
            data_div_id = int(row["DATA_DIV_ID"])
        except (KeyError, TypeError, ValueError):
            continue

        raw_name = str(row.get("DATA_DIV_NM") or "").strip()
        if not raw_name:
            continue

        clean_name = raw_name.replace("(Annual)", "").strip()
        id_to_name[data_div_id] = clean_name

    for row in rows:
        try:
            data_div_id = int(row["DATA_DIV_ID"])
        except (KeyError, TypeError, ValueError):
            continue

        level = row.get("DIV_LV")
        if level == 1 and data_div_id in (0, 1, 2):
            mappings[str(data_div_id)] = id_to_name[data_div_id]
            continue

        if level != 2:
            continue

        parent_id = row.get("UP_DATA_DIV_ID")
        try:
            parent_id_int = int(parent_id)
        except (TypeError, ValueError):
            continue

        parent_name = id_to_name.get(parent_id_int)
        child_name = id_to_name.get(data_div_id)
        if parent_name and child_name:
            mappings[str(data_div_id)] = f"{parent_name}_{child_name}"

    return mappings


def build_fieldnames(rows: Iterable[dict[str, object]]) -> list[str]:
    keys: set[str] = set()
    for row in rows:
        keys.update(str(key) for key in row.keys())

    numeric_keys = sorted((key for key in keys if key.isdigit()), key=int)
    other_keys = sorted(key for key in keys if not key.isdigit())
    return other_keys + numeric_keys


def build_fieldnames_from_column_map(column_map: dict[str, str], rows: list[dict[str, object]]) -> list[str]:
    if not column_map:
        return build_fieldnames(rows)

    row_keys = {str(key) for row in rows for key in row.keys()}
    preferred_numeric = sorted(
        (key for key in column_map if key in row_keys and key.isdigit()),
        key=int,
    )
    other_keys = sorted(key for key in row_keys if not key.isdigit())
    return other_keys + preferred_numeric


def rename_field(field: str, column_map: dict[str, str]) -> str:
    if field in column_map:
        return column_map[field]
    return field


def write_csv(
    rows: list[dict[str, object]],
    output_path: Path,
    fieldnames: list[str],
    column_map: dict[str, str],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    csv_fieldnames = [rename_field(field, column_map) for field in fieldnames]

    with output_path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=csv_fieldnames)
        writer.writeheader()

        for row in rows:
            writer.writerow(
                {
                    rename_field(field, column_map): row.get(field, "")
                    for field in fieldnames
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="지적통계 JSON 컬럼/데이터 파일을 CSV로 변환합니다."
    )
    parser.add_argument(
        "--column-json",
        default=str(DEFAULT_COLUMN_JSON),
        help="컬럼 정보 JSON 파일 경로",
    )
    parser.add_argument(
        "--data-json",
        dest="data_jsons",
        action="append",
        help="데이터 JSON 파일 경로 또는 glob 패턴 (여러 번 지정 가능)",
    )
    parser.add_argument(
        "--output-csv",
        default=str(DEFAULT_OUTPUT_CSV),
        help="출력 CSV 파일 경로",
    )
    args = parser.parse_args()

    column_json_path = Path(args.column_json)
    output_csv_path = Path(args.output_csv)
    data_json_patterns = args.data_jsons or [DEFAULT_DATA_JSON_GLOB]

    column_payload = load_json(column_json_path)
    data_json_paths = resolve_data_json_paths(data_json_patterns)

    rows: list[dict[str, object]] = []
    for data_json_path in data_json_paths:
        data_payload = load_json(data_json_path)
        rows.extend(extract_rows(data_payload))

    column_map = infer_column_map(column_payload)
    fieldnames = build_fieldnames_from_column_map(column_map, rows)

    write_csv(rows, output_csv_path, fieldnames, column_map)

    print(f"행 수: {len(rows)}")
    print(f"원본 필드 수: {len(fieldnames)}")
    print(f"적용한 컬럼 매핑 수: {len(column_map)}")
    print("입력 파일:")
    for data_json_path in data_json_paths:
        print(f"  - {data_json_path}")
    print(f"출력 파일: {output_csv_path}")


if __name__ == "__main__":
    main()
