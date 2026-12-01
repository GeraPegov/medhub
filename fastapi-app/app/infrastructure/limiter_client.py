import logging
from datetime import UTC, datetime, timedelta
from enum import Enum

import aiohttp
from jose import jwt

from app.infrastructure.config import settings

logger = logging.getLogger(__name__)

LIMITER_SCOPE = "limiter"
SERVICE_TOKEN_TTL = timedelta(minutes=1)
LIMITER_TIMEOUT = aiohttp.ClientTimeout(total=2)


class LimiterDecision(Enum):
    ALLOWED = "allowed"
    LIMITED = "limited"
    UNKNOWN = "unknown"


def create_service_token() -> str:
    """Короткоживущий JWT, которым FastAPI подтверждает Go-сервису свои вызовы."""
    now = datetime.now(UTC)
    payload = {
        "scope": LIMITER_SCOPE,
        "iss": "medhub-app",
        "iat": now,
        "exp": now + SERVICE_TOKEN_TTL,
    }
    return jwt.encode(payload, settings.SECRET_KEY_GO, algorithm="HS256")


async def _check_limit(path: str) -> LimiterDecision:
    """Увеличивает Redis-счётчик в Go-сервисе и возвращает его решение.

    Go отвечает 204, если лимит не исчерпан, и 429, если исчерпан.
    Любой другой ответ или сетевая ошибка дают UNKNOWN: вызывающий код
    должен проверить лимит по PostgreSQL.
    """
    headers = {"Authorization": f"Bearer {create_service_token()}"}
    try:
        async with aiohttp.request(
            "POST",
            f"{settings.ADMIN_API_URL}{path}",
            headers=headers,
            timeout=LIMITER_TIMEOUT,
        ) as response:
            if response.status == 204:
                return LimiterDecision.ALLOWED
            if response.status == 429:
                return LimiterDecision.LIMITED
            logger.warning(
                "Сервис лимитов вернул неожиданный статус: path=%s status=%s",
                path,
                response.status,
            )
            return LimiterDecision.UNKNOWN
    except (aiohttp.ClientError, TimeoutError) as error:
        logger.warning(
            "Сервис лимитов недоступен, используется проверка по PostgreSQL: "
            "path=%s error=%s",
            path,
            error,
        )
        return LimiterDecision.UNKNOWN


async def check_article_limit(user_id: int) -> LimiterDecision:
    return await _check_limit(f"/limiter/{user_id}/articles")


async def check_comment_limit(user_id: int, article_id: int) -> LimiterDecision:
    return await _check_limit(f"/limiter/{user_id}/{article_id}/comments")
