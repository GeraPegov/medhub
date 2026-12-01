from app.domain.exceptions import NotFoundUserError, PublicationLimitError
from app.domain.interfaces.comment_repository import ICommentRepository
from app.domain.interfaces.logic_repository import ILogicRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.domain.read_models import CommentReadModel
from app.infrastructure.database.repositories.cache_repository import CachedRepository
from app.infrastructure.limiter_client import LimiterDecision, check_comment_limit


def comments_cache_data(comments: list[CommentReadModel]) -> list[dict]:
    return [
        {
            "id": comment.id,
            "content": comment.content,
            "user_id": comment.user_id,
            "author_nickname": comment.author_nickname,
            "author_username": comment.author_username,
            "created_at": comment.created_at.timestamp(),
            "article_id": comment.article_id,
        }
        for comment in comments
    ]


class CommentService:
    def __init__(
        self,
        comment_repository: ICommentRepository,
        user_repository: IUserRepository,
        logic_repository: ILogicRepository,
        cache: CachedRepository,
    ):
        self.comment_repository = comment_repository
        self.user_repository = user_repository
        self.logic_repository = logic_repository
        self.cache = cache

    async def list_by_article_id(
        self, article_id: int
    ) -> list[CommentReadModel] | None:
        cached_comments = await self.cache.get_cached_comments_for_article(article_id)
        if cached_comments is not None:
            return cached_comments

        comments = await self.comment_repository.list_by_article_id(article_id)
        if comments is None:
            return None
        await self.cache.set_cache(
            record_selection="comments",
            unique_record_identifier=article_id,
            record_details=comments_cache_data(comments),
        )
        return comments

    async def show_by_author(self, author_id: int) -> list[CommentReadModel] | None:
        return await self.comment_repository.list_by_author(author_id)

    async def create(self, article_id: int, content: str, user_id: int) -> int:
        decision = await check_comment_limit(user_id, article_id)
        if decision is LimiterDecision.LIMITED:
            raise PublicationLimitError
        if decision is LimiterDecision.UNKNOWN:
            await self.logic_repository.can_publish_comment_today(user_id, article_id)

        mapping = {"article_id": article_id, "content": content, "user_id": user_id}
        comment_id = await self.comment_repository.create(mapping)
        await self.invalidate_comments(article_id)
        return comment_id

    async def delete(self, comment_id: int, user_id: int) -> int:
        user = await self.user_repository.get_by_id(user_id)
        if not user:
            raise NotFoundUserError

        article_id = await self.comment_repository.delete(comment_id, user_id)
        await self.invalidate_comments(article_id)
        return article_id

    async def get_article_id(self, comment_id: int) -> int:
        return await self.comment_repository.get_article_id(comment_id)

    async def invalidate_comments(self, article_id: int) -> None:
        await self.cache.delete_cache("comments", article_id)
