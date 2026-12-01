import json
from unittest.mock import AsyncMock

import pytest

from app.application.services.user_service import UserService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import NotFoundUserError


@pytest.fixture
def user() -> UserEntity:
    return UserEntity(
        user_id=10,
        email="any@example.com",
        unique_username="any username",
        nickname="any nickname",
        subscriptions=["any"],
    )


@pytest.fixture
def cache_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def user_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(user_repository: AsyncMock, cache_repository: AsyncMock) -> UserService:
    return UserService(user_repository, cache_repository)


def cache_data(user: UserEntity) -> dict:
    return {
        "user_id": user.user_id,
        "email": user.email,
        "unique_username": user.unique_username,
        "nickname": user.nickname,
        "subscriptions": json.dumps(list(user.subscriptions)),
    }


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["subscribe", "unsubscribe"])
async def test_subscription_change_refreshes_cache(
    service: UserService,
    user_repository: AsyncMock,
    cache_repository: AsyncMock,
    user: UserEntity,
    method: str,
):
    getattr(user_repository, method).return_value = user

    result = await getattr(service, method)(1, "author")

    assert result == user
    cache_repository.delete_cache.assert_awaited_once_with(
        "user", user.user_id, user.unique_username
    )
    cache_repository.set_cache.assert_awaited_once_with(
        record_selection="user",
        unique_record_identifier=user.user_id,
        record_details=cache_data(user),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["subscribe", "unsubscribe"])
async def test_subscription_without_change_leaves_cache_alone(
    service: UserService,
    user_repository: AsyncMock,
    cache_repository: AsyncMock,
    method: str,
):
    getattr(user_repository, method).return_value = None

    assert await getattr(service, method)(1, "author") is None

    cache_repository.delete_cache.assert_not_awaited()
    cache_repository.set_cache.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_profile_soft_deletes_database_and_invalidates_cache(
    service: UserService,
    user: UserEntity,
    cache_repository: AsyncMock,
    user_repository: AsyncMock,
):
    await service.delete_profile(user)

    user_repository.delete_profile.assert_awaited_once_with(user.user_id)
    cache_repository.delete_cache.assert_awaited_once_with(
        "user", user.user_id, user.unique_username
    )


@pytest.mark.asyncio
async def test_invalidate_user_does_not_delete_database_record(
    service: UserService,
    user: UserEntity,
    cache_repository: AsyncMock,
    user_repository: AsyncMock,
):
    await service.invalidate_user(user)

    user_repository.delete_profile.assert_not_awaited()
    cache_repository.delete_cache.assert_awaited_once_with(
        "user", user.user_id, user.unique_username
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["id", "username"])
async def test_get_user_from_cache_skips_database(
    service: UserService,
    user: UserEntity,
    cache_repository: AsyncMock,
    user_repository: AsyncMock,
    by: str,
):
    key = user.user_id if by == "id" else user.unique_username
    cache_repository.get_cached_user.return_value = user

    assert await service.get_user(key) == user

    cache_repository.get_cached_user.assert_awaited_once_with(key)
    user_repository.get_by_id.assert_not_awaited()
    user_repository.get_by_username.assert_not_awaited()
    cache_repository.set_cache.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_user_by_id_reads_database_and_caches_by_id(
    service: UserService,
    user: UserEntity,
    cache_repository: AsyncMock,
    user_repository: AsyncMock,
):
    cache_repository.get_cached_user.return_value = None
    user_repository.get_by_id.return_value = user

    assert await service.get_user(user.user_id) == user

    user_repository.get_by_id.assert_awaited_once_with(user.user_id)
    cache_repository.set_cache.assert_awaited_once_with(
        record_selection="user",
        unique_record_identifier=user.user_id,
        record_details=cache_data(user),
    )


@pytest.mark.asyncio
async def test_get_user_by_username_reads_database_and_caches_by_username(
    service: UserService,
    user: UserEntity,
    cache_repository: AsyncMock,
    user_repository: AsyncMock,
):
    cache_repository.get_cached_user.return_value = None
    user_repository.get_by_username.return_value = user

    assert await service.get_user(user.unique_username) == user

    user_repository.get_by_username.assert_awaited_once_with(user.unique_username)
    cache_repository.set_cache.assert_awaited_once_with(
        record_selection="user",
        unique_record_identifier=user.unique_username,
        record_details=cache_data(user),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("by", ["id", "username"])
async def test_get_user_raises_when_user_not_found(
    service: UserService,
    user: UserEntity,
    cache_repository: AsyncMock,
    user_repository: AsyncMock,
    by: str,
):
    key = user.user_id if by == "id" else user.unique_username
    cache_repository.get_cached_user.return_value = None
    user_repository.get_by_id.return_value = None
    user_repository.get_by_username.return_value = None

    with pytest.raises(NotFoundUserError):
        await service.get_user(key)

    cache_repository.set_cache.assert_not_awaited()
