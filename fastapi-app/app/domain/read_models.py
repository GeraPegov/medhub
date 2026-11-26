from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ArticleReadModel:
    article_id: int
    user_id: int
    title: str
    content: str
    category: str
    created_at: datetime
    likes: int
    dislikes: int
    author_username: str
    author_nickname: str
    cover: str | None = None
    preview: str = ""
    tags: list[str] = field(default_factory=list)
    difficulty: str | None = None
    status: str = "published"
    views: int = 0


@dataclass
class CommentReadModel:
    id: int
    user_id: int
    article_id: int
    content: str
    created_at: datetime
    author_username: str
    author_nickname: str
