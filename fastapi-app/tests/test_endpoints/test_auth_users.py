import re
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.middleware.sessions import SessionMiddleware

from app.application.services.article_service import ArticleService
from app.application.services.register_service import UserRegistrationService
from app.application.services.user_service import UserService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import NotFoundUserError
from app.presentation.api.endpoints import auth, pages, users
from app.presentation.dependencies.articles import get_article_service
from app.presentation.dependencies.auth import get_auth_registration, get_user_service
from app.presentation.dependencies.current_user import get_current_user

VALID_FORM = {
    "email": "reader@example.com",
    "password": "Str0ngPassw0rd",
    "nickname": "Reader",
    "username": "reader",
}


@pytest.fixture
def current_user() -> UserEntity:
    return UserEntity(
        user_id=42,
        email="author@example.com",
        unique_username="author",
        nickname="Author",
        subscriptions=[],
    )


def build_app(overrides: dict | None = None) -> FastAPI:
    app = FastAPI()
    app.add_middleware(SessionMiddleware, secret_key="test-session-secret")
    for router in (auth.router, users.router, pages.router):
        app.include_router(router)
    app.dependency_overrides.update(overrides or {})
    return app


async def csrf_from(client: AsyncClient, path: str) -> str:
    page = await client.get(path)
    assert page.status_code == 200
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', page.text)
    assert match is not None
    return match.group(1)


def make_client(app: FastAPI) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        follow_redirects=False,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "value", "expected_message"),
    [
        ("password", "weak", "Пароль должен содержать"),
        ("email", "user@mailinator.com", "Временные email адреса не поддерживаются"),
    ],
)
async def test_register_reports_validation_error_in_form(
    field: str, value: str, expected_message: str
):
    registration = AsyncMock(spec=UserRegistrationService)
    app = build_app({get_auth_registration: lambda: registration})

    async with make_client(app) as client:
        csrf = await csrf_from(client, "/register")
        response = await client.post(
            "/auth/register", data={**VALID_FORM, field: value, "csrf_token": csrf}
        )

    assert response.status_code == 422
    assert expected_message in response.text
    registration.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_redirects_to_login_for_valid_form():
    registration = AsyncMock(spec=UserRegistrationService)
    app = build_app({get_auth_registration: lambda: registration})

    async with make_client(app) as client:
        csrf = await csrf_from(client, "/register")
        response = await client.post(
            "/auth/register", data={**VALID_FORM, "csrf_token": csrf}
        )

    assert response.status_code == 303
    assert response.headers["location"] == "/auth"
    registration.execute.assert_awaited_once()
    # хеширует сервис регистрации, поэтому контроллер передаёт открытый пароль
    assert registration.execute.await_args.args[0].password == VALID_FORM["password"]


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["subscribe", "unsubscribe"])
async def test_subscription_redirects_anonymous_user_to_login(action: str):
    user_service = AsyncMock(spec=UserService)
    app = build_app(
        {
            get_current_user: lambda: None,
            get_user_service: lambda: user_service,
        }
    )

    async with make_client(app) as client:
        csrf = await csrf_from(client, "/auth")
        response = await client.post(
            f"/user/profile/bob/{action}", data={"csrf_token": csrf}
        )

    assert response.status_code == 303
    assert response.headers["location"] == "/auth"
    user_service.subscribe.assert_not_awaited()
    user_service.unsubscribe.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["subscribe", "unsubscribe"])
async def test_subscription_rejects_invalid_csrf_token(
    action: str, current_user: UserEntity
):
    user_service = AsyncMock(spec=UserService)
    app = build_app(
        {
            get_current_user: lambda: current_user,
            get_user_service: lambda: user_service,
        }
    )

    async with make_client(app) as client:
        await client.get("/auth")
        response = await client.post(
            f"/user/profile/bob/{action}", data={"csrf_token": "invalid"}
        )

    assert response.status_code == 403
    user_service.subscribe.assert_not_awaited()
    user_service.unsubscribe.assert_not_awaited()


@pytest.mark.asyncio
async def test_exit_rejects_invalid_csrf_token_without_clearing_cookie():
    app = build_app()

    async with make_client(app) as client:
        await client.get("/auth")
        response = await client.post("/exit", data={"csrf_token": "invalid"})

    assert response.status_code == 403
    assert "access_token" not in response.headers.get("set-cookie", "")


