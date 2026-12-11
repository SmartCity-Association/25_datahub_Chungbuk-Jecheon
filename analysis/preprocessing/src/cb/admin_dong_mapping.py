from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


SIDO_ALIASES = {
    "서울": "서울특별시",
    "부산": "부산광역시",
    "대구": "대구광역시",
    "인천": "인천광역시",
    "광주": "광주광역시",
    "대전": "대전광역시",
    "울산": "울산광역시",
    "세종": "세종특별자치시",
    "경개도": "경기도",
    "경기": "경기도",
    "강원도": "강원특별자치도",
    "강원": "강원특별자치도",
    "충북": "충청북도",
    "충남": "충청남도",
    "전북": "전북특별자치도",
    "전라북도": "전북특별자치도",
    "전북특별차치도": "전북특별자치도",
    "전남": "전라남도",
    "경북": "경상북도",
    "경남": "경상남도",
    "경상남동": "경상남도",
    "제주": "제주특별자치도",
}

HANGUL_NUMBER_BY_DIGIT = {
    "1": "일",
    "2": "이",
    "3": "삼",
    "4": "사",
    "5": "오",
    "6": "육",
    "7": "칠",
    "8": "팔",
    "9": "구",
}
DIGIT_BY_HANGUL_NUMBER = {value: key for key, value in HANGUL_NUMBER_BY_DIGIT.items()}
LOCALITY_ALIASES = {
    "삼섬동": "삼성동",
}


@dataclass(frozen=True)
class AdminDongMapping:
    admin_dong_code: str
    sido_name: str
    sigungu_name: str
    eup_myeon_dong_name: str
    legal_dong_code: str
    dong_ri_name: str
    created_ymd: str
    retired_ymd: str


