"""Expected, fail-closed NL2SQL service errors."""


class Nl2SqlError(Exception):
    """Base class for expected NL2SQL failures."""


class Nl2SqlConfigurationError(Nl2SqlError):
    """Raised when the dedicated read-only database is not configured."""


class Nl2SqlCatalogError(Nl2SqlError):
    """Raised when the accessible dataset catalog cannot be read."""


class Nl2SqlValidationError(Nl2SqlError):
    """Raised when generated SQL violates the SELECT-only policy."""


class Nl2SqlExecutionError(Nl2SqlError):
    """Raised when validated SQL cannot be executed."""


class Nl2SqlTimeoutError(Nl2SqlExecutionError):
    """Raised when PostgreSQL cancels a query at the statement timeout."""
