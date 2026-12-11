"""CSV-backed NL2SQL catalog, validation, and execution services."""

from app.nl2sql.catalog import list_dataset_candidates, list_dataset_intent_hints
from app.nl2sql.database import close_nl2sql_engine, get_nl2sql_engine
from app.nl2sql.errors import (
    Nl2SqlCatalogError,
    Nl2SqlConfigurationError,
    Nl2SqlExecutionError,
    Nl2SqlTimeoutError,
    Nl2SqlValidationError,
)
from app.nl2sql.executor import execute_validated_sql
from app.nl2sql.validator import validate_sql

__all__ = [
    "Nl2SqlCatalogError",
    "Nl2SqlConfigurationError",
    "Nl2SqlExecutionError",
    "Nl2SqlTimeoutError",
    "Nl2SqlValidationError",
    "close_nl2sql_engine",
    "execute_validated_sql",
    "get_nl2sql_engine",
    "list_dataset_candidates",
    "list_dataset_intent_hints",
    "validate_sql",
]