@dataclass
class AdminDongMapper:
    mappings_by_area: dict[tuple[str, str], list[AdminDongMapping]]
    mappings_by_admin_code: dict[str, AdminDongMapping]
    mappings_by_legal_code: dict[str, list[AdminDongMapping]]
    sido_names: list[str]

    @classmethod
    def from_csv(
        cls,
        mapping_csv_path: Path,
        *,
        sido_name: str | None = None,
        include_retired: bool = False,
    ) -> "AdminDongMapper":
        mappings_by_area: dict[tuple[str, str], list[AdminDongMapping]] = {}
        mappings_by_admin_code: dict[str, AdminDongMapping] = {}
        mappings_by_legal_code: dict[str, list[AdminDongMapping]] = {}
        sido_names: set[str] = set()

        with mapping_csv_path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            for row in reader:
                retired_ymd = normalize_ymd(row.get("말소일자"))
                if retired_ymd and not include_retired:
                    continue
                if sido_name and row.get("시도명", "").strip() != sido_name:
                    continue

                admin_dong_code = row.get("행정동코드", "").strip()
                legal_dong_code = row.get("법정동코드", "").strip()
                row_sido_name = canonicalize_sido_name(row.get("시도명", "").strip())
                sigungu_name = row.get("시군구명", "").strip()
                eup_myeon_dong_name = row.get("읍면동명", "").strip()
                dong_ri_name = row.get("동리명", "").strip()
                if len(admin_dong_code) != 10 or len(legal_dong_code) != 10 or not row_sido_name:
                    continue
                if not eup_myeon_dong_name and not dong_ri_name:
                    continue
                if not eup_myeon_dong_name:
                    eup_myeon_dong_name = dong_ri_name

                record = AdminDongMapping(
                    admin_dong_code=admin_dong_code,
                    sido_name=row_sido_name,
                    sigungu_name=sigungu_name,
                    eup_myeon_dong_name=eup_myeon_dong_name,
                    legal_dong_code=legal_dong_code,
                    dong_ri_name=dong_ri_name,
                    created_ymd=normalize_ymd(row.get("생성일자")),
                    retired_ymd=retired_ymd,
                )
                sido_names.add(row_sido_name)
                mappings_by_admin_code.setdefault(admin_dong_code, record)
                mappings_by_legal_code.setdefault(legal_dong_code, []).append(record)
                if eup_myeon_dong_name or dong_ri_name not in {row_sido_name, sigungu_name}:
                    mappings_by_area.setdefault((row_sido_name, sigungu_name), []).append(record)

        for key, mappings in mappings_by_area.items():
            deduped = {
                (mapping.admin_dong_code, mapping.legal_dong_code): mapping
                for mapping in mappings
                if mapping.eup_myeon_dong_name or mapping.dong_ri_name
            }
            mappings_by_area[key] = sorted(
                deduped.values(),
                key=lambda mapping: max(
                    len(normalize_text(mapping.dong_ri_name)),
                    len(normalize_text(mapping.eup_myeon_dong_name)),
                ),
                reverse=True,
            )

        if not mappings_by_admin_code:
            raise RuntimeError(f"사용 가능한 행정동 매핑을 찾지 못했습니다: {mapping_csv_path}")

        return cls(
            mappings_by_area=mappings_by_area,
            mappings_by_admin_code=mappings_by_admin_code,
            mappings_by_legal_code=mappings_by_legal_code,
            sido_names=sorted(sido_names, key=len, reverse=True),
        )

    def choose(
        self,
        row: dict[str, str],
        *,
        address_columns: tuple[str, ...] = (),
        admin_code_columns: tuple[str, ...] = (),
        legal_code_columns: tuple[str, ...] = (),
        sido_columns: tuple[str, ...] = (),
        sigungu_columns: tuple[str, ...] = (),
        eup_myeon_dong_columns: tuple[str, ...] = (),
        dong_ri_columns: tuple[str, ...] = (),
        reference_ymd: str | None = None,
        default_sido_name: str | None = None,
    ) -> AdminDongMapping | None:
        mapping = self.choose_by_codes(
            row,
            admin_code_columns=admin_code_columns,
            legal_code_columns=legal_code_columns,
            reference_ymd=reference_ymd,
        )
        if mapping:
            return mapping

        mapping = self.choose_by_names(
            row,
            sido_columns=sido_columns,
            sigungu_columns=sigungu_columns,
            eup_myeon_dong_columns=eup_myeon_dong_columns,
            dong_ri_columns=dong_ri_columns,
            reference_ymd=reference_ymd,
            default_sido_name=default_sido_name,
        )
        if mapping:
            return mapping

        for column in address_columns:
            mapping = self.choose_by_address(
                row.get(column),
                reference_ymd=reference_ymd,
                default_sido_name=default_sido_name,
            )
            if mapping:
                return mapping
        return None

    def choose_by_codes(
        self,
        row: dict[str, str],
        *,
        admin_code_columns: tuple[str, ...] = (),
        legal_code_columns: tuple[str, ...] = (),
        reference_ymd: str | None = None,
    ) -> AdminDongMapping | None:
        for column in admin_code_columns:
            admin_code = normalize_code(row.get(column), 10)
            if admin_code and admin_code in self.mappings_by_admin_code:
                mapping = self.mappings_by_admin_code[admin_code]
                return mapping if is_effective(mapping, reference_ymd) else None

        for column in legal_code_columns:
            legal_code = normalize_code(row.get(column), 10)
            mappings = self.mappings_by_legal_code.get(legal_code or "")
            if mappings:
                return self.choose_by_legal_code(legal_code, reference_ymd=reference_ymd)[0]
        return None

    def choose_by_legal_code(
        self,
        legal_code: str | None,
        *,
        disambiguation_text: str | None = None,
        match_mode: str = "exact",
        reference_ymd: str | None = None,
    ) -> tuple[AdminDongMapping | None, bool]:
        legal_code = normalize_code(legal_code, 10)
        mappings = self.mappings_by_legal_code.get(legal_code or "")
        if not mappings:
            return None, False

        mappings = sort_by_effective_date(mappings, reference_ymd)
        unique_by_admin_code = {mapping.admin_dong_code: mapping for mapping in mappings}
        if len(unique_by_admin_code) == 1:
            return next(iter(unique_by_admin_code.values())), False

        normalized_text = normalize_text(disambiguation_text)
        if normalized_text:
            matching_records = [
                mapping
                for mapping in mappings
                if is_mapping_name_match(mapping, normalized_text, match_mode=match_mode)
            ]
            unique_matching_by_admin_code = {
                mapping.admin_dong_code: mapping
                for mapping in matching_records
            }
            if len(unique_matching_by_admin_code) == 1:
                return next(iter(unique_matching_by_admin_code.values())), False

        return sorted(unique_by_admin_code.values(), key=lambda mapping: mapping.admin_dong_code)[0], True

    def choose_by_names(
        self,
        row: dict[str, str],
        *,
        sido_columns: tuple[str, ...] = (),
        sigungu_columns: tuple[str, ...] = (),
        eup_myeon_dong_columns: tuple[str, ...] = (),
        dong_ri_columns: tuple[str, ...] = (),
        reference_ymd: str | None = None,
        default_sido_name: str | None = None,
    ) -> AdminDongMapping | None:
        sido_name = first_present(row, sido_columns) or default_sido_name
        sigungu_name = first_present(row, sigungu_columns)
        eup_myeon_dong_name = first_present(row, eup_myeon_dong_columns)
        dong_ri_name = first_present(row, dong_ri_columns)
        if not sido_name or not sigungu_name:
            return None

        rest_addr = normalize_text(" ".join(value for value in (eup_myeon_dong_name, dong_ri_name) if value))
        if not rest_addr:
            return None
        return find_mapping_in_area(
            self.mappings_by_area.get((sido_name, sigungu_name), []),
            rest_addr,
            reference_ymd=reference_ymd,
        )

    def choose_by_address(
        self,
        address: str | None,
        *,
        reference_ymd: str | None = None,
        default_sido_name: str | None = None,
    ) -> AdminDongMapping | None:
        clean_addr = normalize_text(address)
        if not clean_addr:
            return None

        detected_area = detect_area(clean_addr, self, default_sido_name=default_sido_name)
        if detected_area:
            sido_name, sigungu_name, rest_addr = detected_area
            mapping = find_mapping_in_area(
                self.mappings_by_area.get((sido_name, sigungu_name), []),
                rest_addr,
                reference_ymd=reference_ymd,
            )
            if mapping:
                return mapping

        for sido_name, sigungu_name, rest_addr in iter_fallback_areas(
            clean_addr,
            self,
            default_sido_name=default_sido_name,
        ):
            mapping = find_mapping_in_area(
                self.mappings_by_area.get((sido_name, sigungu_name), []),
                rest_addr,
                reference_ymd=reference_ymd,
            )
            if mapping:
                return mapping
        return None


