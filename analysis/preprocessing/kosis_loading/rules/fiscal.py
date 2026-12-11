from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
import re
from .reference import (
    ADMIN_CODE_PATH,
    ADMIN_DONG_CODE_PATH,
    CHUNGBUK_FISCAL_INDEPENDENCE_CODE_NAME_MAP,
    build_nationwide_kosis_sgg_mappings,
    load_admin_code_mapping,
    load_admin_dong_sgg_mapping,
)


TARGET_GROUP_NAME = "재정자립도(세입과목개편후)"

CHUNGBUK_TOTAL_CODE = "43000"

CHUNGBUK_FISCAL_LATEST_SGG_CODE_MAP = {
    "33020": "43130",
    "33030": "43150",
    "33040": "43110",
    "33320": "43720",
    "33330": "43730",
    "33340": "43740",
    "33350": "43750",
    "33360": "43760",
    "33370": "43770",
    "33380": "43800",
    "33390": "43745",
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


def build_raw_region_mapping(
    rows: list[dict[str, str]], *, scope: str
) -> dict[str, tuple[str, str | None, str]]:
    if "시도" in rows[0]:
        return {}

    if scope == "chungbuk":
        admin_code_mapping = load_admin_dong_sgg_mapping(ADMIN_DONG_CODE_PATH)
        mapping = {
            code: (
                admin_code_mapping.get(
                    CHUNGBUK_FISCAL_LATEST_SGG_CODE_MAP.get(code, code),
                    (ctpv_nm, sgg_nm),
                )[0],
                admin_code_mapping.get(
                    CHUNGBUK_FISCAL_LATEST_SGG_CODE_MAP.get(code, code),
                    (ctpv_nm, sgg_nm),
                )[1],
                CHUNGBUK_FISCAL_LATEST_SGG_CODE_MAP.get(code, code),
            )
            for code, (
                ctpv_nm,
                sgg_nm,
            ) in CHUNGBUK_FISCAL_INDEPENDENCE_CODE_NAME_MAP.items()
        }
        mapping["33"] = ("충청북도", None, CHUNGBUK_TOTAL_CODE)
        return mapping

    admin_code_mapping = load_admin_dong_sgg_mapping(ADMIN_DONG_CODE_PATH)
    region_name_mapping, normalized_code_mapping = build_nationwide_kosis_sgg_mappings(
        rows, admin_code_mapping
    )
    return {
        raw_code: (
            ctpv_nm,
            sgg_nm,
            normalized_code_mapping.get(raw_code, raw_code).zfill(5),
        )
        for raw_code, (ctpv_nm, sgg_nm) in region_name_mapping.items()
    }


def resolve_region(
    row: dict[str, str],
    *,
    scope: str,
    raw_region_mapping: dict[str, tuple[str, str | None, str]],
) -> tuple[str, str | None, str] | None:
    ctpv_nm = blank_to_none(row.get("시도"))
    if ctpv_nm:
        sgg_cd = str(row.get("C1", "")).strip().zfill(5)
        sgg_nm = blank_to_none(row.get("시군구"))
        return ctpv_nm, sgg_nm, sgg_cd

    raw_code = str(row.get("C1", "")).strip()
    mapped_region = raw_region_mapping.get(raw_code)
    if mapped_region is None:
        return None
    return mapped_region


def transform_row(
    row: dict[str, str],
    *,
    scope: str,
    raw_region_mapping: dict[str, tuple[str, str | None, str]],
) -> dict[str, object] | None:
    grp_nm = blank_to_none(row.get("ITM_NM"))
    if grp_nm != TARGET_GROUP_NAME:
        return None

    region = resolve_region(row, scope=scope, raw_region_mapping=raw_region_mapping)
    if region is None:
        return None
    ctpv_nm, sgg_nm, sgg_cd = region
    if scope == "chungbuk" and ctpv_nm not in {"충청북도", "충북"}:
        return None

    stdr_yr = str(row.get("PRD_DE", "")).strip()
    if len(sgg_cd) != 5 or len(stdr_yr) != 4 or not grp_nm:
        return None
    return {
        "sgg_cd": sgg_cd,
        "ctpv_nm": "충청북도" if scope == "chungbuk" and ctpv_nm == "충북" else ctpv_nm,
        "sgg_nm": sgg_nm,
        "stdr_yr": stdr_yr,
        "grp_nm": grp_nm,
        "fsc_indep_rt": parse_decimal(row.get("DT")),
    }
