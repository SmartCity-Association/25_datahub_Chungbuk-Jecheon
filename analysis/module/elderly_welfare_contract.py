"""고령인구 복지취약지역 분석 결과 4종 검증·적재 공통 처리.

입력: 복지취약지역_공간분석_결과.xlsx(시트 1·3·4·5), 고령생활인구_격자.csv
계약: eldrly_wlfar_analysis_result_schema.json (컬럼 대응·자료형·표준용어)
원천 값은 다시 계산하지 않는다. 자료형 정밀도를 넘는 값, 코드·범위 위반, 파일 간 합계 불일치는 적재 전에 중단한다.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import defaultdict
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
import logging
LOGGER = logging.getLogger(__name__)

CONTRACT_PATH = PROJECT_ROOT / "config/elderly_welfare_contract.json"
DEFAULT_INPUT_DIR = PROJECT_ROOT / "data/analysis/elderly_welfare/mart"
DEFAULT_DB_CONFIG = PROJECT_ROOT / "config/db_config.json"
DEFAULT_CRTR_YM = "202512"
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]*\Z")
NUMERIC_TEXT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")


@dataclass(frozen=True)
class Column:
    source: object
    target: str
    db_type: str
    nullable: bool
    logical_name: str
    transform: str
    kind: str
    length: int
    scale: int
    minimum: Decimal | None
    maximum: Decimal | None
    allowed: tuple[str, ...] | None
    description: str


@dataclass(frozen=True)
class Table:
    key: str
    table_name: str
    description: str
    period_column: str
    pk_columns: tuple[str, ...]
    indexes: tuple[tuple[str, ...], ...]
    columns: tuple[Column, ...]
    raw: dict


@dataclass
class Prepared:
    table: Table
    payload: Path
    rows: int
    periods: tuple[str, ...]


def validate_identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value) or len(value) > 63:
        raise ValueError(f"PostgreSQL 식별자 규칙 위반: {value!r}")
    return value


def parse_db_type(value: str):
    m = re.fullmatch(r"(CHAR|VARCHAR|NUMERIC)\(([0-9]+)(?:,([0-9]+))?\)", value)
    if not m:
        raise ValueError(f"지원하지 않는 자료형: {value}")
    return m[1], int(m[2]), int(m[3] or 0)


def load_contract(path: Path = CONTRACT_PATH):
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if raw.get("version") != 1:
        raise ValueError("계약 버전이 다릅니다")
    allowed_sets = raw["code_values"]
    tables = []
    for t in raw["tables"]:
        cols = []
        for c in t["columns"]:
            kind, length, scale = parse_db_type(c["db_type"])
            allowed = c.get("allowed")
            if allowed:
                values = allowed_sets[allowed]
                allowed = tuple(values) if isinstance(values, list) else tuple(values.keys())
            cols.append(Column(c["source"], validate_identifier(c["target"]), c["db_type"], bool(c["nullable"]),
                               c["logical_name"], c["transform"], kind, length, scale,
                               Decimal(str(c["min"])) if "min" in c else None,
                               Decimal(str(c["max"])) if "max" in c else None, allowed, c["description"]))
        targets = [c.target for c in cols]
        if len(set(targets)) != len(targets) or not set(t["pk_columns"]) <= set(targets):
            raise ValueError(f"컬럼 정의 오류: {t['table_name']}")
        tables.append(Table(t["key"], validate_identifier(t["table_name"]), t["description"], t["period_column"],
                            tuple(t["pk_columns"]), tuple(tuple(i) for i in t["indexes"]), tuple(cols), t))
    return raw, tuple(tables)


CONTRACT, TABLES = load_contract()
PREFIX_TO_SIGUN = {r["sgg_prefix"]: (r["sigun_cd"], r["sigun_nm"]) for r in CONTRACT["regional_hierarchy"]}
NAME_TO_SIGUN = {nm: cd for cd, nm in PREFIX_TO_SIGUN.values()}
CTPV = CONTRACT["ctpv"]


# ---------------------------------------------------------------- 값 변환
def to_decimal(value) -> Decimal | None:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if isinstance(value, bool):
        raise ValueError(f"숫자가 아님: {value!r}")
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None if value != value else (_ for _ in ()).throw(ValueError("무한대 값"))
        text = repr(value)          # 엑셀에 저장된 최단 표현(53.85 → '53.85')
    else:
        text = str(value).strip()
    if not NUMERIC_TEXT.fullmatch(text):
        raise ValueError(f"숫자 형식 오류: {value!r}")
    return Decimal(text)


def convert(value, c: Column):
    if c.kind == "NUMERIC":
        number = to_decimal(value)
        if number is None:
            out = None
        else:
            try:
                exact = number.quantize(Decimal(1).scaleb(-c.scale))
            except InvalidOperation as exc:
                raise ValueError(f"{c.db_type}에 저장 불가: {value!r}") from exc
            if exact != number:
                raise ValueError(f"{c.db_type} 소수 자리를 넘는 값(반올림 시 원천 손실): {value!r}")
            if exact and exact.adjusted() >= c.length - c.scale:
                raise ValueError(f"{c.db_type} 범위 초과: {value!r}")
            if c.transform == "integral" and exact != exact.to_integral_value():
                raise ValueError(f"정수가 아님: {value!r}")
            out = exact
            if c.minimum is not None and out < c.minimum:
                raise ValueError(f"최솟값 {c.minimum} 미만: {value!r}")
            if c.maximum is not None and out > c.maximum:
                raise ValueError(f"최댓값 {c.maximum} 초과: {value!r}")
    else:
        out = None if value is None else str(value).strip()
        if out == "":
            out = None
        if out is not None:
            if "\x00" in out:
                raise ValueError("NUL 문자 포함")
            if len(out) > c.length:
                raise ValueError(f"{c.db_type} 길이 초과: {out!r}")
            if c.allowed and out not in c.allowed:
                raise ValueError(f"허용값이 아님: {out!r}")
    if out is None and not c.nullable:
        raise ValueError(f"NOT NULL 컬럼에 값이 없음: {c.target}")
    return out


def dong_code(value) -> str:
    text = str(int(value)) if isinstance(value, (int, float)) and not isinstance(value, bool) else str(value).strip()
    if not re.fullmatch(r"43[0-9]{8}", text):
        raise ValueError(f"충북 10자리 행정동코드가 아님: {value!r}")
    if text[:5] not in PREFIX_TO_SIGUN:
        raise ValueError(f"시군 대응표에 없는 행정동코드: {text}")
    return text


# ---------------------------------------------------------------- 원천 읽기
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_sheet(workbook, name):
    if name not in workbook.sheetnames:
        raise ValueError(f"시트 없음: {name}")
    rows = list(workbook[name].iter_rows(values_only=True))
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    body = [r for r in rows[1:] if any(v is not None and str(v).strip() != "" for v in r)]
    return header, [dict(zip(header, r)) for r in body]


def header_years(header, pattern):
    years = sorted({m[1] for h in header for m in [re.fullmatch(pattern, h)] if m})
    return years


def source_name(c: Column, header, years):
    names = c.source if isinstance(c.source, list) else [c.source]
    for n in names:
        n = n.format(**years)
        if n in header:
            return n
    return None


# ---------------------------------------------------------------- 테이블별 변환
def rows_vulnerability(table: Table, workbook, crtr_ym: str):
    header, rows = read_sheet(workbook, table.raw["sheet"])
    need = [c.source for c in table.columns if c.source]
    if header != need:
        raise ValueError(f"[{table.raw['sheet']}] 헤더 또는 순서가 계약과 다름\n  계약: {need}\n  원천: {header}")
    for i, r in enumerate(rows, 2):
        try:
            code = dong_code(r["행정동코드"])
            sigun_cd, sigun_nm = PREFIX_TO_SIGUN[code[:5]]
            if str(r["시군"]).strip() != sigun_nm:
                raise ValueError(f"시군명이 행정동코드와 맞지 않음: {r['시군']} / {code}")
            rec = {}
            for c in table.columns:
                v = {"param_crtr_ym": crtr_ym, "dong_cd": code, "derived_sigun_cd": sigun_cd}.get(c.transform, r.get(c.source) if c.source else None)
                rec[c.target] = convert(v, c)
            yield rec
        except (ValueError, KeyError) as exc:
            raise ValueError(f"[{table.raw['sheet']}] {i}행: {exc}") from exc


def rows_living(table: Table, workbook):
    dong_sheet, sgg_sheet = table.raw["sheet"]
    out = []
    years = None
    for sheet, unit in [(dong_sheet, "DONG"), (sgg_sheet, None)]:
        header, rows = read_sheet(workbook, sheet)
        ys = header_years(header, r"생활인구 ([0-9]{4})")
        if len(ys) != 2:
            raise ValueError(f"[{sheet}] 비교연도·기준연도 2개를 헤더에서 찾지 못함: {ys}")
        y = {"cmpr_yr": ys[0], "crtr_yr": ys[1]}
        if years and years != y:
            raise ValueError("읍면동·시군 시트의 연도가 다름")
        years = y
        for i, r in enumerate(rows, 2):
            try:
                if unit == "DONG":
                    code = dong_code(r["행정동코드"])
                    sigun_cd, sigun_nm = PREFIX_TO_SIGUN[code[:5]]
                    if str(r["시군"]).strip() != sigun_nm:
                        raise ValueError(f"시군명 불일치: {r['시군']}")
                    ctx = dict(anls_unit="DONG", rgn_cd=code, rgn_nm=r["읍면동"], derived_sigun_cd=sigun_cd, sigun_nm=sigun_nm)
                else:
                    name = str(r["시군"]).strip()
                    if name == CTPV["rgn_nm"]:
                        ctx = dict(anls_unit="CTPV", rgn_cd=CTPV["rgn_cd"], rgn_nm=name, derived_sigun_cd=None, sigun_nm=None)
                    elif name in NAME_TO_SIGUN:
                        ctx = dict(anls_unit="SGG", rgn_cd=NAME_TO_SIGUN[name], rgn_nm=name, derived_sigun_cd=NAME_TO_SIGUN[name], sigun_nm=name)
                    else:
                        raise ValueError(f"알 수 없는 시군명: {name}")
                rec = {}
                for c in table.columns:
                    if c.transform in ("header_crtr_yr", "header_cmpr_yr"):
                        v = years[c.transform[7:]]
                    elif c.transform in ctx:
                        v = ctx[c.transform]
                    else:
                        src = source_name(c, header, years)
                        if src is None and not c.nullable:
                            raise ValueError(f"원천 컬럼 없음: {c.source}")
                        v = r.get(src) if src else None
                    rec[c.target] = convert(v, c)
                if rec["anls_unit_se_cd"] == "CTPV" and rec["ctpv_rnk"] is not None:
                    raise ValueError("충청북도 전체 행에는 순위가 없어야 함")
                out.append(rec)
            except (ValueError, KeyError) as exc:
                raise ValueError(f"[{sheet}] {i}행: {exc}") from exc
    return out


def rows_population_rate(table: Table, workbook):
    sheet = table.raw["sheet"]
    header, rows = read_sheet(workbook, sheet)
    years = header_years(header, r"([0-9]{4})년")
    if len(years) < 2:
        raise ValueError(f"[{sheet}] 연도 헤더를 찾지 못함")
    cols = {c.target: c for c in table.columns}
    out, by_key = [], {}
    for i, r in enumerate(rows, 2):
        name = str(r["시군"]).strip()
        if name == CTPV["rgn_nm"]:
            unit, code = "CTPV", CTPV["rgn_cd"]
        elif name in NAME_TO_SIGUN:
            unit, code = "SGG", NAME_TO_SIGUN[name]
        else:
            raise ValueError(f"[{sheet}] {i}행: 알 수 없는 시군명 {name}")
        for y in years:
            try:
                rec = {"crtr_yr": convert(y, cols["crtr_yr"]), "anls_unit_se_cd": convert(unit, cols["anls_unit_se_cd"]),
                       "rgn_cd": convert(code, cols["rgn_cd"]), "rgn_nm": convert(name, cols["rgn_nm"]),
                       "eldrly_ppltn_rt": convert(r[f"{y}년"], cols["eldrly_ppltn_rt"])}
            except (ValueError, KeyError) as exc:
                raise ValueError(f"[{sheet}] {i}행 {y}년: {exc}") from exc
            by_key[(code, y)] = rec["eldrly_ppltn_rt"]
            out.append(rec)
        # 원천의 '5년 변화(%p)'는 적재하지 않고(파생값) 일치 여부만 확인
        change = [h for h in header if "변화" in h]
        if change and r.get(change[0]) is not None:
            last, prev = years[-1], str(int(years[-1]) - 5)
            if prev in years and abs(by_key[(code, last)] - by_key[(code, prev)] - to_decimal(r[change[0]])) > Decimal("0.011"):
                raise ValueError(f"[{sheet}] {name}: 5년 변화가 {prev}·{last}년 차이와 맞지 않음")
    return out


def rows_grid(table: Table, path: Path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        header = reader.fieldnames
        ys = header_years(header, r"65세 이상 생활인구 ([0-9]{4})")
        if len(ys) != 2:
            raise ValueError(f"격자 CSV 헤더에서 연도 2개를 찾지 못함: {header}")
        years = {"cmpr_yr": ys[0], "crtr_yr": ys[1]}
        need = [source_name(c, header, years) if c.source else None for c in table.columns]
        expect = [n for n in need if n]
        if header != expect:
            raise ValueError(f"격자 CSV 헤더 또는 순서가 계약과 다름\n  계약: {expect}\n  원천: {header}")
        for row in reader:
            try:
                if None in row or any(v is None for v in row.values()):
                    raise ValueError("CSV 행 형식 오류")
                code = dong_code(row["행정동코드"])
                rec = {}
                for c, src in zip(table.columns, need):
                    if c.transform in ("header_crtr_yr", "header_cmpr_yr"):
                        v = years[c.transform[7:]]
                    elif c.transform == "derived_sigun_cd":
                        v = PREFIX_TO_SIGUN[code[:5]][0]
                    elif c.transform == "dong_cd":
                        v = code
                    else:
                        v = row[src]
                    rec[c.target] = convert(v, c)
                if rec["grid_xcrd"] % 50 != 25 or rec["grid_ycrd"] % 50 != 25:
                    raise ValueError("50m 격자 중심좌표(끝자리 25·75)가 아님")
                yield rec
            except (ValueError, KeyError) as exc:
                raise ValueError(f"격자 CSV {reader.line_num}행: {exc}") from exc


# ---------------------------------------------------------------- 교차 검증
def cross_check(data: dict):
    vul = {r["mois_dong_cd"]: r for r in data["vulnerability"]}
    liv = data["living_population"]
    dong = {r["rgn_cd"]: r for r in liv if r["anls_unit_se_cd"] == "DONG"}
    sgg = {r["rgn_cd"]: r for r in liv if r["anls_unit_se_cd"] == "SGG"}
    ctpv = [r for r in liv if r["anls_unit_se_cd"] == "CTPV"]
    if set(vul) != set(dong):
        raise ValueError("복지취약 결과와 읍면동 생활인구의 행정동 목록이 다름")
    for code, r in dong.items():
        if r["rgn_nm"] != vul[code]["emd_nm"]:
            raise ValueError(f"읍면동명 불일치: {code} {r['rgn_nm']} / {vul[code]['emd_nm']}")
    if len(set(PREFIX_TO_SIGUN[c[:5]][0] for c in dong)) != len(sgg) or len(ctpv) != 1:
        raise ValueError("시군 11개·충청북도 1개 행 구성이 아님")
    ranks = sorted(r["ctpv_rnk"] for r in vul.values())
    if ranks != [Decimal(i) for i in range(1, len(vul) + 1)]:
        raise ValueError("복지취약지수 순위가 1~N 연속이 아님")
    measures = ["cmpr_yr_avg_dlylvng_ppltn_cnt", "crtr_yr_avg_dlylvng_ppltn_cnt",
                "cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt", "crtr_yr_eldrly_avg_dlylvng_ppltn_cnt"]
    # 읍면동 합 = 시군, 시군 합 = 충북 (각 값이 소수 1자리 반올림이므로 개수 × 0.05 이내)
    for parent_rows, children, label in [(sgg, defaultdict(list), "시군"), ({CTPV["rgn_cd"]: ctpv[0]}, defaultdict(list), "충청북도")]:
        source = dong.values() if label == "시군" else sgg.values()
        for r in source:
            children[r["sigun_cd"] if label == "시군" else CTPV["rgn_cd"]].append(r)
        for code, p in parent_rows.items():
            kids = children[code]
            tol = Decimal("0.05") * (len(kids) + 1)
            for m in measures:
                if abs(sum(k[m] for k in kids) - p[m]) > tol:
                    raise ValueError(f"{label} {p['rgn_nm']} {m}: 하위 합계와 차이가 반올림 범위를 넘음")
    for r in liv:
        if abs(r["crtr_yr_eldrly_avg_dlylvng_ppltn_cnt"] - r["cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt"] - r["eldrly_avg_dlylvng_ppltn_icdc_cnt"]) > Decimal("0.11"):
            raise ValueError(f"{r['rgn_nm']}: 증감(명)이 두 연도 차이와 맞지 않음")
    # 격자 합 = 읍면동(반올림 범위)
    grid_sum, grid_n = defaultdict(lambda: [Decimal(0), Decimal(0)]), defaultdict(int)
    for g in data["grid"]:
        s = grid_sum[g["mois_dong_cd"]]
        s[0] += g["cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt"]; s[1] += g["crtr_yr_eldrly_avg_dlylvng_ppltn_cnt"]
        grid_n[g["mois_dong_cd"]] += 1
        if abs(g["crtr_yr_eldrly_avg_dlylvng_ppltn_cnt"] - g["cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt"] - g["eldrly_avg_dlylvng_ppltn_icdc_cnt"]) > Decimal("0.11"):
            raise ValueError(f"격자 {g['grid_xcrd']},{g['grid_ycrd']}: 증감(명)이 두 연도 차이와 맞지 않음")
    if set(grid_sum) != set(dong):
        raise ValueError("격자의 행정동 목록이 읍면동 생활인구와 다름")
    g0 = data["grid"][0]
    if (g0["crtr_yr"], g0["cmpr_yr"]) != (ctpv[0]["crtr_yr"], ctpv[0]["cmpr_yr"]):
        raise ValueError("격자 CSV와 엑셀의 비교·기준 연도가 다름")
    worst = Decimal(0)
    for code, (a, b) in grid_sum.items():
        tol = Decimal("0.05") * (grid_n[code] + 1)
        for got, want in [(a, dong[code]["cmpr_yr_eldrly_avg_dlylvng_ppltn_cnt"]), (b, dong[code]["crtr_yr_eldrly_avg_dlylvng_ppltn_cnt"])]:
            if abs(got - want) > tol:
                raise ValueError(f"격자 합계가 읍면동 값과 맞지 않음: {code}")
            worst = max(worst, abs(got - want))
    LOGGER.info("교차 검증 완료: 행정동 %s개, 격자-읍면동 최대 차이 %s명(반올림 범위 이내)", len(dong), worst)


# ---------------------------------------------------------------- 준비·DDL·적재
@contextmanager
def prepare(input_dir: Path, crtr_ym: str):
    if not re.fullmatch(r"[0-9]{4}(0[1-9]|1[0-2])", crtr_ym):
        raise ValueError(f"--crtr-ym 형식 오류: {crtr_ym}")
    import openpyxl
    files = {k: input_dir / v for k, v in CONTRACT["source_files"].items()}
    for p in files.values():
        if not p.is_file():
            raise FileNotFoundError(f"입력 파일 없음: {p}")
    hashes = {k: sha256(p) for k, p in files.items()}
    wb = openpyxl.load_workbook(files["workbook"], read_only=True, data_only=True)
    try:
        data = {}
        for t in TABLES:
            if t.key == "vulnerability":
                data[t.key] = list(rows_vulnerability(t, wb, crtr_ym))
            elif t.key == "living_population":
                data[t.key] = rows_living(t, wb)
            elif t.key == "population_rate":
                data[t.key] = rows_population_rate(t, wb)
            else:
                data[t.key] = list(rows_grid(t, files["grid_csv"]))
            LOGGER.info("변환 완료: %s / %s행", t.table_name, f"{len(data[t.key]):,}")
    finally:
        wb.close()
    for t in TABLES:
        seen = set()
        for r in data[t.key]:
            key = tuple(r[c] for c in t.pk_columns)
            if key in seen:
                raise ValueError(f"{t.table_name}: 기본키 중복 {key}")
            seen.add(key)
        if not seen:
            raise ValueError(f"{t.table_name}: 적재할 행이 없음")
    cross_check(data)
    if {k: sha256(p) for k, p in files.items()} != hashes:
        raise ValueError("검증 중 입력 파일이 바뀌었습니다")
    with tempfile.TemporaryDirectory(prefix="eldrly_result_") as d:
        prepared = []
        for t in TABLES:
            path = Path(d) / f"{t.table_name}.csv"
            with path.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f, lineterminator="\n")
                for r in data[t.key]:
                    w.writerow(["" if r[c.target] is None else (format(r[c.target], "f") if isinstance(r[c.target], Decimal) else r[c.target]) for c in t.columns])
            periods = tuple(sorted({r[t.period_column] for r in data[t.key]}))
            prepared.append(Prepared(t, path, len(data[t.key]), periods))
        yield prepared, hashes


def quote(v) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def render_schema_sql(schema: str = "public") -> str:
    validate_identifier(schema)
    lines = ["-- 고령인구 복지취약지역 분석 결과 4종 테이블 생성", "-- db_insert/eldrly_wlfar_analysis_result_schema.json에서 생성. 기존 테이블 DROP/ALTER 없음.",
             "BEGIN;", ""]
    for t in TABLES:
        name = f"{schema}.{t.table_name}"
        defs = [f"    {c.target} {c.db_type}" + ("" if c.nullable else " NOT NULL") for c in t.columns]
        defs.append(f"    CONSTRAINT pk_{t.table_name[3:]} PRIMARY KEY ({', '.join(t.pk_columns)})")
        for c in t.columns:
            ex = []
            if c.target in ("mois_dong_cd",):
                ex.append(f"{c.target} ~ '^43[0-9]{{8}}$'")
            if c.target == "sigun_cd":
                ex.append(f"{c.target} ~ '^43[0-9]{{3}}$'")
            if c.target == "crtr_ym":
                ex.append(f"{c.target} ~ '^[0-9]{{4}}(0[1-9]|1[0-2])$'")
            if c.target in ("crtr_yr", "cmpr_yr"):
                ex.append(f"{c.target} ~ '^[0-9]{{4}}$'")
            if c.allowed:
                ex.append(f"{c.target} IN ({', '.join(quote(v) for v in c.allowed)})")
            if c.kind == "NUMERIC":
                ex.append(f"{c.target} <> 'NaN'::numeric")
            if c.minimum is not None:
                ex.append(f"{c.target} >= {c.minimum}")
            if c.maximum is not None:
                ex.append(f"{c.target} <= {c.maximum}")
            if ex:
                defs.append(f"    CHECK ({' AND '.join(ex)})")
        if "cmpr_yr" in {c.target for c in t.columns}:
            defs.append("    CHECK (cmpr_yr < crtr_yr)")
        if t.key == "living_population":
            defs.append("    CHECK ((anls_unit_se_cd = 'DONG' AND rgn_cd ~ '^43[0-9]{8}$' AND sigun_cd IS NOT NULL AND sigun_rnk IS NOT NULL)"
                        " OR (anls_unit_se_cd = 'SGG' AND rgn_cd = sigun_cd AND sigun_rnk IS NULL)"
                        " OR (anls_unit_se_cd = 'CTPV' AND rgn_cd = '43' AND sigun_cd IS NULL AND ctpv_rnk IS NULL AND sigun_rnk IS NULL))")
        if t.key == "population_rate":
            defs.append("    CHECK ((anls_unit_se_cd = 'SGG' AND rgn_cd ~ '^43[0-9]{3}$') OR (anls_unit_se_cd = 'CTPV' AND rgn_cd = '43'))")
        if t.key == "grid":
            defs.append("    CHECK (mod(grid_xcrd, 50) = 25 AND mod(grid_ycrd, 50) = 25)")
        lines.append(f"CREATE TABLE {name} (\n" + ",\n".join(defs) + "\n);")
        lines.append(f"COMMENT ON TABLE {name} IS {quote(t.description)};")
        for c in t.columns:
            lines.append(f"COMMENT ON COLUMN {name}.{c.target} IS {quote(c.logical_name)};")
        for n, cols in enumerate(t.indexes, 1):
            lines.append(f"CREATE INDEX ix_{t.table_name[3:]}_{n:02d} ON {name} ({', '.join(cols)});")
        lines.append("")
    return "\n".join(lines) + "COMMIT;\n"


def canonical(v: str) -> str:
    v = re.sub(r"\s+", "", v.lower())
    return v.replace("charactervarying", "varchar").replace("character", "char")


def assert_table(cur, schema: str, t: Table):
    cur.execute("""SELECT a.attname, pg_catalog.format_type(a.atttypid,a.atttypmod), a.attnotnull
                   FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_class c ON c.oid=a.attrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname=%s AND c.relname=%s AND c.relkind='r' AND a.attnum>0
                     AND NOT a.attisdropped AND a.attgenerated='' ORDER BY a.attnum""", (schema, t.table_name))
    actual = [(a, canonical(b), c) for a, b, c in cur.fetchall()]
    expected = [(c.target, canonical(c.db_type), not c.nullable) for c in t.columns]
    if actual != expected:
        raise RuntimeError(f"{schema}.{t.table_name}: DB 컬럼·자료형·NULL 조건이 계약과 다릅니다(생성 SQL을 먼저 실행했는지 확인)")


def load(conn, prepared, schema="public", replace=False):
    from psycopg2 import sql
    if conn.autocommit:
        raise ValueError("원자적 적재에는 autocommit=False가 필요합니다")
    with conn.cursor() as cur:
        cur.execute("SHOW transaction_read_only")
        if cur.fetchone()[0] != "off":
            raise RuntimeError("읽기 전용 접속입니다. 적재 권한 계정을 사용하세요.")
        cur.execute("SELECT set_config('lock_timeout','30s',true)")
        names = sql.SQL(", ").join(sql.Identifier(schema, p.table.table_name) for p in prepared)
        cur.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(names))
        for p in prepared:
            assert_table(cur, schema, p.table)
            ident, col = sql.Identifier(schema, p.table.table_name), sql.Identifier(p.table.period_column)
            cur.execute(sql.SQL("SELECT count(*) FROM {} WHERE {} = ANY(%s)").format(ident, col), (list(p.periods),))
            existing = cur.fetchone()[0]
            if existing and not replace:
                raise RuntimeError(f"{p.table.table_name}: 같은 기간({', '.join(p.periods)}) 자료 {existing}행이 있습니다. 재적재는 --replace-periods")
            if existing:
                cur.execute(sql.SQL("DELETE FROM {} WHERE {} = ANY(%s)").format(ident, col), (list(p.periods),))
            cols = sql.SQL(", ").join(sql.Identifier(c.target) for c in p.table.columns)
            copy = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT CSV, NULL '', ENCODING 'UTF8')").format(ident, cols)
            with p.payload.open(encoding="utf-8", newline="") as f:
                cur.copy_expert(copy.as_string(cur), f)
            cur.execute(sql.SQL("SELECT count(*) FROM {} WHERE {} = ANY(%s)").format(ident, col), (list(p.periods),))
            if cur.fetchone()[0] != p.rows:
                raise RuntimeError(f"COPY 후 행 수 불일치: {p.table.table_name}")
            LOGGER.info("COPY 완료(미커밋): %s / %s행", p.table.table_name, f"{p.rows:,}")


def connection_options(args) -> dict:
    cfg = {}
    if args.db_config.is_file():
        cfg = json.loads(args.db_config.read_text(encoding="utf-8-sig")).get("postgresql", {})
    elif args.db_config != DEFAULT_DB_CONFIG:
        raise FileNotFoundError(f"DB 설정 파일 없음: {args.db_config}")
    opt = {}
    for arg, env, key, default in [("host", "PGHOST", "host", "127.0.0.1"), ("port", "PGPORT", "port", 5432),
                                   ("database", "PGDATABASE", "database", cfg.get("dbname")), ("user", "PGUSER", "user", None)]:
        opt["dbname" if arg == "database" else arg] = getattr(args, arg) or os.environ.get(env) or cfg.get(key) or default
    password = args.password or os.environ.get("PGPASSWORD")
    if password is None and opt["user"] == cfg.get("user"):
        password = cfg.get("password")
    if not opt["dbname"] or not opt["user"] or not password:
        raise ValueError("--database, --user와 PGPASSWORD(또는 설정 파일)를 지정하세요")
    if opt["user"] == "readonly_user":
        raise ValueError("readonly_user는 조회 전용입니다")
    opt.update(password=password, connect_timeout=10, application_name="eldrly_wlfar_result_loader")
    return opt


def main(argv=None):
    ap = argparse.ArgumentParser(description="고령인구 복지취약지역 분석 결과 4종 검증 및 원자적 적재")
    ap.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    ap.add_argument("--crtr-ym", default=DEFAULT_CRTR_YM, help="복지취약 결과의 기준연월(기본 202512)")
    ap.add_argument("--schema", default="public")
    ap.add_argument("--dry-run", action="store_true", help="DB 접속 없이 변환·검증만 수행")
    ap.add_argument("--replace-periods", action="store_true", help="같은 기준연월·기준연도 자료를 지우고 다시 적재")
    ap.add_argument("--write-ddl", type=Path, help="테이블 생성 SQL을 이 경로에 저장하고 종료")
    ap.add_argument("--report", type=Path, help="결과 JSON 저장 경로")
    ap.add_argument("--db-config", type=Path, default=DEFAULT_DB_CONFIG)
    for o in ["host", "database", "user", "password"]:
        ap.add_argument("--" + o)
    ap.add_argument("--port", type=int)
    args = ap.parse_args(argv)
    validate_identifier(args.schema)
    if args.write_ddl:
        args.write_ddl.write_text(render_schema_sql(args.schema), encoding="utf-8")
        LOGGER.info("생성 SQL 저장: %s", args.write_ddl)
        return {"ddl": str(args.write_ddl)}
    with prepare(args.input_dir, args.crtr_ym) as (prepared, hashes):
        result = dict(mode="dry-run" if args.dry_run else "loaded", schema=args.schema, crtr_ym=args.crtr_ym,
                      source_sha256=hashes,
                      tables=[dict(table=p.table.table_name, rows=p.rows, periods=list(p.periods)) for p in prepared],
                      original_values_recalculated=False)
        if not args.dry_run:
            import psycopg2
            opt = connection_options(args)
            target = f"{opt['host']}:{opt['port']}/{opt['dbname']} (계정 {opt['user']})"
            LOGGER.info("접속 대상: %s", target)
            try:
                conn = psycopg2.connect(**opt)
            except UnicodeDecodeError as exc:
                # 서버가 한국어(CP949) 오류 메시지를 보내면 psycopg2가 해독하지 못한다. 대개 인증 실패·DB 없음·접속 거부.
                raise RuntimeError(f"DB 접속 실패: {target}. 서버 오류 메시지를 해독하지 못했습니다(한국어 서버 메시지). "
                                   "--host/--port/--database/계정·비밀번호가 맞는지 확인하세요.") from exc
            try:
                load(conn, prepared, args.schema, args.replace_periods)
                conn.commit()
            except Exception:
                conn.rollback()
                LOGGER.exception("적재 실패: 4개 테이블 작업을 모두 롤백했습니다")
                raise
            finally:
                conn.close()
            result["database"] = opt["dbname"]
            LOGGER.info("4개 테이블 적재를 한 번에 커밋했습니다")
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        LOGGER.info("%s: 총 %s행", "검증 완료(DB 접속 없음)" if args.dry_run else "적재 완료", f"{sum(p.rows for p in prepared):,}")
        return result
