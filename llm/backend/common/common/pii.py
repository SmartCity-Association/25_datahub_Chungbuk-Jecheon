"""Shared rule/regex-based PII masking for chat persistence and telemetry.

These rules identify specific formatted personal information. Request,
storage, log, and telemetry boundaries use ``common.privacy`` to apply
them recursively. Detection is limited to these patterns, not arbitrary
names or postal addresses. Only the matched span is masked (e.g.
``010-****-****``); the surrounding answer text is left untouched.

The pattern set targets Korean PII commonly leaked by RAG answers over
public-sector documents:

* 주민등록번호 / 외국인등록번호 (RRN)
* 휴대폰 / 일반 전화번호
* 이메일 주소
* 신용카드 번호
* 구분자가 있는 계좌번호
* 사업자등록번호
* 여권번호
* 운전면허번호
* IP 주소 (IPv4)

The regexes are intentionally conservative: precise, anchored formats
first so we minimise false positives on ordinary numbers (dates,
amounts, statute clause numbers) that pervade administrative text.

RRN (주민등록번호) matching checks a plausible YYMMDD date and gender
code. Both separated and consecutive digits are masked, including
mistyped check digits; a checksum failure must not preserve an input.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple


class PiiFinding(NamedTuple):
    """One masked occurrence: its category and the original matched text."""

    category: str
    original: str


@dataclass(frozen=True)
class _Rule:
    category: str
    pattern: re.Pattern[str]
    # Returning None means "not actually PII" -> leave the original text
    # untouched and do not record a finding.
    mask: Callable[[re.Match[str]], str | None]


def _full_mask(_match: re.Match[str]) -> str:
    return "****"


_DAYS_IN_MONTH = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _is_valid_rrn_date(yymmdd: str) -> bool:
    """Whether the first 6 digits form a plausible YYMMDD date.

    We don't know the century, so we can't check real leap years exactly;
    allowing Feb 29 unconditionally is the conservative (permissive)
    choice here so we don't reject genuine RRNs on leap-year edge cases.
    """
    mm = int(yymmdd[2:4])
    dd = int(yymmdd[4:6])
    if not (1 <= mm <= 12):
        return False
    if not (1 <= dd <= _DAYS_IN_MONTH[mm - 1]):
        return False
    return True


def _rrn_mask(match: re.Match[str]) -> str | None:
    front = match.group(1)  # YYMMDD
    if not _is_valid_rrn_date(front):
        return None
    return f"{front}-*******"


def _phone_mask(match: re.Match[str]) -> str:
    # 휴대폰/전화: 국번 + 마지막 4자리 형태 유지, 중간만 마스킹.
    head = match.group(1)
    return f"{head}-****-****"


def _email_mask(match: re.Match[str]) -> str:
    local = match.group(1)
    domain = match.group(2)
    keep = local[:2] if len(local) > 2 else local[:1]
    return f"{keep}{'*' * max(len(local) - len(keep), 1)}@{domain}"


def _card_mask(match: re.Match[str]) -> str:
    # 신용카드: 마지막 4자리만 노출.
    digits = re.sub(r"\D", "", match.group(0))
    return f"****-****-****-{digits[-4:]}"


_RULES: tuple[_Rule, ...] = (
    # 주민등록번호 / 외국인등록번호: YYMMDD[-\s]?[1-8]XXXXXX.
    # Keep the date check to avoid masking arbitrary 13-digit codes.
    _Rule(
        "rrn",
        re.compile(r"(?<!\d)(\d{6})[-\s]?([1-8]\d{6})(?!\d)"),
        _rrn_mask,
    ),
    # 신용카드: 4-4-4-4 (구분자 -, 공백 허용).
    _Rule(
        "credit_card",
        re.compile(r"(?<!\d)(?:\d{4}[-\s]){3}\d{4}(?!\d)"),
        _card_mask,
    ),
    # 사업자등록번호: 3-2-5.
    _Rule(
        "business_reg",
        re.compile(r"(?<!\d)\d{3}-\d{2}-\d{5}(?!\d)"),
        _full_mask,
    ),
    # 휴대폰/전화: 02 또는 0NN 지역/통신번호 + 3~4 + 4.
    _Rule(
        "phone",
        re.compile(r"(?<!\d)(0\d{1,2})[-\s]?\d{3,4}[-\s]?\d{4}(?!\d)"),
        _phone_mask,
    ),
    # 이메일.
    _Rule(
        "email",
        re.compile(
            r"([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})"
        ),
        _email_mask,
    ),
    # 여권번호: 영문 1~2 + 숫자 7~8.
    _Rule(
        "passport",
        re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,2}\d{7,8}(?![A-Za-z0-9])"),
        _full_mask,
    ),
    # 운전면허번호: 2자리-2자리-6자리-2자리.
    _Rule(
        "driver_license",
        re.compile(r"(?<!\d)\d{2}-\d{2}-\d{6}-\d{2}(?!\d)"),
        _full_mask,
    ),
    # Explicit bank-account layouts, not generic amounts or digit runs.
    _Rule(
        "account",
        re.compile(r"(?<!\d)(?:\d{3}-\d{3}-\d{6}|\d{6}-\d{2}-\d{6}|\d{3}-\d{2}-\d{6})(?!\d)"),
        _full_mask,
    ),
    # IPv4.
    _Rule(
        "ipv4",
        re.compile(
            r"(?<!\d)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}"
            r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\d)"
        ),
        _full_mask,
    ),
)


def mask_pii(text: str) -> tuple[str, list[PiiFinding]]:
    """Mask PII spans in ``text``.

    Returns ``(masked_text, findings)``. ``findings`` lists every masked
    occurrence (category + original span) for telemetry/auditing; it is
    empty when nothing matched. Rules are applied in declaration order so
    the more specific formats (RRN, card) consume their digits before the
    looser phone/account rules can.

    A rule's ``mask`` callback may return ``None`` to signal that a regex
    match was structurally invalid (e.g. an RRN-shaped number with an
    impossible date) — in that case the original text
    is left untouched and no finding is recorded.
    """
    if not text:
        return text, []

    findings: list[PiiFinding] = []
    masked = text
    for rule in _RULES:
        def _repl(match: re.Match[str], _rule: _Rule = rule) -> str:
            result = _rule.mask(match)
            if result is None:
                return match.group(0)
            findings.append(PiiFinding(_rule.category, match.group(0)))
            return result

        masked = rule.pattern.sub(_repl, masked)

    return masked, findings


__all__ = ["PiiFinding", "mask_pii"]