@pytest.mark.asyncio
async def test_liked_page_returns_not_found_for_unknown_user():
    user_service = AsyncMock(spec=UserService)
    user_service.get_by_username.return_value = None
    article_service = AsyncMock(spec=ArticleService)
    app = build_app(
        {
            get_current_user: lambda: None,
            get_user_service: lambda: user_service,
            get_article_service: lambda: article_service,
        }
    )

    async with make_client(app) as client:
        response = await client.get("/user/profile/missing/liked")

    assert response.status_code == 404
    article_service.liked_articles_by_user.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_profile_clears_access_token_cookie(current_user: UserEntity):
    user_service = AsyncMock(spec=UserService)
    app = build_app(
        {
            get_current_user: lambda: current_user,
            get_user_service: lambda: user_service,
        }
    )

    async with make_client(app) as client:
        csrf = await csrf_from(client, "/auth")
        response = await client.post("/user/profile/delete", data={"csrf_token": csrf})

    assert response.status_code == 303
    user_service.delete_profile.assert_awaited_once_with(current_user)
    set_cookie = response.headers.get("set-cookie", "")
    assert "access_token=" in set_cookie
    assert "Max-Age=0" in set_cookie


@pytest.mark.asyncio
async def test_get_current_user_treats_deleted_user_as_anonymous():
    from app.presentation.dependencies.current_user import (
        get_current_user as real_get_current_user,
    )

    security_service = type("Security", (), {"verify_token": lambda self, token: 42})()
    user_service = AsyncMock(spec=UserService)
    user_service.get_user.side_effect = NotFoundUserError

    result = await real_get_current_user(
        access_token="valid-token",
        security_service=security_service,
        user_service=user_service,
    )

    assert result is None


# ---------- /auth/send-code ----------


def send_code_app(mail_service, cache_service):
    from app.presentation.dependencies.auth import get_mail_service
    from app.presentation.dependencies.cache import get_cached_auth_service

    return build_app(
        {
            get_mail_service: lambda: mail_service,
            get_cached_auth_service: lambda: cache_service,
        }
    )


@pytest.mark.asyncio
async def test_send_code_sends_mail_stores_ticket_and_hides_the_code():
    from app.application.services.cache_service import CachedAuthService
    from app.application.services.mail_service import MailService

    mail_service = AsyncMock(spec=MailService)
    mail_service.send_code.return_value = "123456"
    cache_service = AsyncMock(spec=CachedAuthService)
    cache_service.ticket_with_email_and_code.return_value = True

    async with make_client(send_code_app(mail_service, cache_service)) as client:
        response = await client.post(
            "/auth/send-code", json={"email": "reader@example.com"}
        )

    assert response.status_code == 200
    assert response.json() == {"status": "sent"}
    assert "123456" not in response.text
    mail_service.send_code.assert_awaited_once_with("reader@example.com")
    cache_service.ticket_with_email_and_code.assert_awaited_once_with(
        "123456", "reader@example.com"
    )


@pytest.mark.asyncio
async def test_send_code_returns_bad_gateway_when_mail_provider_fails():
    import httpx

    from app.application.services.cache_service import CachedAuthService
    from app.application.services.mail_service import MailService

    mail_service = AsyncMock(spec=MailService)
    mail_service.send_code.side_effect = httpx.ConnectError("no network")
    cache_service = AsyncMock(spec=CachedAuthService)

    async with make_client(send_code_app(mail_service, cache_service)) as client:
        response = await client.post(
            "/auth/send-code", json={"email": "reader@example.com"}
        )

    assert response.status_code == 502
    cache_service.ticket_with_email_and_code.assert_not_awaited()


@pytest.mark.asyncio
async def test_send_code_returns_unavailable_when_ticket_cannot_be_stored():
    from app.application.services.cache_service import CachedAuthService
    from app.application.services.mail_service import MailService

    mail_service = AsyncMock(spec=MailService)
    mail_service.send_code.return_value = "123456"
    cache_service = AsyncMock(spec=CachedAuthService)
    cache_service.ticket_with_email_and_code.return_value = False

    async with make_client(send_code_app(mail_service, cache_service)) as client:
        response = await client.post(
            "/auth/send-code", json={"email": "reader@example.com"}
        )

    assert response.status_code == 503
    assert "123456" not in response.text


@pytest.mark.asyncio
async def test_send_code_rejects_invalid_email_without_sending_mail():
    from app.application.services.cache_service import CachedAuthService
    from app.application.services.mail_service import MailService

    mail_service = AsyncMock(spec=MailService)
    cache_service = AsyncMock(spec=CachedAuthService)

    async with make_client(send_code_app(mail_service, cache_service)) as client:
        response = await client.post("/auth/send-code", json={"email": "not-an-email"})

    assert response.status_code == 422
    mail_service.send_code.assert_not_awaited()
