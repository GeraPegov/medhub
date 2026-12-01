from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.services.mail_service import MailService
from app.application.services.register_service import UserRegistrationService
from app.application.services.security.login_user import UserAuthenticationService
from app.application.services.security.security_service import SecurityService
from app.application.services.user_service import UserService
from app.domain.interfaces.resend import IResend
from app.domain.interfaces.user_repository import IUserRepository
from app.infrastructure.database.connection import get_db
from app.infrastructure.database.repositories.cache_repository import CachedRepository
from app.infrastructure.database.repositories.user_repository import UserRepository
from app.infrastructure.resend import Resend
from app.presentation.dependencies.cache import get_cache_repository


def get_security_service() -> SecurityService:
    return SecurityService()


def get_user_repository(session: AsyncSession = Depends(get_db)) -> IUserRepository:
    return UserRepository(session)


def get_user_service(
    repository: IUserRepository = Depends(get_user_repository),
    cache: CachedRepository = Depends(get_cache_repository),
) -> UserService:
    return UserService(repository, cache)


def get_resend() -> IResend:
    return Resend()


def get_auth_login(
    user_repo: UserRepository = Depends(get_user_repository),
    security_service: SecurityService = Depends(get_security_service),
) -> UserAuthenticationService:
    return UserAuthenticationService(user_repo=user_repo, auth_service=security_service)


def get_auth_registration(
    user_repo: UserRepository = Depends(get_user_repository),
    security_service: SecurityService = Depends(get_security_service),
) -> UserRegistrationService:
    return UserRegistrationService(user_repo=user_repo, auth_service=security_service)


def get_mail_service(resend: IResend = Depends(get_resend)) -> MailService:
    return MailService(resend)


# def get_security_service(

# )
