from unittest.mock import AsyncMock, Mock

import pytest

from app.application.dto.article_auth_dto import UserDTO
from app.application.services.register_service import UserRegistrationService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import UserAlreadyExistsError, UsernameAlreadyExistsError
from app.domain.interfaces.security_service import ISecurityService
from app.domain.interfaces.user_repository import IUserRepository


@pytest.fixture
def user_repository() -> AsyncMock:
    repository = AsyncMock(spec=IUserRepository)
    repository.get_by_email.return_value = None
    repository.get_by_username.return_value = None
    return repository


@pytest.fixture
def security_service() -> Mock:
    service = Mock(spec=ISecurityService)
    service.hash_password.return_value = "argon2-hash"
    return service


@pytest.fixture
def service(
    user_repository: AsyncMock, security_service: Mock
) -> UserRegistrationService:
    return UserRegistrationService(
        user_repo=user_repository,
        auth_service=security_service,
    )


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
async def test_registers_new_user_with_hashed_password(
    service: UserRegistrationService,
    user_repository: AsyncMock,
    security_service: Mock,
    dto: UserDTO,
):
    await service.execute(dto)

    security_service.hash_password.assert_called_once_with("Str0ngPassw0rd")
    user_repository.create.assert_awaited_once_with(
        {
            "unique_username": "reader",
            "password_hash": "argon2-hash",
            "email": "reader@example.com",
            "nickname": "Reader",
        }
    )


@pytest.mark.asyncio
async def test_plain_password_is_never_stored(
    service: UserRegistrationService, user_repository: AsyncMock, dto: UserDTO
):
    await service.execute(dto)

    stored = user_repository.create.await_args.args[0]
    assert stored["password_hash"] != dto.password
    assert dto.password == "Str0ngPassw0rd"


@pytest.mark.asyncio
async def test_rejects_email_of_existing_user_without_hashing(
    service: UserRegistrationService,
    user_repository: AsyncMock,
    security_service: Mock,
    existing_user: UserEntity,
    dto: UserDTO,
):
    user_repository.get_by_email.return_value = existing_user

    with pytest.raises(UserAlreadyExistsError):
        await service.execute(dto)

    security_service.hash_password.assert_not_called()
    user_repository.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_rejects_taken_username_without_hashing(
    service: UserRegistrationService,
    user_repository: AsyncMock,
    security_service: Mock,
    dto: UserDTO,
):
    user_repository.get_by_username.return_value = object()

    with pytest.raises(UsernameAlreadyExistsError):
        await service.execute(dto)

    security_service.hash_password.assert_not_called()
    user_repository.create.assert_not_awaited()
