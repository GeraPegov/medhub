from unittest.mock import AsyncMock

import pytest

from app.application.services import comment_service as comment_service_module
from app.application.services.comment_service import CommentService
from app.domain.exceptions import NotFoundUserError, PublicationLimitError
from app.domain.interfaces.comment_repository import ICommentRepository
from app.domain.interfaces.logic_repository import ILogicRepository
from app.domain.interfaces.user_repository import IUserRepository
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
def service(
    comment_repository: AsyncMock,
    user_repository: AsyncMock,
    logic_repository: AsyncMock,
) -> CommentService:
    return CommentService(comment_repository, user_repository, logic_repository)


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
        "check_limit",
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
    monkeypatch.setattr(comment_service_module, "check_limit", check_limit)
    comment_repository.create.return_value = 13

    result = await service.create(article_id=7, content="Comment", user_id=42)

    assert result == 13
    check_limit.assert_awaited_once_with("/limiter/42/7/comments")
    logic_repository.can_publish_comment_today.assert_awaited_once_with(42, 7)
