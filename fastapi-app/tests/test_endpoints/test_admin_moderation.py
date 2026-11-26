import re
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from starlette.middleware.sessions import SessionMiddleware

from app.application.services.cache_service import CachedArticleService
from app.domain.exceptions import BadGatewayError
from app.presentation.api.endpoints import admin

ARTICLE = {
    "article_id": 7,
    "user_id": 3,
    "author": "author",
    "title": "Режим сна",
    "preview": "Коротко о том, как выстроить режим сна",
    "content": "Полный текст статьи про режим сна и отдых.",
    "category": "Физиология",
    "tags": ["сон", "режим"],
    "difficulty": "",
    "status": "pending",
    "cover": "cover.png",
    "created_at": "2026-11-25T10:15:00+00:00",
}


@pytest.fixture
def cached_article_service() -> AsyncMock:
    return AsyncMock(spec=CachedArticleService)


@pytest.fixture
def client_factory(cached_article_service):
    def build():
        app = FastAPI()
        app.add_middleware(SessionMiddleware, secret_key="test-session-secret")
        app.include_router(admin.router)
        app.dependency_overrides[admin.get_cached_article_service] = lambda: (
            cached_article_service
        )
        client = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
            follow_redirects=False,
        )
        client.cookies.set("admin_access_token", "admin-token")
        return client

    return build


def stub_admin_api(monkeypatch, *, article=ARTICLE, responses=None):
    """Подменяет Go API: GET отдаёт статью/очередь, остальные вызовы — по словарю."""
    calls = []
    responses = responses or {}

    async def get_admin_data(method, path, params, headers):
        if path.endswith("/articles"):
            return [article]
        return article

    async def request_admin_api(method, path, headers_data, **kwargs):
        calls.append((method, path, kwargs))
        return responses.get((method, path), (204, None))

    monkeypatch.setattr(admin, "get_admin_data", get_admin_data)
    monkeypatch.setattr(admin, "request_admin_api", request_admin_api)
    return calls


async def csrf_token(client) -> str:
    page = await client.get("/admin/moderation/7")
    assert page.status_code == 200
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


@pytest.mark.asyncio
async def test_queue_lists_pending_articles_with_cover_and_preview(
    monkeypatch, client_factory
):
    stub_admin_api(monkeypatch)

    async with client_factory() as client:
        response = await client.get("/admin/moderation")

    assert response.status_code == 200
    assert "Режим сна" in response.text
    assert "Коротко о том" in response.text
    assert "/static/uploads/covers/cover.png" in response.text
    assert 'href="/admin/moderation/7"' in response.text


@pytest.mark.asyncio
async def test_queue_redirects_to_login_without_cookie(monkeypatch, client_factory):
    stub_admin_api(monkeypatch)

    async with client_factory() as client:
        client.cookies.clear()
        response = await client.get("/admin/moderation")

    assert response.status_code == 303
    assert response.headers["location"] == "/admin/login"


@pytest.mark.asyncio
async def test_article_page_shows_editable_fields_and_difficulty_options(
    monkeypatch, client_factory
):
    stub_admin_api(monkeypatch)

    async with client_factory() as client:
        response = await client.get("/admin/moderation/7")

    assert response.status_code == 200
    assert 'name="title" value="Режим сна"' in response.text
    assert "Полный текст статьи" in response.text
    assert 'value="сон, режим"' in response.text
    for label in ("Простой", "Средний", "Сложный"):
        assert label in response.text
    assert "Опубликовать" in response.text and "Отклонить" in response.text


@pytest.mark.asyncio
async def test_missing_article_returns_404(monkeypatch, client_factory):
    async def get_admin_data(method, path, params, headers):
        raise BadGatewayError(404)

    monkeypatch.setattr(admin, "get_admin_data", get_admin_data)

    async with client_factory() as client:
        response = await client.get("/admin/moderation/999")

    assert response.status_code == 404


@pytest.mark.asyncio
async def test_publish_saves_edits_then_publishes_and_invalidates_cache(
    monkeypatch, client_factory, cached_article_service
):
    calls = stub_admin_api(monkeypatch)

    async with client_factory() as client:
        token = await csrf_token(client)
        response = await client.post(
            "/admin/moderation/7",
            data={
                "csrf_token": token,
                "action": "publish",
                "title": "Правленый заголовок",
                "preview": "Правленое превью статьи",
                "content": "Правленый текст статьи, достаточно длинный.",
                "tags": "сон, Сон, режим",
                "difficulty": "medium",
            },
        )

    assert response.status_code == 303
    assert response.headers["location"] == "/admin/moderation"
    assert [(m, path) for m, path, _ in calls] == [
        ("PUT", "/admin/moderation/articles/7"),
        ("POST", "/admin/moderation/articles/7/publish"),
    ]
    sent = calls[0][2]["json"]
    assert sent["title"] == "Правленый заголовок"
    assert sent["tags"] == ["сон", "режим"]
    assert sent["difficulty"] == "medium"
    cached_article_service.invalidate_article.assert_awaited_once_with(7)


@pytest.mark.asyncio
async def test_publish_without_difficulty_shows_error_and_keeps_article_hidden(
    monkeypatch, client_factory, cached_article_service
):
    stub_admin_api(
        monkeypatch,
        responses={("POST", "/admin/moderation/articles/7/publish"): (422, None)},
    )

    async with client_factory() as client:
        token = await csrf_token(client)
        response = await client.post(
            "/admin/moderation/7",
            data={
                "csrf_token": token,
                "action": "publish",
                "title": "Заголовок",
                "preview": "Превью статьи без сложности",
                "content": "Текст статьи, достаточно длинный.",
                "difficulty": "",
            },
        )

    assert response.status_code == 422
    assert "Выберите уровень сложности" in response.text
    cached_article_service.invalidate_article.assert_not_awaited()


@pytest.mark.asyncio
async def test_invalid_edits_are_reported_without_publishing(
    monkeypatch, client_factory
):
    calls = stub_admin_api(
        monkeypatch,
        responses={("PUT", "/admin/moderation/articles/7"): (400, None)},
    )

    async with client_factory() as client:
        token = await csrf_token(client)
        response = await client.post(
            "/admin/moderation/7",
            data={
                "csrf_token": token,
                "action": "publish",
                "title": "ab",
                "preview": "коротко",
                "content": "мало",
                "difficulty": "easy",
            },
        )

    assert response.status_code == 422
    assert "Проверьте поля" in response.text
    assert [m for m, _, _ in calls] == ["PUT"]


@pytest.mark.asyncio
async def test_reject_calls_reject_endpoint(
    monkeypatch, client_factory, cached_article_service
):
    calls = stub_admin_api(monkeypatch)

    async with client_factory() as client:
        token = await csrf_token(client)
        response = await client.post(
            "/admin/moderation/7", data={"csrf_token": token, "action": "reject"}
        )

    assert response.status_code == 303
    assert [(m, p) for m, p, _ in calls] == [
        ("POST", "/admin/moderation/articles/7/reject")
    ]
    cached_article_service.invalidate_article.assert_awaited_once_with(7)


@pytest.mark.asyncio
async def test_decision_with_invalid_csrf_does_not_call_admin_api(
    monkeypatch, client_factory
):
    calls = stub_admin_api(monkeypatch)

    async with client_factory() as client:
        await csrf_token(client)
        response = await client.post(
            "/admin/moderation/7", data={"csrf_token": "invalid", "action": "publish"}
        )

    assert response.status_code == 403
    assert calls == []
