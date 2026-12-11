"""Lazy, dedicated SQLAlchemy engines for NL2SQL reads.

The normal rag-worker engine persists chat messages and therefore has write
privileges. Generated SQL must never use that connection. This module creates
a separate pool only from ``NL2SQL_DATABASE_URL`` and deliberately has no
fallback to the application's primary credentials.

Datasets registered as ``data_source_type='datamart'`` live in an external
PostgreSQL datamart, so they get their own pool built from ``DATAMART_*``.
That account may be allowed to write; every session it opens is read-only.
"""

from __future__ import annotations

import threading

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL, make_url

from app.nl2sql.errors import Nl2SqlConfigurationError

_engine: Engine | None = None
_engine_url: str | None = None
_datamart_engine: Engine | None = None
_datamart_key: tuple | None = None
_lock = threading.Lock()

SOURCE_NL2SQL = "nl2sql"
SOURCE_DATAMART = "datamart"


def _with_explicit_driver(database_url: str) -> str:
    """Pin a bare ``postgresql://`` URL to psycopg2.

    SQLAlchemy 2.1 defaults that scheme to psycopg v3, which this worker does
    not install. Env files may still carry the bare scheme.
    """
    url = make_url(database_url)
    if url.drivername == "postgresql":
        url = url.set(drivername="postgresql+psycopg2")
    return url.render_as_string(hide_password=False)


def get_nl2sql_engine() -> Engine:
    """Return the process-wide read-only engine, creating it on first use."""
    global _engine, _engine_url

    from app.config import settings

    database_url = settings.nl2sql_database_url.strip()
    if not database_url:
        raise Nl2SqlConfigurationError("NL2SQL_DATABASE_URL is not configured")

    if _engine is not None and _engine_url == database_url:
        return _engine

    with _lock:
        if _engine is not None and _engine_url == database_url:
            return _engine
        if _engine is not None:
            _engine.dispose()
        try:
            _engine = create_engine(
                _with_explicit_driver(database_url),
                echo=settings.debug,
                pool_pre_ping=True,
                pool_size=2,
                max_overflow=0,
                pool_recycle=1800,
            )
        except Exception as exc:
            _engine = None
            _engine_url = None
            raise Nl2SqlConfigurationError("NL2SQL read-only engine initialization failed") from exc
        _engine_url = database_url
        return _engine


def get_datamart_engine() -> Engine:
    """Return the process-wide read-only engine for the external datamart."""
    global _datamart_engine, _datamart_key

    from app.config import settings

    if not settings.datamart_configured:
        raise Nl2SqlConfigurationError("DATAMART connection is not configured")
    key = (
        settings.datamart_host,
        settings.datamart_port,
        settings.datamart_user,
        settings.datamart_password,
        settings.datamart_database,
        settings.datamart_sslmode,
        settings.datamart_connect_timeout_sec,
    )
    if _datamart_engine is not None and _datamart_key == key:
        return _datamart_engine

    with _lock:
        if _datamart_engine is not None and _datamart_key == key:
            return _datamart_engine
        if _datamart_engine is not None:
            _datamart_engine.dispose()
        try:
            _datamart_engine = create_engine(
                URL.create(
                    "postgresql+psycopg2",
                    username=settings.datamart_user,
                    password=settings.datamart_password,
                    host=settings.datamart_host,
                    port=settings.datamart_port,
                    database=settings.datamart_database,
                    query={"sslmode": settings.datamart_sslmode},
                ),
                echo=settings.debug,
                pool_pre_ping=True,
                pool_size=2,
                max_overflow=0,
                pool_recycle=1800,
                connect_args={
                    "connect_timeout": settings.datamart_connect_timeout_sec,
                    # The datamart account may hold write privileges; this pool never uses them.
                    "options": "-c default_transaction_read_only=on",
                    "application_name": "rag-worker-datamart",
                },
            )
        except Exception as exc:
            _datamart_engine = None
            _datamart_key = None
            raise Nl2SqlConfigurationError("DATAMART read-only engine initialization failed") from exc
        _datamart_key = key
        return _datamart_engine


def close_nl2sql_engine() -> None:
    """Dispose the dedicated pools (test and graceful-shutdown hook)."""
    global _engine, _engine_url, _datamart_engine, _datamart_key

    with _lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _engine_url = None
        if _datamart_engine is not None:
            _datamart_engine.dispose()
        _datamart_engine = None
        _datamart_key = None
