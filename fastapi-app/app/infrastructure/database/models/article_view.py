from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database.connection import Base


class ArticleView(Base):
    """Один уникальный зритель статьи: пользователь (`u:<id>`) или аноним (`a:<token>`)."""

    __tablename__ = "article_views"
    __table_args__ = (
        UniqueConstraint("article_id", "viewer", name="uq_article_views_viewer"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, nullable=False)
    article_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    viewer: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False,
    )
