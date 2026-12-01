import logging
import secrets

import httpx
from fastapi import APIRouter, Body, Depends, Form, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import EmailStr, ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.application.dto.article_auth_dto import UserDTO
from app.application.services.cache_service import CachedAuthService
from app.application.services.mail_service import MailService
from app.application.services.register_service import UserRegistrationService
from app.application.services.security.login_user import UserAuthenticationService
from app.domain.exceptions import (
    NotFoundUserError,
    NotValidCsrfTokenError,
    NotValidPasswordError,
    UserAlreadyExistsError,
    UsernameAlreadyExistsError,
)
from app.presentation.api.helpers import ensure_csrf_token
from app.presentation.api.templating import create_templates
from app.presentation.dependencies.auth import (
    get_auth_login,
    get_auth_registration,
    get_mail_service,
)
from app.presentation.dependencies.cache import get_cached_auth_service

router = APIRouter()
templates = create_templates()
logger = logging.getLogger(__name__)


def client_host(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def check_csrf_token(request: Request, csrf_token: str):
    expected = request.session.get("csrf_token")
    if not expected or not secrets.compare_digest(expected, csrf_token):
        raise NotValidCsrfTokenError
    return


@router.get("/auth")
def page_of_login(request: Request):
    ensure_csrf_token(request)
    return templates.TemplateResponse(request=request, name="login.html")


@router.post("/auth/login")
async def login(
    request: Request,
    response: Response,
    csrf_token: str = Form(...),
    form_data: OAuth2PasswordRequestForm = Depends(),
    auth_service: UserAuthenticationService = Depends(get_auth_login),
):
    try:
        await check_csrf_token(request, csrf_token)
        token = await auth_service.execute(
            email=form_data.username, password=form_data.password
        )

        response = RedirectResponse(url="/", status_code=303)

        response.set_cookie(
            key="access_token", value=token, httponly=True, samesite="lax", secure=True
        )

        logger.info("Пользователь вошёл в систему: client=%s", form_data.username)
        return response
    except (NotValidPasswordError, NotFoundUserError):
        logger.warning(
            "Отклонена попытка входа: client=%s",
            client_host(request),
        )
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Неправильный логин или пароль"},
            status_code=401,
        )
    except NotValidCsrfTokenError:
        logger.warning(
            "Отклонён вход с невалидным CSRF-токеном: client=%s",
            client_host(request),
        )
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Неверный токен"},
            status_code=403,
        )


@router.get("/register")
async def page_of_register(request: Request):
    ensure_csrf_token(request)
    return templates.TemplateResponse(request=request, name="register.html")


def validation_error_message(error: ValidationError) -> str:
    messages = [
        str(item["msg"]).removeprefix("Value error, ") for item in error.errors()
    ]
    return "; ".join(messages) or "Некорректно введённые данные"


@router.post("/auth/register")
async def register(
    request: Request,
    csrf_token: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    nickname: str = Form(...),
    username: str = Form(...),
    registration_service: UserRegistrationService = Depends(get_auth_registration),
):
    try:
        await check_csrf_token(request, csrf_token)
        user_data = UserDTO(
            email=email, password=password, username=username, nickname=nickname
        )
        await registration_service.execute(user_data)
        logger.info("Зарегистрирован новый пользователь")
        return RedirectResponse(url="/auth", status_code=303)
    except NotValidCsrfTokenError:
        logger.warning(
            "Отклонена регистрация с невалидным CSRF-токеном: client=%s",
            client_host(request),
        )
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Неправильный токен"},
            status_code=403,
        )
    except UserAlreadyExistsError:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={
                "error": "Пользователь с таким email уже существует. Если аккаунт был удалён, напишите администратору."
            },
            status_code=409,
        )
    except UsernameAlreadyExistsError:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Пользователь с таким username уже существует."},
            status_code=409,
        )
    except SQLAlchemyError:
        logger.exception("Ошибка базы данных при регистрации пользователя")
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": "Не удалось завершить регистрацию. Попробуйте позже."},
            status_code=500,
        )
    except ValidationError as error:
        logger.info("Регистрация отклонена из-за некорректных данных")
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": validation_error_message(error)},
            status_code=422,
        )


@router.post("/auth/send-code")
async def send_code(
    request: Request,
    email: EmailStr = Body(..., embed=True),
    mail_service: MailService = Depends(get_mail_service),
    cache_service: CachedAuthService = Depends(get_cached_auth_service),
):
    try:
        code = await mail_service.send_code(email)
    except httpx.HTTPError:
        logger.exception("Не удалось отправить письмо с кодом подтверждения")
        return JSONResponse(
            {"error": "Не удалось отправить письмо. Попробуйте позже."},
            status_code=502,
        )

    if not await cache_service.ticket_with_email_and_code(code, email):
        logger.error("Не удалось сохранить код подтверждения в Redis")
        return JSONResponse(
            {"error": "Сервис временно недоступен. Попробуйте позже."},
            status_code=503,
        )

    # сам код наружу не отдаём: он есть только в письме
    return {"status": "sent"}
