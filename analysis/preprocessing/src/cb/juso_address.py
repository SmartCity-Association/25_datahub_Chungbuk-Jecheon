from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from cb.admin_dong_mapping import AdminDongMapper


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config" / "api_keys.json"
JUSO_API_URL = "https://business.juso.go.kr/addrlink/addrLinkApi.do"

ROAD_ADDRESS_CORE_PATTERN = re.compile(r"^(.*?(?:대로|로|길)\s*\d+(?:-\d+)?)(?:\s+.*)?$")
WHITESPACE_PATTERN = re.compile(r"\s+")
PAREN_PATTERN = re.compile(r"\([^)]*\)")
ROAD_NUMBER_SPACING_PATTERN = re.compile(r"((?:대로|로|길))(\d)")


@dataclass(frozen=True)
class JusoAddressResult:
    query_address: str
    road_address: str | None
    road_address_part1: str | None
    parcel_address: str | None


def load_juso_api_key(config_path: Path = CONFIG_PATH) -> str:
    if not config_path.exists():
        raise FileNotFoundError(
            f"API 키 설정 파일을 찾을 수 없습니다: {config_path}. "
            "config/api_keys.json.example 파일을 복사해 config/api_keys.json 을 생성하세요."
        )

    config = json.loads(config_path.read_text(encoding="utf-8"))
    api_key = str(config.get("juso", {}).get("api_key", "")).strip()
    if not api_key:
        raise RuntimeError("config/api_keys.json 에 juso.api_key 값이 없습니다.")
    return api_key


def normalize_address_text(address: str | None) -> str:
    normalized = str(address or "").strip()
    if not normalized:
        return ""
    normalized = PAREN_PATTERN.sub(" ", normalized)
    normalized = WHITESPACE_PATTERN.sub(" ", normalized).strip()
    return normalized


def build_juso_query_address(address: str | None) -> str:
    normalized = normalize_address_text(address)
    if not normalized:
        return ""

    match = ROAD_ADDRESS_CORE_PATTERN.match(normalized)
    if match:
        normalized = match.group(1).strip()
    normalized = ROAD_NUMBER_SPACING_PATTERN.sub(r"\1 \2", normalized)
    normalized = WHITESPACE_PATTERN.sub(" ", normalized).strip()
    return normalized


class JusoRoadAddressConverter:
    def __init__(
        self,
        *,
        api_key: str,
        session: requests.Session | None = None,
        timeout: int = 10,
        count_per_page: int = 10,
    ) -> None:
        self.api_key = api_key
        self.timeout = timeout
        self.count_per_page = count_per_page
        self._session = session or requests.Session()
        self._owns_session = session is None

    @classmethod
    def from_config(
        cls,
        *,
        config_path: Path = CONFIG_PATH,
        timeout: int = 10,
        count_per_page: int = 10,
    ) -> "JusoRoadAddressConverter":
        return cls(
            api_key=load_juso_api_key(config_path),
            timeout=timeout,
            count_per_page=count_per_page,
        )

    def close(self) -> None:
        if self._owns_session:
            self._session.close()

    def convert_to_parcel_address(self, address: str | None) -> JusoAddressResult | None:
        query_address = build_juso_query_address(address)
        if not query_address:
            return None

        try:
            response = self._session.get(
                JUSO_API_URL,
                params={
                    "confmKey": self.api_key,
                    "currentPage": 1,
                    "countPerPage": self.count_per_page,
                    "keyword": query_address,
                    "resultType": "json",
                    "hstryYn": "Y",
                    "firstSort": "none",
                    "addInfoYn": "Y",
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError):
            return None

        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, dict):
            return None
        common = results.get("common") or {}
        if not isinstance(common, dict):
            return None
        error_code = str(common.get("errorCode", "0")).strip()
        if error_code not in {"0", ""}:
            return None

        juso_list = results.get("juso") or []
        if not isinstance(juso_list, list) or not juso_list or not isinstance(juso_list[0], dict):
            return None

        first_item = juso_list[0]
        return JusoAddressResult(
            query_address=query_address,
            road_address=normalize_address_text(first_item.get("roadAddr")),
            road_address_part1=normalize_address_text(first_item.get("roadAddrPart1")),
            parcel_address=normalize_address_text(first_item.get("jibunAddr")),
        )


def build_optional_juso_converter(
    *,
    config_path: Path = CONFIG_PATH,
    timeout: int = 10,
    count_per_page: int = 10,
) -> JusoRoadAddressConverter | None:
    try:
        return JusoRoadAddressConverter.from_config(
            config_path=config_path,
            timeout=timeout,
            count_per_page=count_per_page,
        )
    except (FileNotFoundError, RuntimeError):
        return None


def choose_with_juso_fallback(
    *,
    mapper: AdminDongMapper,
    row: dict[str, Any],
    address_columns: tuple[str, ...],
    juso_converter: JusoRoadAddressConverter | None = None,
    juso_source_columns: tuple[str, ...] | None = None,
    **choose_kwargs: Any,
):
    mapping = mapper.choose(
        row,
        address_columns=address_columns,
        **choose_kwargs,
    )
    if mapping is not None or juso_converter is None:
        return mapping

    candidate_columns = juso_source_columns or address_columns
    for source_column in candidate_columns:
        source_address = normalize_address_text(row.get(source_column))
        if not source_address:
            continue

        converted = juso_converter.convert_to_parcel_address(source_address)
        if converted is None or not converted.parcel_address:
            continue

        retry_row = dict(row)
        retry_row["_juso_parcel_addr"] = converted.parcel_address
        mapping = mapper.choose(
            retry_row,
            address_columns=("_juso_parcel_addr",),
            **choose_kwargs,
        )
        if mapping is not None:
            return mapping

    return None
