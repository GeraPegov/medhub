from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from app.application.services import comment_service as comment_service_module
from app.application.services.comment_service import CommentService
from app.domain.exceptions import NotFoundUserError, PublicationLimitError
from app.domain.interfaces.comment_repository import ICommentRepository
from app.domain.interfaces.logic_repository import ILogicRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.read_models import CommentReadModel
from app.infrastructure.limiter_client import LimiterDecision


@pytest.fixture
def comment_repository() -> AsyncMock:
    return AsyncMock(spec=ICommentRepository)


@pytest.fixture
def user_repository() -> AsyncMock:
    return AsyncMock(spec=IUserRepository)


@pytest.fixture
def logic_repository() -> AsyncMock:
    return AsyncMock(spec=ILogicRepository)


@pytest.fixture
def cache_repository() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(
    comment_repository: AsyncMock,
    user_repository: AsyncMock,
    logic_repository: AsyncMock,
    cache_repository: AsyncMock,
) -> CommentService:
    return CommentService(
        comment_repository, user_repository, logic_repository, cache_repository
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("expected", [[], None])
async def test_show_by_author_delegates_to_list_by_author(
    service: CommentService, comment_repository: AsyncMock, expected
):
    comment_repository.list_by_author.return_value = expected

    result = await service.show_by_author(42)

    assert result is expected
    comment_repository.list_by_author.assert_awaited_once_with(42)


@pytest.mark.asyncio
async def test_delete_returns_article_id(
    service: CommentService,
    comment_repository: AsyncMock,
    user_repository: AsyncMock,
):
    user_repository.get_by_id.return_value = object()
    comment_repository.delete.return_value = 7

    result = await service.delete(comment_id=13, user_id=42)

    assert type(result) is int
    assert result == 7
    user_repository.get_by_id.assert_awaited_once_with(42)
    comment_repository.delete.assert_awaited_once_with(13, 42)


@pytest.mark.asyncio
async def test_get_article_id_delegates_to_repository(
    service: CommentService,
    comment_repository: AsyncMock,
):
    comment_repository.get_article_id.return_value = 7

    result = await service.get_article_id(13)

    assert result == 7
    comment_repository.get_article_id.assert_awaited_once_with(13)


@pytest.mark.asyncio
async def test_delete_does_not_delete_when_user_is_missing(
    service: CommentService,
    comment_repository: AsyncMock,
    user_repository: AsyncMock,
):
    user_repository.get_by_id.return_value = None

    with pytest.raises(NotFoundUserError):
        await service.delete(comment_id=13, user_id=42)

    comment_repository.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_rejects_when_limiter_reports_limit_reached(
    monkeypatch,
    service: CommentService,
    comment_repository: AsyncMock,
    logic_repository: AsyncMock,
):
    monkeypatch.setattr(
        comment_service_module,
        "check_comment_limit",
        AsyncMock(return_value=LimiterDecision.LIMITED),
    )

    with pytest.raises(PublicationLimitError):
        await service.create(article_id=7, content="Comment", user_id=42)

    logic_repository.can_publish_comment_today.assert_not_awaited()
    comment_repository.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_falls_back_to_sql_check_when_limiter_is_unknown(
    monkeypatch,
    service: CommentService,
    comment_repository: AsyncMock,
    logic_repository: AsyncMock,
):
    check_limit = AsyncMock(return_value=LimiterDecision.UNKNOWN)
    monkeypatch.setattr(comment_service_module, "check_comment_limit", check_limit)
    comment_repository.create.return_value = 13

    result = await service.create(article_id=7, content="Comment", user_id=42)

    assert result == 13
    check_limit.assert_awaited_once_with(42, 7)
    logic_repository.can_publish_comment_today.assert_awaited_once_with(42, 7)


@pytest.fixture
def comment() -> CommentReadModel:
    return CommentReadModel(
        id=13,
        user_id=42,
        article_id=7,
        content="Cached comment",
        created_at=datetime(2026, 9, 30, 12, 0),
        author_username="author",
        author_nickname="Author",
    )


@pytest.mark.asyncio
async def test_list_returns_cached_comments_without_database_query(
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
    comment: CommentReadModel,
):
    cache_repository.get_cached_comments_for_article.return_value = [comment]

    assert await service.list_by_article_id(7) == [comment]

    comment_repository.list_by_article_id.assert_not_awaited()
    cache_repository.set_cache.assert_not_awaited()


@pytest.mark.asyncio
async def test_list_caches_comments_read_from_database(
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
    comment: CommentReadModel,
):
    cache_repository.get_cached_comments_for_article.return_value = None
    comment_repository.list_by_article_id.return_value = [comment]

    assert await service.list_by_article_id(7) == [comment]

    cache_repository.set_cache.assert_awaited_once_with(
        record_selection="comments",
        unique_record_identifier=7,
        record_details=[
            {
                "id": comment.id,
                "content": comment.content,
                "user_id": comment.user_id,
                "author_nickname": comment.author_nickname,
                "author_username": comment.author_username,
                "created_at": comment.created_at.timestamp(),
                "article_id": comment.article_id,
            }
        ],
    )


@pytest.mark.asyncio
async def test_list_does_not_cache_when_there_are_no_comments(
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
):
    cache_repository.get_cached_comments_for_article.return_value = None
    comment_repository.list_by_article_id.return_value = None

    assert await service.list_by_article_id(7) is None

    cache_repository.set_cache.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_invalidates_cache_after_saving_comment(
    monkeypatch,
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
):
    monkeypatch.setattr(
        comment_service_module,
        "check_comment_limit",
        AsyncMock(return_value=LimiterDecision.ALLOWED),
    )
    events: list[str] = []
    comment_repository.create.side_effect = lambda mapping: events.append("save") or 13
    cache_repository.delete_cache.side_effect = lambda *args: events.append(
        "invalidate"
    )

    assert await service.create(article_id=7, content="Text", user_id=42) == 13

    assert events == ["save", "invalidate"]
    cache_repository.delete_cache.assert_awaited_once_with("comments", 7)


@pytest.mark.asyncio
async def test_create_keeps_cache_when_saving_fails(
    monkeypatch,
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
):
    monkeypatch.setattr(
        comment_service_module,
        "check_comment_limit",
        AsyncMock(return_value=LimiterDecision.ALLOWED),
    )
    comment_repository.create.side_effect = NotFoundUserError

    with pytest.raises(NotFoundUserError):
        await service.create(article_id=7, content="Text", user_id=42)

    cache_repository.delete_cache.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_invalidates_cache_of_comment_article(
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
    user_repository: AsyncMock,
):
    user_repository.get_by_id.return_value = object()
    comment_repository.delete.return_value = 7

    assert await service.delete(comment_id=13, user_id=42) == 7

    cache_repository.delete_cache.assert_awaited_once_with("comments", 7)


@pytest.mark.asyncio
async def test_invalidate_comments_only_deletes_cache_key(
    service: CommentService,
    cache_repository: AsyncMock,
    comment_repository: AsyncMock,
):
    await service.invalidate_comments(7)

    cache_repository.delete_cache.assert_awaited_once_with("comments", 7)
    comment_repository.delete.assert_not_awaited()
