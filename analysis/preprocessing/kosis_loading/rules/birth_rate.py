from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import re


INSERT_COLUMNS = ["sgg_cd", "ctpv_nm", "sgg_nm", "stdr_yr", "grp_nm", "crd_brth_rt"]

EXCLUDED_RAW_CODES = {
    "33040",
}

RAW_CODE_TO_SGG_CD = {
    "33041": "43111",
    "33042": "43112",
    "33043": "43113",
    "33044": "43114",
}


def blank_to_none(value: str | None) -> str | None:
    value = str(value or "").strip()
    return value or None


def parse_decimal(value: str | None) -> Decimal | None:
    normalized = str(value or "").replace(",", "").strip()
    if not normalized or normalized in {"-", "."}:
        return None
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def transform_row(row: dict[str, str]) -> dict[str, object] | None:
    raw_code = str(row.get("C1", "")).strip()
    if raw_code in EXCLUDED_RAW_CODES:
        return None
    sgg_cd = RAW_CODE_TO_SGG_CD.get(raw_code, raw_code.zfill(5))
    ctpv_nm = blank_to_none(row.get("시도"))
    sgg_nm = blank_to_none(row.get("시군구"))
    stdr_yr = str(row.get("PRD_DE", "")).strip()
    grp_nm = blank_to_none(row.get("ITM_NM"))
    crd_brth_rt = parse_decimal(row.get("DT"))
    if len(sgg_cd) != 5 or len(stdr_yr) != 4 or not grp_nm or crd_brth_rt is None:
        return None
    return {
        "sgg_cd": sgg_cd,
        "ctpv_nm": ctpv_nm,
        "sgg_nm": sgg_nm,
        "stdr_yr": stdr_yr,
        "grp_nm": grp_nm,
        "crd_brth_rt": crd_brth_rt,
    }
