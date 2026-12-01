from collections.abc import AsyncGenerator

from fastapi import Depends
from redis.asyncio import Redis

from app.application.services.cache_service import CachedAuthService
from app.infrastructure.database.repositories.cache_repository import CachedRepository

redis_pool = None


async def get_redis() -> AsyncGenerator[Redis, None]:
    if redis_pool is None:
        raise RuntimeError("Redis pool not initialized")
    r = Redis(connection_pool=redis_pool)
    try:
        yield r
    finally:
        await r.aclose()


async def get_cache_repository(connect: Redis = Depends(get_redis)) -> CachedRepository:
    return CachedRepository(connect)


async def get_cached_auth_service(
    cache: CachedRepository = Depends(get_cache_repository),
) -> CachedAuthService:
    return CachedAuthService(cache=cache)
