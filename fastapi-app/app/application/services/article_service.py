import json

from app.application.dto.article_create_dto import ArticleCreateDTO
from app.domain.exceptions import PublicationLimitError
from app.domain.interfaces.article_repository import IArticleRepository
from app.domain.interfaces.logic_repository import ILogicRepository
from app.domain.read_models import ArticleReadModel
from app.infrastructure.database.repositories.cache_repository import CachedRepository
from app.infrastructure.limiter_client import LimiterDecision, check_article_limit


def article_cache_data(article: ArticleReadModel) -> dict:
    """Плоский словарь для Redis-хеша; значения только строки и числа."""
    return {
        "unique_username": article.author_username,
        "title": article.title,
        "content": article.content,
        "user_id": article.user_id,
        "nickname": article.author_nickname,
        "created_at": article.created_at.timestamp(),
        "category": article.category,
        "article_id": article.article_id,
        "likes": article.likes,
        "dislikes": article.dislikes,
        "cover": article.cover or "",
        "preview": article.preview or "",
        "tags": json.dumps(article.tags, ensure_ascii=False),
        "difficulty": article.difficulty or "",
        "status": article.status,
        "views": article.views,
    }


class ArticleService:
    def __init__(
        self,
        base_repository: IArticleRepository,
        logic_repository: ILogicRepository,
        cache: CachedRepository,
    ):
        self.base_repository = base_repository
        self.logic_repository = logic_repository
        self.cache = cache

    async def search_by_category(self, category: str) -> list[ArticleReadModel] | None:
        return await self.base_repository.search_by_category(category)

    async def submit_article(
        self, dto: ArticleCreateDTO, user_id: int, cover: str | None = None
    ) -> int | None:
        decision = await check_article_limit(user_id)
        if decision is LimiterDecision.LIMITED:
            raise PublicationLimitError
        if decision is LimiterDecision.UNKNOWN:
            await self.logic_repository.can_publish_article_today(user_id)

        mapping = {
            "title": dto.title,
            "content": dto.content,
            "user_id": user_id,
            "category": dto.category,
            "preview": dto.preview,
            "tags": dto.tags,
        }
        if cover:
            mapping["cover"] = cover
        article_id = await self.base_repository.save(mapping, user_id)
        return article_id

    async def show_all_articles(self) -> list[ArticleReadModel] | None:
        return await self.base_repository.all()

    async def search_by_title(self, title: str) -> list[ArticleReadModel] | None:
        return await self.base_repository.search_by_title(title)

    async def list_user_articles(
        self, user_id: int, include_unpublished: bool = False
    ) -> list[ArticleReadModel] | None:
        return await self.base_repository.get_user_articles(
            user_id, include_unpublished=include_unpublished
        )

    async def get_by_id(self, article_id: int) -> ArticleReadModel:
        cached_article = await self.cache.get_cached_article(article_id)
        if cached_article:
            return cached_article

        # если статьи нет в кэше, берём её из БД и сохраняем в кэш
        article = await self.base_repository.get_by_id(article_id)
        await self._cache_article(article)
        return article

    async def get_views(self, article_id: int) -> int:
        return await self.base_repository.get_views(article_id)

    async def record_view(self, article_id: int, viewer: str) -> int:
        return await self.base_repository.record_view(article_id, viewer)

    async def change_article(
        self,
        dto: ArticleCreateDTO,
        article_id: int,
        user_id: int,
        cover: str | None = None,
    ) -> ArticleReadModel:
        mapping = {
            "title": dto.title,
            "content": dto.content,
            "category": dto.category,
            "preview": dto.preview,
            "tags": dto.tags,
        }
        if cover:
            mapping["cover"] = cover
        article = await self.base_repository.change(mapping, article_id, user_id)
        await self._refresh_cache(article)
        return article

    async def delete_article(self, article_id: int, user_id: int) -> None:
        await self.base_repository.delete(article_id, user_id)
        await self.invalidate_article(article_id)

    async def add_reaction(
        self, user_id: int, article_id: int, reaction: str
    ) -> dict[str, int]:
        article = await self.base_repository.set_reaction(
            article_id=article_id, user_id=user_id, reaction=reaction
        )
        await self._refresh_cache(article)
        return {"likes": article.likes, "dislikes": article.dislikes}

    async def liked_articles_by_user(
        self, user_id: int
    ) -> list[ArticleReadModel] | None:
        return await self.base_repository.liked_articles_by_user(user_id)

    async def invalidate_article(self, article_id: int) -> None:
        await self.cache.delete_cache("article", article_id)
        await self.cache.delete_cache("comments", article_id)

    async def _cache_article(self, article: ArticleReadModel) -> None:
        await self.cache.set_cache(
            record_selection="article",
            unique_record_identifier=article.article_id,
            record_details=article_cache_data(article),
        )

    async def _refresh_cache(self, article: ArticleReadModel) -> None:
        await self.cache.delete_cache("article", article.article_id)
        await self._cache_article(article)
