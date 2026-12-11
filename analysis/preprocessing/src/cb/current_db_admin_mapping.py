from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_APPROVED_MAPPING = Path(__file__).resolve().parents[2] / "reference/current_db_facility_admin_mapping.csv"
DEFAULT_GRID_NAMES = DEFAULT_APPROVED_MAPPING.with_name("current_db_grid_admin_names.csv")
KEY_FIELDS = {
    "tn_emhsch_lctn_stat": ("schoolId", "lnmadr", "rdnmadr", "creatDate"),
    "tn_parking_lctn_stat": ("prkplceNo", "prkplceNm", "lnmadr_after", "lnmadr", "rdnmadr", "referenceDate"),
    "tn_univ_lctn_stat": ("insttCode", "schlNm", "mainbranchNm", "lctnLotnoAddr", "lctnRoadNmAddr", "crtrYr", "crtrYmd"),
}
MAPPING_FIELDS = ("adstr_dong_cd", "ctpv_nm", "sg_nm", "sgg_nm", "emd_nm", "stdg_dong_cd")
CSV_FIELDS = ("table_name", "source_key", *MAPPING_FIELDS, "null_columns")


@dataclass(frozen=True)
class ApprovedAdminMapping:
    admin_dong_code: str | None
    sido_name: str | None
    sigun_name: str | None
    sigungu_name: str | None
    eup_myeon_dong_name: str | None
    legal_dong_code: str | None


def source_key(table: str, row: dict[str, str]) -> str:
    return json.dumps([str(row.get(field) or "").strip() for field in KEY_FIELDS[table]],
                      ensure_ascii=False, separators=(",", ":"))


def load_grid_admin_names(path: Path = DEFAULT_GRID_NAMES) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"adstr_dong_cd", "adstr_dong_nm"}.issubset(reader.fieldnames or []):
            raise ValueError(f"Invalid grid administrative name headers: {path}")
        for row in reader:
            code = row["adstr_dong_cd"].strip()
            name = row["adstr_dong_nm"].strip() or None
            if not re.fullmatch(r"\d{10}", code):
                raise ValueError(f"Invalid grid administrative code: {code}")
            if code in result and result[code] != name:
                raise ValueError(f"Conflicting grid administrative names: {code}")
            result[code] = name
    return result


def load_approved_mappings(table: str, path: Path = DEFAULT_APPROVED_MAPPING) -> dict[str, ApprovedAdminMapping]:
    result: dict[str, ApprovedAdminMapping] = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not set(CSV_FIELDS).issubset(reader.fieldnames or []):
            raise ValueError(f"Invalid approved mapping headers: {path}")
        for row in reader:
            if row["table_name"] != table:
                continue
            key_values = json.loads(row["source_key"])
            if not isinstance(key_values, list) or len(key_values) != len(KEY_FIELDS[table]) or not all(
                isinstance(value, str) for value in key_values
            ):
                raise ValueError(f"Invalid approved mapping source key: {path}")
            key = json.dumps(key_values, ensure_ascii=False, separators=(",", ":"))
            null_columns = json.loads(row["null_columns"] or "[]")
            if not isinstance(null_columns, list) or not all(name in MAPPING_FIELDS for name in null_columns):
                raise ValueError(f"Invalid approved NULL columns: {path}")
            values = [None if name in null_columns else row[name] for name in MAPPING_FIELDS]
            for code in (values[0], values[-1]):
                if code is not None and not re.fullmatch(r"\d{10}", code):
                    raise ValueError(f"Invalid approved administrative/legal code: {code}")
            mapping = ApprovedAdminMapping(*values)
            if key in result and result[key] != mapping:
                raise ValueError(f"Conflicting approved mappings for {table}: {key}")
            result[key] = mapping
    return result
