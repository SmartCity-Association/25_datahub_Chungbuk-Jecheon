from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import re


INSERT_COLUMNS = [
    "tbl_id",
    "sgg_cd",
    "ctpv_nm",
    "sgg_nm",
    "stdr_yr",
    "induty_cl_cd",
    "induty_cl_nm",
    "size_cl_cd",
    "size_cl_nm",
    "biz_cnt",
    "ttl_emply_cnt",
    "male_emply_cnt",
    "female_emply_cnt",
]

BUSINESS_SIZE_CODE_MAP = {
    "전규모": "00",
    "1~4인": "01",
    "5~9인": "02",
    "10~29인": "03",
    "30~49인": "04",
    "50~99인": "05",
    "100~199인": "06",
    "200~299인": "07",
    "300~499인": "08",
    "500~999인": "09",
    "1000인이상": "10",
}


def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def parse_bigint(value: str | None) -> int | None:
    normalized = str(value or "").replace(",", "").strip()
    if not normalized or normalized in {"-", "."}:
        return None
    try:
        return int(normalized)
    except ValueError:
        return None


def parse_induty_code(induty_name: str | None) -> str | None:
    normalized = blank_to_none(induty_name)
    if normalized is None:
        return None
    if normalized == "전체":
        return "T"
    match = re.match(r"^([A-Z])\.", normalized)
    if match:
        return match.group(1)
    return None


def parse_size_code(size_name: str | None) -> str | None:
    normalized = blank_to_none(size_name)
    if normalized is None:
        return None
    return BUSINESS_SIZE_CODE_MAP.get(normalized)


def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    sgg_cd = str(row.get("C1", "")).strip().zfill(5)
    stdr_yr = str(row.get("PRD_DE", "")).strip()
    src_induty_cl_nm = blank_to_none(row.get("C2_NM"))
    src_size_cl_nm = blank_to_none(row.get("C3_NM"))
    induty_cl_cd = parse_induty_code(src_induty_cl_nm)
    size_cl_cd = parse_size_code(src_size_cl_nm)
    if (
        len(sgg_cd) != 5
        or len(stdr_yr) != 4
        or not src_induty_cl_nm
        or not src_size_cl_nm
        or induty_cl_cd is None
        or size_cl_cd is None
    ):
        return None
    return {
        "tbl_id": blank_to_none(row.get("TBL_ID")),
        "sgg_cd": sgg_cd,
        "ctpv_nm": blank_to_none(row.get("시도")),
        "sgg_nm": blank_to_none(row.get("시군구")),
        "stdr_yr": stdr_yr,
        "induty_cl_cd": induty_cl_cd,
        "induty_cl_nm": src_induty_cl_nm,
        "size_cl_cd": size_cl_cd,
        "size_cl_nm": src_size_cl_nm,
        "biz_cnt": parse_bigint(row.get("사업체수")),
        "ttl_emply_cnt": parse_bigint(row.get("총종사자수_계")),
        "male_emply_cnt": parse_bigint(row.get("총종사자수_남자")),
        "female_emply_cnt": parse_bigint(row.get("총종사자수_여자")),
    }
