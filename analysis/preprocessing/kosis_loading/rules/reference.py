from __future__ import annotations

import csv
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

BASE = Path(__file__).resolve().parents[2]
ADMIN_CODE_PATH = BASE / "reference/법정동코드 전체자료.txt"
ADMIN_DONG_CODE_PATH = BASE / "reference/행정동코드.xlsx"


CHUNGBUK_KOSIS_CODE_NAME_MAP = {
    "33020": ("충청북도", "충주시"),
    "33030": ("충청북도", "제천시"),
    "33040": ("충청북도", "청주시"),
    "33520": ("충청북도", "보은군"),
    "33530": ("충청북도", "옥천군"),
    "33540": ("충청북도", "영동군"),
    "33550": ("충청북도", "진천군"),
    "33560": ("충청북도", "괴산군"),
    "33570": ("충청북도", "음성군"),
    "33580": ("충청북도", "단양군"),
    "33590": ("충청북도", "증평군"),
}

CHUNGBUK_FISCAL_INDEPENDENCE_CODE_NAME_MAP = {
    "33020": ("충청북도", "충주시"),
    "33030": ("충청북도", "제천시"),
    "33040": ("충청북도", "청주시"),
    "33320": ("충청북도", "보은군"),
    "33330": ("충청북도", "옥천군"),
    "33340": ("충청북도", "영동군"),
    "33350": ("충청북도", "진천군"),
    "33360": ("충청북도", "괴산군"),
    "33370": ("충청북도", "음성군"),
    "33380": ("충청북도", "단양군"),
    "33390": ("충청북도", "증평군"),
}

CHUNGBUK_BUSINESS_STATS_CODE_NAME_MAP = {
    "2017zone_3302": ("충청북도", "충주시"),
    "2017zone_3303": ("충청북도", "제천시"),
    "2017zone_3304": ("충청북도", "청주시"),
    "2017zone_3332": ("충청북도", "보은군"),
    "2017zone_3333": ("충청북도", "옥천군"),
    "2017zone_3334": ("충청북도", "영동군"),
    "2017zone_3335": ("충청북도", "진천군"),
    "2017zone_3336": ("충청북도", "괴산군"),
    "2017zone_3337": ("충청북도", "음성군"),
    "2017zone_3338": ("충청북도", "단양군"),
    "2017zone_3339": ("충청북도", "증평군"),
}

RENAMED_KOSIS_SGG_NAME_MAP = {
    ("인천광역시", "남구"): ("인천광역시", "미추홀구"),
}

KOSIS_NATIONWIDE_CODE_NAME_OVERRIDES = {
    "29": ("세종특별자치시", ""),
    "29010": ("세종특별자치시", ""),
    "39": ("제주특별자치도", ""),
}

KOSIS_NATIONWIDE_NORMALIZED_CODE_OVERRIDES = {
    "29": "36110",
    "29010": "36110",
    "39": "50000",
}

KOSIS_NATIONWIDE_SIDO_PREFIX_MAP = {
    "11": "서울특별시",
    "21": "부산광역시",
    "22": "대구광역시",
    "23": "인천광역시",
    "24": "광주광역시",
    "25": "대전광역시",
    "26": "울산광역시",
    "31": "경기도",
    "32": "강원특별자치도",
    "33": "충청북도",
    "34": "충청남도",
    "35": "전북특별자치도",
    "36": "전라남도",
    "37": "경상북도",
    "38": "경상남도",
    "39": "제주특별자치도",
}


@dataclass(frozen=True)
class PostprocessSpec:
    input_dir: Path
    output_dir: Path
    added_columns: tuple[str, ...]
    code_length: int
    merged_output_name: str = ""
    merged_sort_mode: str = ""
    single_output_name: str = ""
    additional_output_names: tuple[str, ...] = ()
    pivot_itm_nm_values: tuple[str, ...] = ()
    allowed_c2_nm_values: tuple[str, ...] = ()
    allowed_itm_nm_values: tuple[str, ...] = ()
    custom_code_name_map: dict[str, tuple[str, ...]] | None = None
    use_admin_dong_code_xlsx: bool = False
    use_admin_dong_normalization: bool = False
    use_kosis_nationwide_sgg_normalization: bool = False


BUSINESS_SIZE_ORDER = {
    "전규모": 0,
    "전체": 0,
    "1~4인": 1,
    "5~9인": 2,
    "10~19인": 3,
    "20~49인": 4,
    "50~99인": 5,
    "100~299인": 6,
    "300~499인": 7,
    "500~999인": 8,
    "1000인이상": 9,
}

MISSING_DT_VALUES = {"", "-", "."}


