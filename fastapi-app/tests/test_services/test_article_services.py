from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from app.application.dto.article_create_dto import ArticleCreateDTO
from app.application.services import article_service as article_service_module
from app.application.services.article_service import ArticleService
from app.domain.exceptions import PublicationLimitError
from app.domain.read_models import ArticleReadModel
from app.infrastructure.limiter_client import LimiterDecision


@pytest.fixture
def article_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def logic_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def article() -> ArticleReadModel:
    return ArticleReadModel(
        article_id=7,
        title="Test article",
        content="Detailed test article content.",
        user_id=42,
        category="Research",
        author_username="author",
        author_nickname="Author",
        likes=3,
        dislikes=1,
        created_at=datetime(2026, 8, 31, 12, 0),
    )


@pytest.fixture
def service(
    article_repository: AsyncMock, logic_repository: AsyncMock
) -> ArticleService:
    return ArticleService(article_repository, logic_repository)


@pytest.mark.asyncio
async def test_submit_article_saves_complete_mapping_when_limit_allows(
    monkeypatch,
    service: ArticleService,
    article_repository: AsyncMock,
    logic_repository: AsyncMock,
):
    monkeypatch.setattr(
        article_service_module,
        "check_limit",
        AsyncMock(return_value=LimiterDecision.UNKNOWN),
    )
    dto = ArticleCreateDTO(
        title="Test article",
        preview="Short summary of the article.",
        content="Detailed test article content.",
        category="Research",
    )
    article_repository.save.return_value = 7

    result = await service.submit_article(dto, user_id=42)

    assert result == 7
    logic_repository.can_publish_article_today.assert_awaited_once_with(42)
    article_repository.save.assert_awaited_once_with(
        {
            "title": dto.title,
            "content": dto.content,
            "user_id": 42,
            "category": dto.category,
            "preview": dto.preview,
            "tags": [],
        },
        42,
    )


@pytest.mark.asyncio
async def test_submit_article_does_not_save_when_daily_limit_is_reached(
    monkeypatch,
    service: ArticleService,
    article_repository: AsyncMock,
    logic_repository: AsyncMock,
):
    monkeypatch.setattr(
        article_service_module,
        "check_limit",
        AsyncMock(return_value=LimiterDecision.UNKNOWN),
    )
    dto = ArticleCreateDTO(
        title="Test article",
        preview="Short summary of the article.",
        content="Detailed test article content.",
        category="Research",
    )
    logic_repository.can_publish_article_today.side_effect = PublicationLimitError

    with pytest.raises(PublicationLimitError):
        await service.submit_article(dto, user_id=42)

    logic_repository.can_publish_article_today.assert_awaited_once_with(42)
    article_repository.save.assert_not_awaited()


@pytest.mark.asyncio
async def test_change_article_maps_dto_and_forwards_identity(
    service: ArticleService,
    article_repository: AsyncMock,
    article: ArticleReadModel,
):
    dto = ArticleCreateDTO(
        title="Updated title",
        preview="Short summary of the article.",
        content="Updated article content.",
        category="Nutrition",
    )
    article_repository.change.return_value = article

    result = await service.change_article(dto, article_id=7, user_id=42)

    assert result is article
    article_repository.change.assert_awaited_once_with(
        {
            "title": dto.title,
            "content": dto.content,
            "category": dto.category,
            "preview": dto.preview,
            "tags": [],
        },
        7,
        42,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("service_method", "repository_method", "arguments", "expected"),
    [
        ("search_by_category", "search_by_category", ("Research",), ["article"]),
        ("show_all_articles", "all", (), ["article"]),
        ("search_by_title", "search_by_title", ("evidence",), ["article"]),
        ("get_by_id", "get_by_id", (7,), "article"),
        ("liked_articles_by_user", "liked_articles_by_user", (42,), ["article"]),
    ],
)
async def test_query_methods_delegate_without_changing_arguments(
    service: ArticleService,
    article_repository: AsyncMock,
    service_method: str,
    repository_method: str,
    arguments: tuple,
    expected,
):
    repository_call = getattr(article_repository, repository_method)
    repository_call.return_value = expected

    result = await getattr(service, service_method)(*arguments)

    assert result == expected
    repository_call.assert_awaited_once_with(*arguments)


@pytest.mark.asyncio
async def test_submit_article_saves_without_sql_check_when_limiter_allows(
    monkeypatch,
    service: ArticleService,
    article_repository: AsyncMock,
    logic_repository: AsyncMock,
):
    check_limit = AsyncMock(return_value=LimiterDecision.ALLOWED)
    monkeypatch.setattr(article_service_module, "check_limit", check_limit)
    dto = ArticleCreateDTO(
        title="Test article",
        preview="Short summary of the article.",
        content="Detailed test article content.",
        category="Research",
    )
    article_repository.save.return_value = 7

    result = await service.submit_article(dto, user_id=42)

    assert result == 7
    check_limit.assert_awaited_once_with("/limiter/42/articles")
    logic_repository.can_publish_article_today.assert_not_awaited()


@pytest.mark.asyncio
async def test_submit_article_rejects_when_limiter_reports_limit_reached(
    monkeypatch,
    service: ArticleService,
    article_repository: AsyncMock,
    logic_repository: AsyncMock,
):
    monkeypatch.setattr(
        article_service_module,
        "check_limit",
        AsyncMock(return_value=LimiterDecision.LIMITED),
    )
    dto = ArticleCreateDTO(
        title="Test article",
        preview="Short summary of the article.",
        content="Detailed test article content.",
        category="Research",
    )

    with pytest.raises(PublicationLimitError):
        await service.submit_article(dto, user_id=42)

    logic_repository.can_publish_article_today.assert_not_awaited()
    article_repository.save.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("include_unpublished", [False, True])
async def test_list_user_articles_forwards_visibility_flag(
    service: ArticleService, article_repository: AsyncMock, include_unpublished: bool
):
    article_repository.get_user_articles.return_value = ["article"]

    result = await service.list_user_articles(
        42, include_unpublished=include_unpublished
    )

    assert result == ["article"]
    article_repository.get_user_articles.assert_awaited_once_with(
        42, include_unpublished=include_unpublished
    )


@pytest.mark.asyncio
async def test_record_view_delegates_to_repository(
    service: ArticleService, article_repository: AsyncMock
):
    article_repository.record_view.return_value = 5

    assert await service.record_view(7, "u:42") == 5
    article_repository.record_view.assert_awaited_once_with(7, "u:42")


@pytest.mark.asyncio
async def test_submit_article_passes_preview_tags_and_cover(
    monkeypatch, service: ArticleService, article_repository: AsyncMock
):
    monkeypatch.setattr(
        article_service_module,
        "check_limit",
        AsyncMock(return_value=LimiterDecision.ALLOWED),
    )
    dto = ArticleCreateDTO(
        title="Test article",
        preview="Short summary of the article.",
        content="Detailed test article content.",
        category="Research",
        tags="sleep, routine",
    )
    article_repository.save.return_value = 7

    await service.submit_article(dto, user_id=42, cover="cover.png")

    mapping = article_repository.save.await_args.args[0]
    assert mapping["preview"] == "Short summary of the article."
    assert mapping["tags"] == ["sleep", "routine"]
    assert mapping["cover"] == "cover.png"
