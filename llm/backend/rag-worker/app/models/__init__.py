"""Minimal SQLAlchemy models for rag-worker (Plan 019 B-4).

Plan 019 moves assistant-message persistence from chat-api into the
worker. Two tables are touched:

  * ``chat_messages`` — INSERTed (idempotent on ``run_id``) when a
    streaming run terminates (success OR final-attempt failure).
  * ``chat_sessions`` — UPDATE ``updated_at`` so the conversations
    list re-orders without waiting for chat-api to bump it.

Rather than import chat-api's ORM (which would create a hard package
dependency between two services that ship in separate Docker images)
we re-declare the *minimum* subset of columns the worker actually
writes against. Other columns (``message_count`` column_property,
``relationship`` graph, etc.) live only in chat-api and are
intentionally omitted here.

Schema drift safety:

  * Alembic migrations are owned by chat-api and run from its
    container's entrypoint. The worker's models therefore lag the
    DB by zero or one revision (deploy ordering) which is fine for
    additive migrations like Plan 019's.
  * A CI test (``tests/test_schema_drift.py``) parses both ``Base``
    metadatas and asserts the worker model is a column-subset of
    chat-api's, failing the build if they diverge.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


from app.models.chat_message import ChatMessage  # noqa: E402
from app.models.chat_session import ChatSession  # noqa: E402

__all__ = ["Base", "ChatMessage", "ChatSession"]
