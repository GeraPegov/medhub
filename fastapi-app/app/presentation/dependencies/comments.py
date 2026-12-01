from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.comment_service import CommentService
from app.domain.interfaces.comment_repository import ICommentRepository
from app.domain.interfaces.logic_repository import ILogicRepository
from app.domain.interfaces.user_repository import IUserRepository
from app.infrastructure.database.connection import get_db
from app.infrastructure.database.repositories.cache_repository import CachedRepository
from app.infrastructure.database.repositories.comment_repository import (
    CommentRepository,
)
from app.presentation.dependencies.auth import get_user_repository
from app.presentation.dependencies.cache import get_cache_repository
from app.presentation.dependencies.logic import get_logic_repository


def get_comment_repository(
    session: AsyncSession = Depends(get_db),
) -> ICommentRepository:
    return CommentRepository(session)


def get_comment_service(
    comment_repository: ICommentRepository = Depends(get_comment_repository),
    user_repository: IUserRepository = Depends(get_user_repository),
    logic_repository: ILogicRepository = Depends(get_logic_repository),
    cache: CachedRepository = Depends(get_cache_repository),
) -> CommentService:
    return CommentService(comment_repository, user_repository, logic_repository, cache)