def split_admin_name(full_name: str, code_length: int) -> tuple[str, ...]:
    parts = [part for part in full_name.split() if part]
    if code_length == 5:
        return split_admin_name_for_sgg(parts)
    if code_length == 10:
        return split_admin_name_for_emd(parts)
    raise ValueError(f"지원하지 않는 code_length 입니다: {code_length}")


def split_admin_name_for_sgg(parts: list[str]) -> tuple[str, str]:
    if not parts:
        return "", ""

    sido = parts[0]
    remainder = parts[1:]
    if not remainder:
        return sido, ""
    return sido, " ".join(remainder)


def split_admin_name_for_emd(parts: list[str]) -> tuple[str, str, str, str]:
    if not parts:
        return "", "", "", ""

    sido = parts[0]
    remainder = parts[1:]
    if not remainder:
        return sido, "", "", ""
    if len(remainder) == 1:
        return sido, "", "", remainder[0]
    if len(remainder) == 2:
        if remainder[0].endswith("구"):
            return sido, "", remainder[0], remainder[1]
        return sido, remainder[0], "", remainder[1]
    return sido, remainder[0], remainder[1], remainder[2]


def split_admin_name_for_emd_parent(parts: list[str]) -> tuple[str, str, str, str]:
    if not parts:
        return "", "", "", ""

    sido = parts[0]
    remainder = parts[1:]
    if not remainder:
        return sido, "", "", ""
    if len(remainder) == 1:
        if remainder[0].endswith("구"):
            return sido, "", remainder[0], ""
        return sido, remainder[0], "", ""
    return sido, remainder[0], remainder[1], ""


def load_admin_code_mapping(
    admin_code_path: Path,
    code_length: int,
) -> dict[str, tuple[str, ...]]:
    if not admin_code_path.exists():
        raise FileNotFoundError(
            f"법정동 코드 파일을 찾을 수 없습니다: {admin_code_path}"
        )

    mapping: dict[str, tuple[str, ...]] = {}
    with admin_code_path.open("r", encoding="utf-8", errors="replace") as source:
        next(source, None)
        for line in source:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue

            code, name = parts[:2]
            if len(code) != 10:
                continue

            if code_length == 5:
                if not code.endswith("00000"):
                    continue
                mapping[code[:5]] = split_admin_name(name, code_length)
                continue

            if code_length == 10:
                if code.endswith("0000"):
                    mapping[code] = split_admin_name_for_emd_parent(
                        [part for part in name.split() if part]
                    )
                else:
                    mapping[code] = split_admin_name(name, code_length)
                continue

    if not mapping:
        raise RuntimeError(f"{code_length}자리 법정동 코드 매핑을 생성하지 못했습니다.")

    return mapping


