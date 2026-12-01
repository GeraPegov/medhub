from fastapi import Cookie, Depends

from app.application.services.security.security_service import SecurityService
from app.application.services.user_service import UserService
from app.domain.entities.user import UserEntity
from app.domain.exceptions import NotFoundUserError
from app.presentation.dependencies.auth import get_security_service, get_user_service


async def get_current_user(
    access_token=Cookie(None, alias="access_token"),
    security_service: SecurityService = Depends(get_security_service),
    user_service: UserService = Depends(get_user_service),
) -> UserEntity | None:
    if not access_token:
        return None
    user_id = security_service.verify_token(access_token)
    if not user_id:
        return None
    try:
        return await user_service.get_user(user_id)
    except NotFoundUserError:
        # Токен валиден, но пользователь удалён: считаем запрос анонимным.
        return None
