from app.application.dto.article_auth_dto import UserDTO
from app.domain.exceptions import UserAlreadyExistsError, UsernameAlreadyExistsError
from app.domain.interfaces.security_service import ISecurityService
from app.domain.interfaces.user_repository import IUserRepository


def mapping_for_create_user(
    username: str, password_hash: str, email: str, nickname: str
):
    return {
        "unique_username": username,
        "password_hash": password_hash,
        "email": email,
        "nickname": nickname,
    }


class UserRegistrationService:
    def __init__(self, user_repo: IUserRepository, auth_service: ISecurityService):
        self.user_repo = user_repo
        self.auth_service = auth_service

    async def execute(self, user_data: UserDTO) -> None:
        if await self.user_repo.get_by_email(user_data.email):
            raise UserAlreadyExistsError

        if await self.user_repo.get_by_username(user_data.username):
            raise UsernameAlreadyExistsError

        # Пароль хешируется здесь, чтобы в базу никогда не попал открытый пароль,
        # откуда бы ни вызвали регистрацию.
        password_hash = self.auth_service.hash_password(user_data.password)
        mapping = mapping_for_create_user(
            user_data.username,
            password_hash,
            user_data.email,
            user_data.nickname,
        )

        await self.user_repo.create(mapping)
