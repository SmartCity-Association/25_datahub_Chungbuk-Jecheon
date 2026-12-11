"""Synchronous Postgres engine for rag-worker (Plan 019 B-4).

Celery tasks run as plain blocking functions, so the worker uses
SQLAlchemy's *sync* engine + ``psycopg2`` driver — exactly matching
the dependency manifest in ``pyproject.toml``. The async engine
chat-api uses (asyncpg) would force every task into ``asyncio.run``
and lose connection-pool sharing across tasks in the same worker
process.

Pool sizing: workers are configured at ``celery_concurrency=2`` so
the default pool_size of 5 (with overflow=10) leaves comfortable
headroom for the rag.cleanup_session task and any future blocking
DB call. The pool is created once at module import (Celery runs the
worker process for the lifetime of the deploy) and disposed in
``close_engine`` for tests / graceful shutdown.

The module deliberately exposes a thin ``session_scope`` helper
rather than a FastAPI-style dependency: tasks are not request-scoped,
so each one opens its own ``Session``, commits or rolls back, and
returns it to the pool on exit. This keeps the persistence call
sites in :mod:`app.tasks.query` short and explicit.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    # ``celery_concurrency=2`` per the docker-compose deploy; pool 5
    # + overflow 10 = 15 max concurrent DB connections per worker
    # process which is well under the postgres ``max_connections=300``
    # budget set in compose. Bumping pool_size requires re-checking
    # that ceiling.
    pool_size=5,
    max_overflow=10,
    pool_recycle=1800,
)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)


@contextlib.contextmanager
def session_scope() -> Iterator[Session]:
    """Yield a ``Session`` and commit/rollback around the block.

    Usage::

        with session_scope() as s:
            s.execute(...)

    On exception the session is rolled back; on clean exit it is
    committed. Either way the session is closed and its connection
    returned to the pool. Tasks that need fine-grained control
    (e.g. multiple commits) should bypass this helper and use
    ``SessionLocal()`` directly.
    """
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def close_engine() -> None:
    """Dispose the connection pool — used by tests for clean teardown."""
    engine.dispose()