def load_xlsx_rows(xlsx_path: Path) -> list[dict[str, str]]:
    if not xlsx_path.exists():
        raise FileNotFoundError(f"행정동 코드 파일을 찾을 수 없습니다: {xlsx_path}")

    ns = {"a": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(xlsx_path) as workbook:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in workbook.namelist():
            root = ET.fromstring(workbook.read("xl/sharedStrings.xml"))
            for si in root.findall("a:si", ns):
                shared_strings.append(
                    "".join(node.text or "" for node in si.findall(".//a:t", ns))
                )

        worksheet_names = sorted(
            name
            for name in workbook.namelist()
            if name.startswith("xl/worksheets/sheet")
        )
        if not worksheet_names:
            raise RuntimeError(f"xlsx 워크시트를 찾지 못했습니다: {xlsx_path}")

        root = ET.fromstring(workbook.read(worksheet_names[0]))
        rows = root.findall(".//a:sheetData/a:row", ns)
        parsed_rows: list[dict[str, str]] = []
        headers_by_column: dict[str, str] = {}
        for row in rows:
            values_by_column: dict[str, str] = {}
            for cell in row.findall("a:c", ns):
                ref = cell.get("r", "")
                column_name = "".join(char for char in ref if char.isalpha())
                cell_type = cell.get("t")
                value_node = cell.find("a:v", ns)
                value = value_node.text if value_node is not None else ""
                if cell_type == "s" and value:
                    value = shared_strings[int(value)]
                elif cell_type == "inlineStr":
                    value = "".join(n.text or "" for n in cell.findall(".//a:t", ns))
                values_by_column[column_name] = value or ""

            if not headers_by_column:
                headers_by_column = {
                    column: values_by_column[column]
                    for column in sorted(
                        values_by_column.keys(), key=lambda value: (len(value), value)
                    )
                }
                continue

            row_data = {}
            for column, header in headers_by_column.items():
                row_data[header] = values_by_column.get(column, "")
            parsed_rows.append(row_data)

    return parsed_rows


def load_admin_dong_code_mapping(xlsx_path: Path) -> dict[str, tuple[str, ...]]:
    mapping: dict[str, tuple[str, ...]] = {}
    for row in load_xlsx_rows(xlsx_path):
        code = str(row.get("행정동코드", "")).strip()
        sido = str(row.get("시도명", "")).strip()
        sigungu = str(row.get("시군구명", "")).strip()
        eup_myeon_dong = str(row.get("읍면동명", "")).strip()

        if len(code) != 10:
            continue

        name_parts = [part for part in [sido, sigungu, eup_myeon_dong] if part]
        if not name_parts:
            continue

        if eup_myeon_dong:
            mapping[code] = split_admin_name(" ".join(name_parts), 10)
        else:
            expanded_parts = [sido, *sigungu.split()]
            mapping[code] = split_admin_name_for_emd_parent(
                [part for part in expanded_parts if part]
            )

    if not mapping:
        raise RuntimeError(
            f"행정동코드.xlsx 에서 10자리 행정동 코드 매핑을 생성하지 못했습니다: {xlsx_path}"
        )

    return mapping


def load_admin_dong_sgg_mapping(xlsx_path: Path) -> dict[str, tuple[str, str]]:
    admin_dong_mapping = load_admin_dong_code_mapping(xlsx_path)
    mapping: dict[str, tuple[str, str]] = {}
    for code, names in admin_dong_mapping.items():
        if not code.endswith("00000"):
            continue
        mapping[code[:5]] = (
            names[0],
            " ".join([part for part in names[1:3] if part]).strip(),
        )

    if not mapping:
        raise RuntimeError(
            f"행정동코드.xlsx 에서 5자리 시군구 매핑을 생성하지 못했습니다: {xlsx_path}"
        )

    return mapping


def read_csv_rows(csv_path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        rows = [dict(row) for row in reader]
        return list(reader.fieldnames or []), rows


def build_output_fieldnames(
    fieldnames: list[str], added_columns: tuple[str, ...]
) -> list[str]:
    output_fieldnames: list[str] = []
    inserted = False
    for fieldname in fieldnames:
        if fieldname == "C1_NM":
            output_fieldnames.extend(added_columns)
            inserted = True
            continue
        output_fieldnames.append(fieldname)

    if not inserted:
        output_fieldnames.extend(added_columns)

    return output_fieldnames


def enrich_rows_with_admin_names(
    rows: list[dict[str, str]],
    admin_code_mapping: dict[str, tuple[str, ...]],
    added_columns: tuple[str, ...],
    normalized_code_mapping: dict[str, str] | None = None,
) -> list[dict[str, str]]:
    enriched_rows: list[dict[str, str]] = []
    empty_values = tuple("" for _ in added_columns)
    normalized_code_mapping = normalized_code_mapping or {}

    for row in rows:
        c1_code = str(row.get("C1", "")).strip()
        values = admin_code_mapping.get(c1_code, empty_values)
        enriched_rows.append(
            {
                **row,
                "C1": normalized_code_mapping.get(c1_code, c1_code),
                **{
                    column: values[index] if index < len(values) else ""
                    for index, column in enumerate(added_columns)
                },
            }
        )
    return enriched_rows


def build_nationwide_kosis_sgg_mappings(
    rows: list[dict[str, str]],
    normalization_mapping: dict[str, tuple[str, str]],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    reverse_admin_code_mapping = {
        names: code for code, names in normalization_mapping.items()
    }
    effective_admin_code_mapping: dict[str, tuple[str, str]] = {}
    normalized_code_mapping: dict[str, str] = {}

    for row in rows:
        raw_code = str(row.get("C1", "")).strip()
        raw_name = str(row.get("C1_NM", "")).strip()
        if not raw_name:
            continue

        override_names = KOSIS_NATIONWIDE_CODE_NAME_OVERRIDES.get(raw_code)
        if override_names:
            names = override_names
        else:
            # New KOSIS classifications retain their former province/category
            # code after a leading 12. These are not MOIS administrative codes.
            classification = raw_code
            if len(raw_code) == 7 and raw_code[:4] in {"1224", "1236"}:
                classification = raw_code[2:]
            if len(classification) != 5:
                continue
            sido = KOSIS_NATIONWIDE_SIDO_PREFIX_MAP.get(classification[:2], "")
            if not sido:
                continue
            names = (sido, re.sub(r"\s*\(변동전\)\s*$", "", raw_name).strip())
        normalized_names = RENAMED_KOSIS_SGG_NAME_MAP.get(names, names)
        if len(raw_code) == 7:
            from ..regions import load_region_index

            region = load_region_index().resolve(*normalized_names)
            effective_admin_code_mapping[raw_code] = (region.province, region.city)
            normalized_code_mapping[raw_code] = region.code
            continue
        effective_admin_code_mapping[raw_code] = normalized_names
        normalized_code_mapping[raw_code] = (
            KOSIS_NATIONWIDE_NORMALIZED_CODE_OVERRIDES.get(
                raw_code,
                reverse_admin_code_mapping.get(normalized_names, raw_code),
            )
        )

    return effective_admin_code_mapping, normalized_code_mapping


def build_custom_kosis_sgg_mappings(
    custom_code_name_map: dict[str, tuple[str, str]],
    normalization_mapping: dict[str, tuple[str, str]],
) -> tuple[dict[str, tuple[str, str]], dict[str, str]]:
    reverse_admin_code_mapping = {
        names: code for code, names in normalization_mapping.items()
    }
    effective_admin_code_mapping: dict[str, tuple[str, str]] = {}
    normalized_code_mapping: dict[str, str] = {}
    for raw_code, names in custom_code_name_map.items():
        effective_admin_code_mapping[raw_code] = names
        normalized_code_mapping[raw_code] = reverse_admin_code_mapping.get(
            names, raw_code
        )
    return effective_admin_code_mapping, normalized_code_mapping


def filter_rows_by_c2_nm(
    rows: list[dict[str, str]], allowed_values: tuple[str, ...]
) -> list[dict[str, str]]:
    if not allowed_values:
        return rows
    allowed = set(allowed_values)
    return [row for row in rows if str(row.get("C2_NM", "")).strip() in allowed]


def filter_rows_by_itm_nm(
    rows: list[dict[str, str]], allowed_values: tuple[str, ...]
) -> list[dict[str, str]]:
    if not allowed_values:
        return rows
    allowed = set(allowed_values)
    return [row for row in rows if str(row.get("ITM_NM", "")).strip() in allowed]


def dedupe_normalized_stat_rows(
    rows: list[dict[str, str]],
    fieldnames: list[str],
) -> list[dict[str, str]]:
    deduped: dict[tuple[str, ...], dict[str, str]] = {}
    key_fieldnames = [fieldname for fieldname in fieldnames if fieldname != "DT"]
    for row in rows:
        key = tuple(str(row.get(fieldname, "")) for fieldname in key_fieldnames)
        previous = deduped.get(key)
        if previous is None:
            deduped[key] = row
            continue

        previous_has_value = (
            str(previous.get("DT", "")).strip() not in MISSING_DT_VALUES
        )
        current_has_value = str(row.get("DT", "")).strip() not in MISSING_DT_VALUES
        if current_has_value or not previous_has_value:
            deduped[key] = row
    return list(deduped.values())


def build_postprocessed_rows_for_paths(
    spec: PostprocessSpec,
    csv_paths: list[Path],
    admin_code_path: Path,
    *,
    custom_code_name_map: dict[str, tuple[str, str]] | None = None,
    use_kosis_nationwide_sgg_normalization: bool | None = None,
    use_admin_dong_normalization: bool | None = None,
) -> tuple[list[str] | None, list[list[dict[str, str]]], dict[str, tuple[str, ...]]]:
    admin_code_mapping = (
        load_admin_dong_code_mapping(ADMIN_DONG_CODE_PATH)
        if spec.use_admin_dong_code_xlsx
        else load_admin_code_mapping(admin_code_path, spec.code_length)
    )
    effective_admin_code_mapping = admin_code_mapping
    normalized_code_mapping: dict[str, str] | None = None

    merged_fieldnames: list[str] | None = None
    filtered_rows_by_file: list[list[dict[str, str]]] = []
    for csv_path in csv_paths:
        fieldnames, rows = read_csv_rows(csv_path)
        rows = filter_rows_by_c2_nm(rows, spec.allowed_c2_nm_values)
        rows = filter_rows_by_itm_nm(rows, spec.allowed_itm_nm_values)
        output_fieldnames = build_output_fieldnames(fieldnames, spec.added_columns)
        if merged_fieldnames is None:
            merged_fieldnames = output_fieldnames
        filtered_rows_by_file.append(rows)

    effective_custom_code_name_map = (
        custom_code_name_map
        if custom_code_name_map is not None
        else spec.custom_code_name_map
    )
    effective_use_nationwide = (
        use_kosis_nationwide_sgg_normalization
        if use_kosis_nationwide_sgg_normalization is not None
        else spec.use_kosis_nationwide_sgg_normalization
    )
    effective_use_admin_dong_normalization = (
        use_admin_dong_normalization
        if use_admin_dong_normalization is not None
        else spec.use_admin_dong_normalization
    )

    if effective_custom_code_name_map:
        normalization_mapping = (
            load_admin_dong_sgg_mapping(ADMIN_DONG_CODE_PATH)
            if effective_use_admin_dong_normalization
            else admin_code_mapping
        )
        effective_admin_code_mapping, normalized_code_mapping = (
            build_custom_kosis_sgg_mappings(
                effective_custom_code_name_map,
                normalization_mapping,
            )
        )
    elif effective_use_nationwide:
        normalization_mapping = load_admin_dong_sgg_mapping(ADMIN_DONG_CODE_PATH)
        all_filtered_rows = [row for rows in filtered_rows_by_file for row in rows]
        effective_admin_code_mapping, normalized_code_mapping = (
            build_nationwide_kosis_sgg_mappings(
                all_filtered_rows,
                normalization_mapping,
            )
        )

    rows_by_file: list[list[dict[str, str]]] = []
    for rows in filtered_rows_by_file:
        rows_by_file.append(
            enrich_rows_with_admin_names(
                rows,
                effective_admin_code_mapping,
                spec.added_columns,
                normalized_code_mapping,
            )
        )

    return merged_fieldnames, rows_by_file, admin_code_mapping


def merge_rows_for_output(
    fieldnames: list[str],
    rows_by_file: list[list[dict[str, str]]],
) -> list[dict[str, str]]:
    merged_rows: list[dict[str, str]] = []
    for rows in rows_by_file:
        for row in rows:
            merged_rows.append(
                {fieldname: row.get(fieldname, "") for fieldname in fieldnames}
            )
    return merged_rows


def sort_rows_by_c1_c2_prd(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(
        rows,
        key=lambda row: (
            str(row.get("C1", "")),
            str(row.get("C2_NM", "")),
            str(row.get("PRD_DE", "")),
        ),
    )


def build_business_size_sort_key(value: str) -> tuple[int, str]:
    normalized = str(value).strip()
    return (BUSINESS_SIZE_ORDER.get(normalized, 999), normalized)


def build_business_industry_sort_key(value: str) -> tuple[int, str]:
    normalized = str(value).strip()
    if normalized == "전체":
        return (0, normalized)
    return (1, normalized)


def reorder_business_pivot_fieldnames(fieldnames: list[str]) -> list[str]:
    preferred_order = [
        "TBL_ID",
        "C1",
        "시도",
        "시군구",
        "PRD_DE",
        "C3_NM",
        "C2_NM",
        "사업체수",
        "총종사자수_계",
        "총종사자수_남자",
        "총종사자수_여자",
    ]
    ordered = [fieldname for fieldname in preferred_order if fieldname in fieldnames]
    remaining = [fieldname for fieldname in fieldnames if fieldname not in ordered]
    return ordered + remaining


def sort_business_pivot_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(
        rows,
        key=lambda row: (
            str(row.get("C1", "")),
            str(row.get("PRD_DE", "")),
            build_business_size_sort_key(str(row.get("C3_NM", ""))),
            build_business_industry_sort_key(str(row.get("C2_NM", ""))),
        ),
    )


def pivot_rows_by_itm_nm(
    rows: list[dict[str, str]],
    value_field: str,
    item_field: str,
    pivot_values: tuple[str, ...],
) -> tuple[list[str], list[dict[str, str]]]:
    if not rows:
        return [], []

    pivot_set = set(pivot_values)
    base_fieldnames = [
        fieldname
        for fieldname in rows[0].keys()
        if fieldname not in {item_field, value_field} and not fieldname.endswith("_ENG")
    ]

    grouped_rows: dict[tuple[str, ...], dict[str, str]] = {}
    for row in rows:
        row_key = tuple(str(row.get(fieldname, "")) for fieldname in base_fieldnames)
        current = grouped_rows.setdefault(
            row_key,
            {fieldname: str(row.get(fieldname, "")) for fieldname in base_fieldnames},
        )
        item_name = str(row.get(item_field, "")).strip()
        if item_name in pivot_set:
            current[item_name] = str(row.get(value_field, ""))

    output_fieldnames = base_fieldnames + [
        value for value in pivot_values if value in pivot_set
    ]
    pivoted_rows = [
        {fieldname: row.get(fieldname, "") for fieldname in output_fieldnames}
        for row in grouped_rows.values()
    ]
    return output_fieldnames, pivoted_rows