def first_present(row: dict[str, str], columns: Iterable[str]) -> str | None:
    for column in columns:
        value = str(row.get(column, "")).strip()
        if value:
            return value
    return None


def normalize_code(value: str | None, length: int) -> str | None:
    normalized = re.sub(r"\D", "", str(value or ""))
    if not normalized:
        return None
    return normalized.zfill(length)


def normalize_ymd(value: str | None) -> str:
    normalized = re.sub(r"\D", "", str(value or ""))
    return normalized if len(normalized) == 8 else ""


def normalize_text(value: str | None) -> str:
    value = str(value or "").strip()
    for source, target in sorted(SIDO_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if value.startswith(target):
            break
        if value == source or value.startswith(f"{source} "):
            value = f"{target}{value[len(source):]}"
            break
    for source, target in LOCALITY_ALIASES.items():
        value = value.replace(source, target)
    value = re.sub(
        r"([가-힣]+)([1-9])(동|가|리)",
        lambda match: f"{match.group(1)}{HANGUL_NUMBER_BY_DIGIT[match.group(2)]}{match.group(3)}",
        value,
    )
    return re.sub(r"[\s,./()·ㆍ･・•\-?]", "", value)


def canonicalize_sido_name(value: str | None) -> str:
    raw_value = str(value or "").strip()
    return SIDO_ALIASES.get(raw_value, raw_value)


def iter_normalized_name_variants(value: str | None) -> list[str]:
    raw_value = str(value or "").strip()
    if not raw_value:
        return []

    variants = {normalize_text(raw_value)}
    match = re.fullmatch(r"(.+?)제([1-9])동", raw_value)
    if match:
        variants.add(normalize_text(f"{match.group(1)}{match.group(2)}동"))

    match = re.fullmatch(r"(.+?)([1-9])동", raw_value)
    if match:
        variants.add(normalize_text(f"{match.group(1)}제{match.group(2)}동"))

    match = re.fullmatch(r"(.+?)동([1-9])가", raw_value)
    if match:
        variants.add(normalize_text(f"{match.group(1)}{match.group(2)}가"))

    match = re.fullmatch(r"(.+?)([1-9])가", raw_value)
    if match:
        variants.add(normalize_text(f"{match.group(1)}동{match.group(2)}가"))

    match = re.fullmatch(r"(.+?)([일이삼사오육칠팔구])동", raw_value)
    if match and match.group(2) in DIGIT_BY_HANGUL_NUMBER:
        variants.add(normalize_text(f"{match.group(1)}{DIGIT_BY_HANGUL_NUMBER[match.group(2)]}동"))
        variants.add(normalize_text(f"{match.group(1)}동"))

    match = re.fullmatch(r"(.+?)(동|읍|면|리)", raw_value)
    if match and len(match.group(1)) >= 2:
        variants.add(normalize_text(match.group(1)))

    return [variant for variant in variants if variant]


def detect_sido(clean_addr: str, mapper: AdminDongMapper) -> str | None:
    for sido_name in mapper.sido_names:
        if clean_addr.startswith(normalize_text(sido_name)):
            return sido_name
    return None


def detect_area(
    clean_addr: str,
    mapper: AdminDongMapper,
    *,
    default_sido_name: str | None = None,
) -> tuple[str, str, str] | None:
    sido_name = detect_sido(clean_addr, mapper)
    if not sido_name:
        if not default_sido_name:
            return None
        sido_name = default_sido_name
        rest = clean_addr
    else:
        rest = clean_addr[len(normalize_text(sido_name)):]

    sigungu_candidates = [
        sigungu_name
        for area_sido, sigungu_name in mapper.mappings_by_area
        if area_sido == sido_name
    ]
    for sigungu_name in sorted(set(sigungu_candidates), key=lambda value: len(normalize_text(value)), reverse=True):
        sigungu_clean = normalize_text(sigungu_name)
        if not sigungu_clean or rest.startswith(sigungu_clean):
            return sido_name, sigungu_name, rest[len(sigungu_clean):]
    return sido_name, "", rest


def iter_fallback_areas(
    clean_addr: str,
    mapper: AdminDongMapper,
    *,
    default_sido_name: str | None = None,
):
    sido_name = detect_sido(clean_addr, mapper)
    if not sido_name:
        if not default_sido_name:
            return
        sido_name = default_sido_name
        rest = clean_addr
    else:
        rest = clean_addr[len(normalize_text(sido_name)):]
    base_match = re.match(r".+?[시군구]", rest)
    if not base_match:
        return
    base_sgg = base_match.group(0)
    rest_after_base = rest[len(base_sgg):]
    for area_sido, sigungu_name in sorted(
        mapper.mappings_by_area,
        key=lambda area: len(normalize_text(area[1])),
        reverse=True,
    ):
        sigungu_clean = normalize_text(sigungu_name)
        if area_sido == sido_name and sigungu_clean.startswith(base_sgg) and sigungu_clean != base_sgg:
            yield area_sido, sigungu_name, rest_after_base


def find_mapping_in_area(
    mappings: list[AdminDongMapping],
    rest_addr: str,
    *,
    reference_ymd: str | None = None,
) -> AdminDongMapping | None:
    best_match: tuple[tuple[int, int, int, int, int, int], AdminDongMapping] | None = None
    for mapping in mappings:
        legal_names = iter_normalized_name_variants(mapping.dong_ri_name)
        admin_names = iter_normalized_name_variants(mapping.eup_myeon_dong_name)
        primary_admin_name = normalize_text(mapping.eup_myeon_dong_name)
        for legal_name in legal_names:
            if legal_name and legal_name in rest_addr:
                score = (
                    *effective_score(mapping, reference_ymd),
                    2,
                    int(legal_name != primary_admin_name),
                    len(legal_name),
                    rest_addr.find(legal_name),
                )
                if best_match is None or score > best_match[0]:
                    best_match = (score, mapping)
        for admin_name in admin_names:
            if admin_name and admin_name in rest_addr:
                score = (
                    *effective_score(mapping, reference_ymd),
                    1,
                    0,
                    len(admin_name),
                    rest_addr.find(admin_name),
                )
                if best_match is None or score > best_match[0]:
                    best_match = (score, mapping)
    return None if best_match is None else best_match[1]


def is_effective(mapping: AdminDongMapping, reference_ymd: str | None) -> bool:
    reference_ymd = normalize_ymd(reference_ymd)
    if not reference_ymd:
        return not mapping.retired_ymd
    return (
        (not mapping.created_ymd or mapping.created_ymd <= reference_ymd)
        and (not mapping.retired_ymd or reference_ymd < mapping.retired_ymd)
    )


def effective_score(mapping: AdminDongMapping, reference_ymd: str | None) -> tuple[int, int]:
    reference_ymd = normalize_ymd(reference_ymd)
    created = int(mapping.created_ymd or "0")
    retired = int(mapping.retired_ymd or "99991231")
    if not reference_ymd:
        return (2 if not mapping.retired_ymd else 1, created)

    reference = int(reference_ymd)
    if (not mapping.created_ymd or created <= reference) and reference < retired:
        return (3, created)
    if mapping.created_ymd and reference < created:
        return (2, -created)
    return (1, retired)


def sort_by_effective_date(
    mappings: list[AdminDongMapping],
    reference_ymd: str | None,
) -> list[AdminDongMapping]:
    return sorted(
        mappings,
        key=lambda mapping: (*effective_score(mapping, reference_ymd), mapping.admin_dong_code),
        reverse=True,
    )


def is_mapping_name_match(
    mapping: AdminDongMapping,
    normalized_text: str,
    *,
    match_mode: str,
) -> bool:
    candidate_names = [
        *iter_normalized_name_variants(mapping.dong_ri_name),
        *iter_normalized_name_variants(mapping.eup_myeon_dong_name),
    ]
    if match_mode == "contains":
        return any(candidate and candidate in normalized_text for candidate in candidate_names)
    return any(candidate and candidate == normalized_text for candidate in candidate_names)
