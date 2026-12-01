from abc import ABC, abstractmethod


class ILogicRepository(ABC):
    @abstractmethod
    async def can_publish_article_today(self, user_id) -> None:
        pass

    @abstractmethod
    async def can_publish_comment_today(self, user_id, article_id) -> None:
        pass
