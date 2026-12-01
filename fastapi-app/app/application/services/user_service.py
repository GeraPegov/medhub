import json

from app.domain.entities.user import UserEntity
from app.domain.exceptions import NotFoundUserError
from app.domain.interfaces.user_repository import IUserRepository
from app.infrastructure.database.repositories.cache_repository import CachedRepository


def user_cache_data(user: UserEntity) -> dict:
    return {
        "user_id": user.user_id,
        "email": user.email,
        "unique_username": user.unique_username,
        "nickname": user.nickname,
        "subscriptions": json.dumps(list(user.subscriptions)),
    }


class UserService:
    def __init__(self, repository: IUserRepository, cache: CachedRepository):
        self.repository = repository
        self.cache = cache

    async def get_user(self, key: int | str) -> UserEntity:
        """Пользователь по id или username через кеш; если нет — NotFoundUserError."""
        cached_user = await self.cache.get_cached_user(key)
        if cached_user:
            return cached_user

        if isinstance(key, str):
            user = await self.repository.get_by_username(key)
        else:
            user = await self.repository.get_by_id(key)
        if user is None:
            raise NotFoundUserError

        # кешируем под тем ключом, по которому искали: username или id
        await self.cache.set_cache(
            record_selection="user",
            unique_record_identifier=user.unique_username
            if isinstance(key, str)
            else user.user_id,
            record_details=user_cache_data(user),
        )
        return user

    async def get_by_id(self, user_id: int) -> UserEntity | None:
        return await self.repository.get_by_id(user_id)

    async def get_by_email(self, email: str) -> UserEntity | None:
        return await self.repository.get_by_email(email)

    async def get_by_username(self, username: str) -> UserEntity | None:
        return await self.repository.get_by_username(username)

    async def create(
        self,
        email: str,
        password_hash: str,
        username: str,
        nickname: str,
    ) -> None:
        mapping = {
            "password_hash": password_hash,
            "unique_username": username,
            "email": email,
            "nickname": nickname,
        }
        await self.repository.create(mapping)

    async def subscribe(self, subscriber_id, username_to_follow) -> UserEntity | None:
        user = await self.repository.subscribe(subscriber_id, username_to_follow)
        if user is not None:
            await self._refresh_cache(user)
        return user

    async def unsubscribe(
        self, subscriber_id, author_unique_username
    ) -> UserEntity | None:
        user = await self.repository.unsubscribe(subscriber_id, author_unique_username)
        if user is not None:
            await self._refresh_cache(user)
        return user

    async def delete_profile(self, user: UserEntity) -> None:
        await self.repository.delete_profile(user.user_id)
        await self.invalidate_user(user)

    async def invalidate_user(self, user: UserEntity) -> None:
        await self.cache.delete_cache("user", user.user_id, user.unique_username)

    async def _refresh_cache(self, user: UserEntity) -> None:
        await self.invalidate_user(user)
        await self.cache.set_cache(
            record_selection="user",
            unique_record_identifier=user.user_id,
            record_details=user_cache_data(user),
        )
