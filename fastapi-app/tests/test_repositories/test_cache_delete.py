import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.infrastructure.database.repositories.cache_repository import CachedRepository


class FakeConnection:
    """Хранилище в памяти: достаточно для проверки удаления, без живого Redis."""

    def __init__(self, keys: set[str]):
        self.keys = set(keys)
        self.delete_calls: list[tuple[str, ...]] = []

    async def delete(self, *keys: str) -> int:
        self.delete_calls.append(keys)
        removed = self.keys & set(keys)
        self.keys -= removed
        return len(removed)


@pytest.mark.asyncio
async def test_delete_cache_removes_several_keys_in_one_request():
    connection = FakeConnection({"user:10", "user:daryvar", "user:other"})
    repository = CachedRepository(connection)

    await repository.delete_cache("user", 10, "daryvar")

    assert connection.keys == {"user:other"}
    assert connection.delete_calls == [("user:10", "user:daryvar")]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("selection", "identifier", "key"),
    [("article", 7, "article:7"), ("comments", 7, "comments:7")],
)
async def test_delete_cache_removes_a_single_key(selection, identifier, key):
    connection = FakeConnection({key, "article:8"})
    repository = CachedRepository(connection)

    await repository.delete_cache(selection, identifier)

    assert connection.keys == {"article:8"}


@pytest.mark.asyncio
async def test_delete_cache_without_identifiers_does_not_call_redis():
    connection = FakeConnection({"user:10"})
    repository = CachedRepository(connection)

    await repository.delete_cache("user")

    assert connection.delete_calls == []
    assert connection.keys == {"user:10"}


@pytest.mark.asyncio
async def test_delete_cache_ignores_missing_keys():
    connection = FakeConnection(set())
    repository = CachedRepository(connection)

    await repository.delete_cache("article", 404)

    assert connection.delete_calls == [("article:404",)]


@pytest.mark.asyncio
async def test_delete_cache_survives_redis_outage():
    class DownConnection:
        async def delete(self, *keys):
            raise RedisConnectionError("redis is down")

    repository = CachedRepository(DownConnection())

    assert await repository.delete_cache("user", 10, "daryvar") is None
