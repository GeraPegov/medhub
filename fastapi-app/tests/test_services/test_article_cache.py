import json
from datetime import datetime
from unittest.mock import AsyncMock, call

import pytest

from app.application.dto.article_create_dto import ArticleCreateDTO
from app.application.services.article_service import ArticleService
from app.domain.read_models import ArticleReadModel


@pytest.fixture
def article() -> ArticleReadModel:
    return ArticleReadModel(
        article_id=7,
        title="Cached article",
        content="Detailed cached article content.",
        user_id=42,
        category="Research",
        author_username="author",
        author_nickname="Author",
        likes=5,
        dislikes=2,
        created_at=datetime(2026, 8, 31, 12, 0),
    )


@pytest.fixture
def cache_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def article_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(
    article_repository: AsyncMock, cache_repository: AsyncMock
) -> ArticleService:
    return ArticleService(article_repository, AsyncMock(), cache_repository)


def cache_data(article: ArticleReadModel) -> dict:
    return {
        "unique_username": article.author_username,
        "title": article.title,
        "content": article.content,
        "user_id": article.user_id,
        "nickname": article.author_nickname,
        "category": article.category,
        "created_at": article.created_at.timestamp(),
        "article_id": article.article_id,
        "likes": article.likes,
        "dislikes": article.dislikes,
        "cover": "",
        "preview": "",
        "tags": json.dumps([]),
        "difficulty": "",
        "status": "published",
        "views": 0,
    }


@pytest.mark.asyncio
async def test_get_by_id_from_cache_skips_database(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    cache_repository.get_cached_article.return_value = article

    assert await service.get_by_id(article.article_id) == article

    cache_repository.get_cached_article.assert_awaited_once_with(article.article_id)
    article_repository.get_by_id.assert_not_awaited()
    cache_repository.set_cache.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_by_id_reads_database_and_caches_article(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    cache_repository.get_cached_article.return_value = None
    article_repository.get_by_id.return_value = article

    assert await service.get_by_id(article.article_id) == article

    article_repository.get_by_id.assert_awaited_once_with(article.article_id)
    cache_repository.set_cache.assert_awaited_once_with(
        record_selection="article",
        unique_record_identifier=article.article_id,
        record_details=cache_data(article),
    )


@pytest.mark.asyncio
async def test_change_article_refreshes_cache_with_new_data(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    article_repository.change.return_value = article
    dto = ArticleCreateDTO(
        title="Updated title",
        preview="Short summary of the article.",
        content="Updated article content.",
        category="Research",
    )

    result = await service.change_article(dto, article.article_id, article.user_id)

    assert result == article
    cache_repository.delete_cache.assert_awaited_once_with(
        "article", article.article_id
    )
    cache_repository.set_cache.assert_awaited_once_with(
        record_selection="article",
        unique_record_identifier=article.article_id,
        record_details=cache_data(article),
    )


@pytest.mark.asyncio
async def test_delete_article_deletes_database_and_invalidates_article_and_comments(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    result = await service.delete_article(article.article_id, article.user_id)

    assert result is None
    article_repository.delete.assert_awaited_once_with(
        article.article_id, article.user_id
    )
    assert cache_repository.delete_cache.await_args_list == [
        call("article", article.article_id),
        call("comments", article.article_id),
    ]


@pytest.mark.asyncio
async def test_invalidate_article_only_deletes_cache(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    await service.invalidate_article(article.article_id)

    article_repository.delete.assert_not_awaited()
    assert cache_repository.delete_cache.await_args_list == [
        call("article", article.article_id),
        call("comments", article.article_id),
    ]


@pytest.mark.asyncio
async def test_add_reaction_returns_counts_and_refreshes_cache(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    article_repository.set_reaction.return_value = article

    result = await service.add_reaction(1, article.article_id, "like")

    assert result == {"likes": article.likes, "dislikes": article.dislikes}
    article_repository.set_reaction.assert_awaited_once_with(
        article_id=article.article_id, user_id=1, reaction="like"
    )
    cache_repository.delete_cache.assert_awaited_once_with(
        "article", article.article_id
    )
    cache_repository.set_cache.assert_awaited_once()


@pytest.mark.asyncio
async def test_views_are_read_from_database_not_from_cache(
    service: ArticleService,
    cache_repository: AsyncMock,
    article_repository: AsyncMock,
):
    article_repository.get_views.return_value = 3
    article_repository.record_view.return_value = 4

    assert await service.get_views(7) == 3
    assert await service.record_view(7, "u:1") == 4

    cache_repository.get_cached_article.assert_not_awaited()
    cache_repository.set_cache.assert_not_awaited()
