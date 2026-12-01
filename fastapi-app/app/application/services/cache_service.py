import hashlib
import hmac

from app.infrastructure.config import settings
from app.infrastructure.database.repositories.cache_repository import CachedRepository


class BaseCachedService:
    def __init__(self, cache: CachedRepository):
        self.cache = cache

    async def _set_cache(
        self,
        record_selection: str,
        unique_record_identifier: str | int,
        record_details: dict | list,
        ttl: int = 3600,
    ) -> None:
        await self.cache.set_cache(
            record_selection, unique_record_identifier, record_details, ttl
        )


def create_hash_for_ticket(code: str, email: str) -> str:
    """Ключ тикета в Redis: HMAC от email и кода.

    Самого кода в Redis нет, а без секрета ключ нельзя восстановить или подобрать
    по содержимому базы. Email приводится к одному виду, как и в UserDTO.
    """
    message = f"{email.strip().lower()}:{code}".encode()
    digest = hmac.new(
        key=settings.SECRET_KEY_BY_CHECKING_TICKET.encode(),
        msg=message,
        digestmod=hashlib.sha256,
    )
    return f"ticket:{digest.hexdigest()}"


class CachedAuthService(BaseCachedService):
    """Одноразовые коды подтверждения email: выдали код, потом проверили его."""

    async def ticket_with_email_and_code(self, code: str, email: str) -> bool:
        """Запоминает выданный код на 10 минут. False, если сохранить не удалось."""
        return await self.create_ticket(create_hash_for_ticket(code, email))

    async def create_ticket(self, ticket_key: str) -> bool:
        return bool(await self.cache.create_ticket_for_check_code(ticket_key))

    async def check_ticket(self, ticket_key: str) -> bool:
        """Код принят только при первой проверке: счётчик тикета вернул 1.

        Нет тикета (None), повторное использование (2 и больше) или недоступный
        Redis означают отказ.
        """
        return await self.cache.check_ticket_for_check_code(ticket_key) == 1

    async def check_code(self, code: str, email: str) -> bool:
        return await self.check_ticket(create_hash_for_ticket(code, email))
