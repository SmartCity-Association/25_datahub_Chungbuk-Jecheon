from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import re


INSERT_COLUMNS = [
    "sgg_cd",
    "ctpv_nm",
    "sgg_nm",
    "stdr_yr",
    "gndr",
    "inout_se_nm",
    "inout_popltn_cnt",
]


def blank_to_none(value: str | None) -> str | None:
    normalized = str(value or "").strip()
    return normalized or None


def parse_gender(value: str | None) -> str | None:
    normalized = blank_to_none(value)
    if normalized == "남자":
        return "M"
    if normalized == "여자":
        return "F"
    if normalized == "계":
        return "T"
    return None


def parse_bigint(value: str | None) -> int | None:
    normalized = str(value or "").replace(",", "").strip()
    if not normalized or normalized in {"-", "."}:
        return None
    try:
        return int(normalized)
    except ValueError:
        return None


def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    sgg_cd = str(row.get("C1", "")).strip().zfill(5)
    stdr_yr = str(row.get("PRD_DE", "")).strip()
    gndr = parse_gender(row.get("C2_NM"))
    inout_se_nm = blank_to_none(row.get("ITM_NM"))
    if len(sgg_cd) != 5 or len(stdr_yr) != 4 or gndr is None or not inout_se_nm:
        return None
    return {
        "sgg_cd": sgg_cd,
        "ctpv_nm": blank_to_none(row.get("시도")),
        "sgg_nm": blank_to_none(row.get("시군구")),
        "stdr_yr": stdr_yr,
        "gndr": gndr,
        "inout_se_nm": inout_se_nm,
        "inout_popltn_cnt": parse_bigint(row.get("DT")),
    }
