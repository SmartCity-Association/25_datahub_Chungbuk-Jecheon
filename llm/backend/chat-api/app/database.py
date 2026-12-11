from collections.abc import AsyncGenerator

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_recycle=settings.db_pool_recycle,
    pool_pre_ping=True,
)

async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

redis_pool = aioredis.ConnectionPool.from_url(
    settings.redis_url,
    max_connections=settings.redis_max_connections,
    decode_responses=True,
    # XREAD BLOCK must return before the Redis socket read deadline.
    # redis-py 8 defaults to 5s, shorter than our 14s SSE blocking read.
    socket_timeout=max(5.0, settings.stream_block_ms / 1000 + 5.0),
    socket_connect_timeout=5.0,
)
redis_client = aioredis.Redis(connection_pool=redis_pool)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_redis() -> aioredis.Redis:
    return redis_client


async def close_connections() -> None:
    await engine.dispose()
    await redis_pool.aclose()
