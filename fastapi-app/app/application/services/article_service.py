from app.application.dto.article_create_dto import ArticleCreateDTO
from app.domain.exceptions import PublicationLimitError
from app.domain.interfaces.article_repository import IArticleRepository
from app.domain.interfaces.logic_repository import ILogicRepository
from app.domain.read_models import ArticleReadModel
from app.infrastructure.limiter_client import LimiterDecision, check_limit


class ArticleService:
    def __init__(
        self,
        base_repository: IArticleRepository,
        logic_repository: ILogicRepository,
    ):
        self.base_repository = base_repository
        self.logic_repository = logic_repository

    async def search_by_category(self, category: str) -> list[ArticleReadModel] | None:
        return await self.base_repository.search_by_category(category)

    async def submit_article(
        self, dto: ArticleCreateDTO, user_id: int, cover: str | None = None
    ) -> int | None:
        decision = await check_limit(f"/limiter/{user_id}/articles")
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

    async def record_view(self, article_id: int, viewer: str) -> int:
        return await self.base_repository.record_view(article_id, viewer)

    async def get_by_id(self, article_id: int) -> ArticleReadModel:
        return await self.base_repository.get_by_id(article_id)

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
        return await self.base_repository.change(mapping, article_id, user_id)

    async def liked_articles_by_user(
        self, user_id: int
    ) -> list[ArticleReadModel] | None:
        return await self.base_repository.liked_articles_by_user(user_id)
