"""PII redaction at request, storage, log, and telemetry boundaries.

This is deliberately independent of the optional output-guard flag. It
removes recognised PII before persistence, including nested JSON fields.
It does not detect arbitrary names, addresses, or unstructured secrets.
"""

from __future__ import annotations

import re
from typing import Any, TypeVar

from pydantic import BaseModel, model_validator

from common.pii import mask_pii

T = TypeVar("T")

# Do not mistake UUID/trace-id/Git SHA-1 digit runs for phone numbers.
# Langfuse automatically uses the CI commit SHA as its release attribute.
# Match complete identifiers even inside logs and JSON observation payloads.
_IDENTIFIER = re.compile(
    r"(?<![A-Za-z0-9])"
    r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    r"|[0-9a-fA-F]{40}|[0-9a-fA-F]{32}|[0-9a-fA-F]{16})"
    r"(?![A-Za-z0-9])"
)
_PII_FIELDS = frozenset({
    "email", "emailaddress", "phone", "phonenumber", "mobile", "mobilenumber", "tel", "telephone",
    "rrn", "ssn", "residentnumber", "residentregistrationnumber", "passportnumber",
    "creditcardnumber", "cardnumber", "accountnumber", "bankaccountnumber",
    "personalname", "residentname", "homeaddress", "postaladdress", "dateofbirth", "birthdate",
    "이메일", "전화번호", "휴대폰", "휴대전화", "연락처", "주민번호", "주민등록번호",
    "외국인등록번호", "여권번호", "카드번호", "계좌번호", "성명", "생년월일", "집주소",
})


def _redact_field(key: Any, value: Any) -> Any:
    # SQL/JSON can encode identifiers as numbers (losing a phone's initial
    # zero). Only explicit PII fields get this fallback; statistics retain
    # their numeric types and values.
    name = re.sub(r"[ _-]", "", key).lower() if isinstance(key, str) else ""
    if name in _PII_FIELDS and isinstance(value, (str, int, float)) and not isinstance(value, bool):
        text = str(value)
        if not text:
            return value
        masked = redact_text(text)
        return masked if masked != text or "*" in text else "****"
    return redact_pii(value)


def redact_text(text: str) -> str:
    """Mask recognised PII while preserving complete correlation IDs."""
    parts = _IDENTIFIER.split(text)
    return "".join(part if index % 2 else mask_pii(part)[0] for index, part in enumerate(parts))


def redact_pii(value: T) -> T:
    """Return a redacted copy, retaining scalar and model types.

    Never mutate a caller's graph state, ORM JSON value, or trace payload.
    Numbers stay intact except explicitly named PII fields. UUIDs, dates,
    and live provider objects stay intact.
    """
    if isinstance(value, str):
        masked = redact_text(value)
        return value if masked == value else masked  # type: ignore[return-value]
    if isinstance(value, BaseException):
        return redact_exception(value)  # type: ignore[return-value]
    if isinstance(value, BaseModel):
        return value.model_copy(update={
            name: _redact_field(name, item)
            for name, item in {
                **{name: getattr(value, name) for name in type(value).model_fields},
                **(value.model_extra or {}),
            }.items()
        })  # type: ignore[return-value]
    if isinstance(value, dict):
        return {
            redact_text(key) if isinstance(key, str) else key: _redact_field(key, item)
            for key, item in value.items()
        }  # type: ignore[return-value]
    if isinstance(value, list):
        return [redact_pii(item) for item in value]  # type: ignore[return-value]
    if isinstance(value, tuple):
        return tuple(redact_pii(item) for item in value)  # type: ignore[return-value]
    return value


def redact_exception(exc: BaseException) -> BaseException:
    """Do not persist a provider's raw message in Celery failure results."""
    message = str(exc)
    redacted = redact_text(message)
    notes = getattr(exc, "__notes__", [])
    if redacted == message and redact_pii(exc.args) == exc.args and redact_pii(notes) == notes:
        return exc
    safe = RuntimeError(redacted)
    for note in notes:
        safe.add_note(redact_text(note))
    return safe


def mask_langfuse_data(data: Any, **_: Any) -> Any:
    """Langfuse SDK mask callback, including automatic LangChain spans."""
    return redact_pii(data)


class PrivateRequest(BaseModel):
    """Redact validated request data before any route can persist it."""

    @model_validator(mode="before")
    @classmethod
    def _redact_request(cls, value: Any) -> Any:
        return redact_pii(value)
