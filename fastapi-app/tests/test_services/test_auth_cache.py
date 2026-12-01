from unittest.mock import AsyncMock

import pytest

from app.application.services.cache_service import (
    CachedAuthService,
    create_hash_for_ticket,
)


@pytest.fixture
def cache_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(cache_repository: AsyncMock) -> CachedAuthService:
    return CachedAuthService(cache_repository)


def test_ticket_key_is_stable_and_hides_code_and_email():
    key = create_hash_for_ticket("123456", "reader@example.com")

    assert key == create_hash_for_ticket("123456", "reader@example.com")
    assert key.startswith("ticket:")
    assert "123456" not in key
    assert "reader" not in key


def test_ticket_key_ignores_email_case_and_spaces():
    assert create_hash_for_ticket("123456", " Reader@Example.com ") == (
        create_hash_for_ticket("123456", "reader@example.com")
    )


@pytest.mark.parametrize(
    ("code", "email"),
    [("654321", "reader@example.com"), ("123456", "other@example.com")],
)
def test_ticket_key_depends_on_code_and_email(code: str, email: str):
    assert create_hash_for_ticket(code, email) != create_hash_for_ticket(
        "123456", "reader@example.com"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("stored", [True, False, None])
async def test_ticket_with_email_and_code_stores_hashed_key(
    service: CachedAuthService, cache_repository: AsyncMock, stored
):
    cache_repository.create_ticket_for_check_code.return_value = stored

    result = await service.ticket_with_email_and_code("123456", "reader@example.com")

    assert result is bool(stored)
    cache_repository.create_ticket_for_check_code.assert_awaited_once_with(
        create_hash_for_ticket("123456", "reader@example.com")
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("counter", "accepted"),
    [(1, True), (2, False), (5, False), (None, False)],
)
async def test_check_ticket_accepts_only_the_first_use(
    service: CachedAuthService,
    cache_repository: AsyncMock,
    counter,
    accepted: bool,
):
    cache_repository.check_ticket_for_check_code.return_value = counter

    assert await service.check_ticket("ticket:abc") is accepted


@pytest.mark.asyncio
async def test_check_code_looks_up_the_hashed_key(
    service: CachedAuthService, cache_repository: AsyncMock
):
    cache_repository.check_ticket_for_check_code.return_value = 1

    assert await service.check_code("123456", "Reader@example.com") is True

    cache_repository.check_ticket_for_check_code.assert_awaited_once_with(
        create_hash_for_ticket("123456", "reader@example.com")
    )
