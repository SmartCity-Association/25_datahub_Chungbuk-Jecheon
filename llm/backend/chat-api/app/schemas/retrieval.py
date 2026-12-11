"""Validation for retired document business metadata in retrieval requests."""

from common.errors import AppError
from fastapi import status

RETIRED_DOCUMENT_METADATA_FIELDS = frozenset({
    "department", "business_name", "year", "region", "document_type",
    "published_date", "effective_date", "business_domain", "version",
})


def reject_retired_metadata_field(field: object) -> None:
    if not isinstance(field, str):
        return
    parts = field.replace("[]", "").split(".")
    retired = parts[0] in RETIRED_DOCUMENT_METADATA_FIELDS
    if parts[0] == "parser_metadata" and len(parts) > 1:
        retired = any(
            parts[1] == f"{prefix}{name}"
            for prefix in ("", "admin_", "ingest_")
            for name in RETIRED_DOCUMENT_METADATA_FIELDS
        )
    if retired:
        raise AppError(
            f"Unsupported document metadata field: {field}",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )


def validate_raw_metadata_filters(value: object, *, _prefix: str = "") -> None:
    """Reject removed conditions instead of silently widening the query."""
    if isinstance(value, dict):
        key = value.get("key")
        reject_retired_metadata_field(f"{_prefix}.{key}" if _prefix and key else key)
        for name, child in value.items():
            if name == "nested" and isinstance(child, dict) and isinstance(child.get("key"), str):
                nested_key = f"{_prefix}.{child['key']}" if _prefix else child["key"]
                reject_retired_metadata_field(nested_key)
                validate_raw_metadata_filters(child.get("filter"), _prefix=nested_key)
            else:
                validate_raw_metadata_filters(child, _prefix=_prefix)
    elif isinstance(value, list):
        for child in value:
            validate_raw_metadata_filters(child, _prefix=_prefix)


def validate_retrieval_business_metadata(options: dict | None) -> None:
    if not options:
        return
    reject_retired_metadata_field(options.get("sort_by"))
    metadata_filters = options.get("metadata_filters")
    if isinstance(metadata_filters, dict):
        for field in metadata_filters:
            reject_retired_metadata_field(field)
