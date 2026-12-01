import time

import aiohttp
import pytest
from jose import jwt

from app.infrastructure import limiter_client
from app.infrastructure.config import settings
from app.infrastructure.limiter_client import (
    LIMITER_SCOPE,
    LimiterDecision,
    check_article_limit,
    check_comment_limit,
    create_service_token,
)


class FakeResponse:
    def __init__(self, status: int):
        self.status = status

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False


def patch_request(monkeypatch, *, status: int | None = None, error=None, calls=None):
    def request(method, url, **kwargs):
        if calls is not None:
            calls.append((method, url, kwargs))
        if error is not None:
            raise error
        return FakeResponse(status)

    monkeypatch.setattr(limiter_client.aiohttp, "request", request)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (204, LimiterDecision.ALLOWED),
        (429, LimiterDecision.LIMITED),
        (401, LimiterDecision.UNKNOWN),
        (500, LimiterDecision.UNKNOWN),
    ],
)
async def test_check_limit_maps_go_status_to_decision(
    monkeypatch, status: int, expected: LimiterDecision
):
    patch_request(monkeypatch, status=status)

    assert await check_article_limit(1) is expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [aiohttp.ClientConnectionError(), TimeoutError()], ids=["conn", "timeout"]
)
async def test_check_limit_is_unknown_when_service_is_unreachable(monkeypatch, error):
    patch_request(monkeypatch, error=error)

    assert await check_article_limit(1) is LimiterDecision.UNKNOWN


@pytest.mark.asyncio
async def test_check_limit_sends_service_token_to_limiter_path(monkeypatch):
    calls: list = []
    patch_request(monkeypatch, status=204, calls=calls)

    await check_comment_limit(42, 7)

    method, url, kwargs = calls[0]
    assert method == "POST"
    assert url == f"{settings.ADMIN_API_URL}/limiter/42/7/comments"
    scheme, token = kwargs["headers"]["Authorization"].split(" ")
    assert scheme == "Bearer"
    claims = jwt.decode(token, settings.SECRET_KEY_GO, algorithms=["HS256"])
    assert claims["scope"] == LIMITER_SCOPE


@pytest.mark.asyncio
async def test_check_article_limit_uses_articles_route(monkeypatch):
    calls: list = []
    patch_request(monkeypatch, status=204, calls=calls)

    assert await check_article_limit(42) is LimiterDecision.ALLOWED

    assert calls[0][1] == f"{settings.ADMIN_API_URL}/limiter/42/articles"


def test_service_token_is_short_lived_and_not_an_admin_token():
    claims = jwt.decode(
        create_service_token(), settings.SECRET_KEY_GO, algorithms=["HS256"]
    )

    assert 0 < claims["exp"] - time.time() <= 60
    assert "UserID" not in claims
