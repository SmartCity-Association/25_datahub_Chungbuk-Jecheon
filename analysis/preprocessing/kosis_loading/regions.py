from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re

REFERENCE_PATH = (
    Path(__file__).resolve().parents[1] / "reference/KIKmix.20261012(말소코드포함).xlsx"
)
REFERENCE_DATE = "20261012"
NAME_ALIASES = {
    ("인천광역시", "남구"): ("인천광역시", "미추홀구"),
    ("경상남도", "통합창원시"): ("경상남도", "창원시"),
}


@dataclass(frozen=True)
class Region:
    code: str
    province: str
    city: str
    created: str
    abolished: str

    @property
    def active(self) -> bool:
        return self.created <= REFERENCE_DATE and (
            not self.abolished or self.abolished > REFERENCE_DATE
        )


class RegionIndex:
    def __init__(self, records: list[Region]):
        self.records = records
        self.by_code = {r.code: r for r in records}
        self.by_name = defaultdict(list)
        self.active_by_name = defaultdict(list)
        for r in records:
            self.by_name[r.province, r.city].append(r)
            if r.active:
                self.active_by_name[r.province, r.city].append(r)
        self.province_successors = {}
        active_provinces = [r for r in records if not r.city and r.active]
        for old in records:
            if old.city or old.active or not old.abolished:
                continue
            old_cities = {
                r.city
                for r in records
                if r.province == old.province
                and r.city
                and r.abolished == old.abolished
            }
            # A province succession requires matching effective dates and all
            # county names; this does not infer county splits or allocations.
            candidates = [
                new.province
                for new in active_provinces
                if new.created == old.abolished
                and (
                    re.sub(r"특별자치도$|도$", "", old.province)
                    == re.sub(r"특별자치도$|도$", "", new.province)
                    or (
                        len(old_cities) >= 2
                        and old_cities.issubset(
                            {
                                r.city
                                for r in records
                                if r.active and r.province == new.province
                            }
                        )
                    )
                )
            ]
            if len(set(candidates)) == 1:
                self.province_successors[old.province] = candidates[0]

    def resolve(self, province: str, city: str, code: str = "") -> Region:
        city = re.sub(r"\s*\(변동전\)\s*$", "", city).strip()
        province, city = NAME_ALIASES.get((province, city), (province, city))
        province = self.province_successors.get(province, province)
        candidates = self.active_by_name.get((province, city), [])
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            # Sejong has both province and municipality rows. Preserve the
            # existing table convention rather than selecting by workbook order.
            exact = [r for r in candidates if r.code == code]
            if len(exact) == 1:
                return exact[0]
            raise ValueError(f"지역 코드 후보가 여러 개입니다: {province} {city}")
        if " " not in city and city.endswith("구"):
            candidates = [
                r
                for r in self.records
                if r.active and r.province == province and r.city.endswith(" " + city)
            ]
            if len(candidates) == 1:
                return candidates[0]
        historical = [
            r
            for r in self.records
            if r.city == city
            and self.province_successors.get(r.province, r.province) == province
        ]
        exact = [r for r in historical if r.code == code]
        if len(exact) == 1:
            return exact[0]
        if len(historical) == 1:
            # Preserve source geography for transfers/splits. In the transfer
            # year both old and new counties may have distinct observations.
            return historical[0]
        raise ValueError(
            f"최신 지역 기준자료에서 매핑을 확정할 수 없습니다: {code} {province} {city}"
        )

    def normalize(self, row: dict) -> dict:
        province = str(row.get("ctpv_nm") or "")
        city = str(row.get("sgg_nm") or "")
        code = str(row["sgg_cd"])
        region = self.resolve(province, city, code)
        return {
            **row,
            "sgg_cd": region.code,
            "ctpv_nm": region.province,
            "sgg_nm": region.city if city else row.get("sgg_nm"),
        }


@lru_cache(maxsize=1)
def load_region_index() -> RegionIndex:
    from .rules.reference import load_xlsx_rows

    rows = load_xlsx_rows(REFERENCE_PATH)
    required = {
        "행정동코드",
        "시도명",
        "시군구명",
        "읍면동명",
        "법정동코드",
        "생성일자",
        "말소일자",
    }
    if not rows or not required.issubset(rows[0]):
        raise ValueError("KIKmix 지역 기준자료의 필수 컬럼이 없습니다.")
    records = {}
    for row in rows:
        code = row["행정동코드"].strip()
        if (
            len(code) != 10
            or not code.isdigit()
            or not code.endswith("00000")
            or row["법정동코드"].strip() != code
            or row["읍면동명"].strip()
        ):
            continue
        region = Region(
            code[:5],
            row["시도명"].strip(),
            row["시군구명"].strip(),
            row["생성일자"].strip(),
            row["말소일자"].strip(),
        )
        if not re.fullmatch(r"\d{8}", region.created) or (
            region.abolished and not re.fullmatch(r"\d{8}", region.abolished)
        ):
            raise ValueError(
                f"지역 기준자료의 생성/말소일자가 올바르지 않습니다: {region}"
            )
        if region.code in records and records[region.code] != region:
            raise ValueError(f"지역 기준자료에 상충 코드가 있습니다: {region.code}")
        records[region.code] = region
    if not records:
        raise ValueError("KIKmix 지역 기준자료에 시군구 코드가 없습니다.")
    return RegionIndex(list(records.values()))
