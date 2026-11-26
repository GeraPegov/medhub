from unittest.mock import AsyncMock, Mock

import pytest

from app.application.dto.article_auth_dto import UserDTO
from app.application.services.register_user import UserRegistrationService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import UserAlreadyExistsError, UsernameAlreadyExistsError
from app.domain.interfaces.user_repository import IUserRepository


@pytest.fixture
def user_repository() -> AsyncMock:
    repository = AsyncMock(spec=IUserRepository)
    repository.get_by_email.return_value = None
    repository.get_deleted_by_email.return_value = None
    repository.get_by_username.return_value = None
    return repository


@pytest.fixture
def auth_service() -> Mock:
    service = Mock()
    service.hash_password.return_value = "new-hash"
    service.verify_password.return_value = False
    return service


@pytest.fixture
def service(user_repository: AsyncMock, auth_service: Mock) -> UserRegistrationService:
    return UserRegistrationService(user_repository, auth_service)


@pytest.fixture
def dto() -> UserDTO:
    return UserDTO(
        email="reader@example.com",
        password="Str0ngPassw0rd",
        username="reader",
        nickname="Reader",
    )


@pytest.fixture
def existing_user() -> UserEntity:
    return UserEntity(
        user_id=5,
        email="reader@example.com",
        unique_username="old_reader",
        nickname="Old",
        subscriptions=[],
        password_hash="old-hash",
    )


@pytest.mark.asyncio
async def test_registers_new_user(
    service: UserRegistrationService, user_repository: AsyncMock, dto: UserDTO
):
    await service.execute(dto)

    user_repository.create.assert_awaited_once_with(
        {
            "unique_username": "reader",
            "password_hash": "new-hash",
            "email": "reader@example.com",
            "nickname": "Reader",
        }
    )
    user_repository.restore_deleted_by_email.assert_not_awaited()


@pytest.mark.asyncio
async def test_rejects_email_of_active_user(
    service: UserRegistrationService,
    user_repository: AsyncMock,
    existing_user: UserEntity,
    dto: UserDTO,
):
    user_repository.get_by_email.return_value = existing_user

    with pytest.raises(UserAlreadyExistsError):
        await service.execute(dto)

    user_repository.restore_deleted_by_email.assert_not_awaited()
    user_repository.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_restores_deleted_account_only_with_original_password(
    service: UserRegistrationService,
    user_repository: AsyncMock,
    auth_service: Mock,
    existing_user: UserEntity,
    dto: UserDTO,
):
    user_repository.get_deleted_by_email.return_value = existing_user
    auth_service.verify_password.return_value = True

    await service.execute(dto)

    auth_service.verify_password.assert_called_once_with(dto.password, "old-hash")
    user_repository.restore_deleted_by_email.assert_awaited_once_with(dto.email)
    user_repository.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_does_not_restore_deleted_account_with_other_password(
    service: UserRegistrationService,
    user_repository: AsyncMock,
    existing_user: UserEntity,
    dto: UserDTO,
):
    user_repository.get_deleted_by_email.return_value = existing_user

    with pytest.raises(UserAlreadyExistsError):
        await service.execute(dto)

    user_repository.restore_deleted_by_email.assert_not_awaited()
    user_repository.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_rejects_taken_username(
    service: UserRegistrationService, user_repository: AsyncMock, dto: UserDTO
):
    user_repository.get_by_username.return_value = object()

    with pytest.raises(UsernameAlreadyExistsError):
        await service.execute(dto)

    user_repository.create.assert_not_awaited()
