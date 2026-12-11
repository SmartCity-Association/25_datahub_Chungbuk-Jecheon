"""Redis client access helpers."""

from __future__ import annotations


def get_redis_client():
    """Return the current application Redis client at use time."""
    from app import database

    return database.redis_client
