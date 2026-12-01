import pytest
from redis import WatchError

from app.infrastructure.database.repositories.cache_repository import CachedRepository


class FakePipeline:
    def __init__(self, store: dict, watch_errors: int):
        self.store = store
        self.watch_errors = watch_errors
        self.queued: list[str] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def watch(self, key: str) -> None:
        pass

    async def exists(self, key: str) -> int:
        return 1 if key in self.store else 0

    def multi(self) -> None:
        pass

    def incr(self, key: str) -> None:
        self.queued.append(key)

    async def execute(self) -> list[int]:
        if self.watch_errors:
            self.watch_errors -= 1
            raise WatchError("key changed")
        results = []
        for key in self.queued:
            self.store[key] += 1
            results.append(self.store[key])
        return results


class FakeConnection:
    def __init__(self, watch_errors: int = 0):
        self.store: dict[str, int] = {}
        self.watch_errors = watch_errors
        self.set_calls: list[dict] = []

    async def set(self, key, value, nx=False, ex=None):
        self.set_calls.append({"key": key, "nx": nx, "ex": ex})
        if nx and key in self.store:
            return None
        self.store[key] = value
        return True

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self.store, self._take_watch_error())

    def _take_watch_error(self) -> int:
        taken, self.watch_errors = self.watch_errors, 0
        return taken


@pytest.mark.asyncio
async def test_create_ticket_is_set_once_and_expires_in_ten_minutes():
    connection = FakeConnection()
    repository = CachedRepository(connection)

    assert await repository.create_ticket_for_check_code("ticket:a") is True
    assert await repository.create_ticket_for_check_code("ticket:a") is False

    assert connection.set_calls[0] == {"key": "ticket:a", "nx": True, "ex": 600}


@pytest.mark.asyncio
async def test_check_ticket_counts_uses():
    connection = FakeConnection()
    repository = CachedRepository(connection)
    await repository.create_ticket_for_check_code("ticket:a")

    assert await repository.check_ticket_for_check_code("ticket:a") == 1
    assert await repository.check_ticket_for_check_code("ticket:a") == 2


@pytest.mark.asyncio
async def test_check_ticket_of_unknown_code_does_not_create_it():
    connection = FakeConnection()
    repository = CachedRepository(connection)

    assert await repository.check_ticket_for_check_code("ticket:missing") is None
    assert "ticket:missing" not in connection.store


@pytest.mark.asyncio
async def test_check_ticket_retries_when_key_changes_during_transaction():
    connection = FakeConnection(watch_errors=1)
    repository = CachedRepository(connection)
    await repository.create_ticket_for_check_code("ticket:a")

    assert await repository.check_ticket_for_check_code("ticket:a") == 1
