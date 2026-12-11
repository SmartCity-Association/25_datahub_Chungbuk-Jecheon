"""Retired business attributes, retained only for sanitization and migration."""

BUSINESS_FIELDS = (
    "department",
    "business_name",
    "year",
    "region",
    "document_type",
    "published_date",
    "effective_date",
    "business_domain",
    "version",
)
PARSER_BUSINESS_KEYS = tuple(f"{prefix}{field}" for prefix in ("", "admin_", "ingest_") for field in BUSINESS_FIELDS)


def clean_parser_metadata(value: dict) -> dict:
    return {key: item for key, item in value.items() if key not in PARSER_BUSINESS_KEYS}
